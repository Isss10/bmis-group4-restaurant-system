export type Role = 'customer' | 'waiter' | 'manager' | 'admin'
export interface User {
  id: number
  email: string
  display_name: string
  role: Role
  is_active: boolean
  version: number
}
interface LoginResponse {
  access_token: string
  token_type: string
  expires_in: number
  csrf_token: string
  user: User
}
export interface UserPage {
  items: User[]
  total: number
  page: number
  page_size: number
  total_pages: number
}
interface Envelope<T> {
  code: number
  message: string
  data: T | null
  request_id: string | null
  timestamp: string
  errors?: unknown
}
export const roleNames: Record<Role, string> = {
  customer: 'Customer', waiter: 'Waiter', manager: 'Manager', admin: 'Administrator',
}

// Translate frozen server messages at the presentation boundary. The API's
// error codes, original messages and response structure remain unchanged.
const englishErrors: Record<number, string> = {
  10001: 'Please check the form details and try again.',
  10002: 'The requested page is out of range.',
  20001: 'This table is already booked for that time.',
  20002: 'Your temporary seat hold has expired.',
  20003: 'This action is not allowed in the current state.',
  20004: 'This account has changed. Refresh the list and try again.',
  30001: 'Please sign in to continue.',
  30002: 'Your credentials are invalid or have expired. Please sign in again.',
  30003: 'You do not have permission to perform this action.',
  40001: 'The requested account or resource was not found.',
  50001: 'Something went wrong on the server. Please try again later.',
  50002: 'Your change could not be saved. Please try again later.',
}

function errorMessage(status: number, code?: number, message?: string, errors?: unknown): string {
  if (status === 429) return 'Too many attempts. Please try again later.'
  if (status === 409 && code === 10001 && Array.isArray(errors)) {
    for (const error of errors) {
      if (error?.field !== 'account') continue
      if (error.detail === 'Account already exists') return 'An account with that email already exists.'
      if (error.detail === 'At least one active administrator is required') return error.detail
    }
  }
  // Preserve useful English domain detail, such as the last-administrator rule.
  if (message?.trim() && !/\p{Script=Han}/u.test(message)) return message
  if (code !== undefined && englishErrors[code]) return englishErrors[code]
  if (status === 401) return 'Please sign in again to continue.'
  if (status === 403) return 'You do not have permission to perform this action.'
  if (status === 409) return 'This change could not be saved. Refresh the page and try again.'
  if (status === 422) return 'Please check your email, password length and form details.'
  return 'The request failed. Please try again later.'
}

export class ApiError extends Error {
  readonly status: number
  readonly requestId?: string
  readonly code?: number

  constructor(
    status: number,
    message: string,
    requestId?: string,
    code?: number,
  ) {
    super(message)
    this.status = status
    this.requestId = requestId
    this.code = code
  }
}

function isEnvelope(value: unknown): value is Envelope<unknown> {
  if (typeof value !== 'object' || value === null || Array.isArray(value)) return false
  const body = value as Record<string, unknown>
  return Number.isInteger(body.code)
    && typeof body.message === 'string'
    && 'data' in body
    && (body.request_id === null || typeof body.request_id === 'string')
    && typeof body.timestamp === 'string'
    && body.timestamp.length > 0
}

async function responseData<T>(response: Response): Promise<T> {
  const body: unknown = await response.json().catch(() => null)
  if (!response.ok || (isEnvelope(body) && body.code !== 0)) {
    throw new ApiError(
      response.status,
      errorMessage(
        response.status,
        isEnvelope(body) ? body.code : undefined,
        isEnvelope(body) ? body.message : undefined,
        isEnvelope(body) ? body.errors : undefined,
      ),
      isEnvelope(body) ? body.request_id || undefined : undefined,
      isEnvelope(body) ? body.code : undefined,
    )
  }
  if (!isEnvelope(body)) {
    throw new ApiError(response.status, 'The server returned an unexpected response. Please try again.')
  }
  return body.data as T
}

function send(path: string, options: RequestInit = {}): Promise<Response> {
  const headers = new Headers(options.headers)
  if (options.body) headers.set('Content-Type', 'application/json')
  return fetch(`/api/v1${path}`, { ...options, headers, credentials: 'include' })
}

async function withSessionLock<T>(operation: () => Promise<T>): Promise<T> {
  // Refresh rotates the cookie. Read the CSRF token inside the same-origin lock
  // so a second window always reads the cookie installed by the first window.
  return globalThis.navigator?.locks?.request('restaurant-membership-session', operation)
    ?? operation()
}

export function createSession(setUser: (user: User | null) => void) {
  let accessToken = ''
  let userId: number | undefined
  let refreshPromise: Promise<void> | undefined
  const channel = typeof window !== 'undefined' && 'BroadcastChannel' in window
    ? new BroadcastChannel('restaurant-membership-session')
    : undefined

  function clear(): void {
    accessToken = ''
    userId = undefined
    setUser(null)
  }

  if (channel) {
    channel.onmessage = (event) => {
      if (event.data === 'session-changed') clear()
    }
  }

  function accept(session: LoginResponse): void {
    accessToken = session.access_token
    userId = session.user.id
    setUser(session.user)
  }

  async function currentCsrf(): Promise<string> {
    const data = await responseData<{ csrf_token: string }>(await send('/auth/csrf'))
    return data.csrf_token
  }

  async function refresh(): Promise<void> {
    if (refreshPromise) return refreshPromise
    refreshPromise = withSessionLock(async () => {
      const csrf = await currentCsrf()
      accept(await responseData<LoginResponse>(await send('/auth/refresh', {
        method: 'POST', headers: { 'X-CSRF-Token': csrf },
      })))
    }).catch((error: unknown) => {
      clear()
      throw error
    }).finally(() => {
      refreshPromise = undefined
    })
    return refreshPromise
  }

  async function restore(): Promise<void> {
    try {
      await refresh()
    } catch (error) {
      if (!(error instanceof ApiError) || error.status !== 401) throw error
    }
  }

  async function login(email: string, password: string): Promise<void> {
    await withSessionLock(async () => {
      accept(await responseData<LoginResponse>(await send('/auth/login', {
        method: 'POST', body: JSON.stringify({ email, password }),
      })))
      channel?.postMessage('session-changed')
    })
  }

  async function register(email: string, password: string, displayName: string): Promise<void> {
    await responseData<User>(await send('/auth/register', {
      method: 'POST', body: JSON.stringify({ email, password, display_name: displayName }),
    }))
  }

  async function logout(): Promise<void> {
    try {
      await refreshPromise?.catch(() => undefined)
      await withSessionLock(async () => {
        let csrf: string
        try {
          csrf = await currentCsrf()
        } catch (error) {
          if (!(error instanceof ApiError) || error.status !== 401) throw error
          channel?.postMessage('session-changed')
          return
        }
        await responseData<unknown>(await send('/auth/logout', {
          method: 'POST', headers: { 'X-CSRF-Token': csrf },
        }))
        channel?.postMessage('session-changed')
      })
    } finally {
      clear()
    }
  }

  async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
    const before = accessToken
    const requestingUser = userId
    const run = (): Promise<Response> => {
      const headers = new Headers(options.headers)
      if (accessToken) headers.set('Authorization', 'Bearer ' + accessToken)
      return send(path, { ...options, headers })
    }
    let response = await run()
    if (response.status === 401) {
      // Another caller may already have refreshed this token.
      if (!accessToken || accessToken === before) await refresh()
      if (requestingUser !== undefined && userId !== requestingUser) {
        throw new ApiError(401, 'Your account has changed. Try again with your current account.')
      }
      response = await run()
    }
    if (response.status === 401) clear()
    return responseData<T>(response)
  }

  return { restore, login, register, logout, request }
}
