import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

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

function errorMessage(status: number, code?: number, message?: string): string {
  // Preserve useful English domain detail, such as the last-administrator rule.
  if (message?.trim() && !/\p{Script=Han}/u.test(message)) return message
  if (status === 429) return 'Too many attempts. Please try again later.'
  if (code !== undefined && englishErrors[code]) return englishErrors[code]
  if (status === 401) return 'Please sign in again to continue.'
  if (status === 403) return 'You do not have permission to perform this action.'
  if (status === 409) return 'This change could not be saved. Refresh the page and try again.'
  if (status === 422) return 'Please check your email, password length and form details.'
  return 'The request failed. Please try again later.'
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public requestId?: string,
    public code?: number,
  ) {
    super(message)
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

export const useAuth = defineStore('membership-auth', () => {
  // Tokens stay in this closure. They are never persisted or returned to templates.
  let accessToken = ''
  let csrfToken = ''
  let refreshPromise: Promise<void> | undefined
  const user = ref<User | null>(null)
  const restoring = ref(true)
  const authenticated = computed(() => user.value !== null)

  function clear(): void {
    accessToken = ''
    csrfToken = ''
    user.value = null
  }

  function accept(session: LoginResponse): void {
    accessToken = session.access_token
    csrfToken = session.csrf_token
    user.value = session.user
  }

  async function refresh(): Promise<void> {
    if (refreshPromise) return refreshPromise
    refreshPromise = (async () => {
      try {
        if (!csrfToken) {
          const csrf = await responseData<{ csrf_token: string }>(await send('/auth/csrf'))
          csrfToken = csrf.csrf_token
        }
        const session = await responseData<LoginResponse>(await send('/auth/refresh', {
          method: 'POST', headers: { 'X-CSRF-Token': csrfToken },
        }))
        accept(session)
      } catch (error) {
        clear()
        throw error
      } finally {
        refreshPromise = undefined
      }
    })()
    return refreshPromise
  }

  async function restore(): Promise<void> {
    restoring.value = true
    try {
      await refresh()
    } catch (error) {
      if (!(error instanceof ApiError) || error.status !== 401) throw error
    } finally {
      restoring.value = false
    }
  }

  async function login(email: string, password: string): Promise<void> {
    accept(await responseData<LoginResponse>(await send('/auth/login', {
      method: 'POST', body: JSON.stringify({ email, password }),
    })))
  }

  async function register(email: string, password: string, displayName: string): Promise<void> {
    await responseData<User>(await send('/auth/register', {
      method: 'POST', body: JSON.stringify({ email, password, display_name: displayName }),
    }))
  }

  async function logout(): Promise<void> {
    try {
      // Wait for an in-flight rotation before revoking the resulting session.
      if (refreshPromise) await refreshPromise
      await responseData<unknown>(await send('/auth/logout', {
        method: 'POST', headers: csrfToken ? { 'X-CSRF-Token': csrfToken } : {},
      }))
    } finally {
      clear()
    }
  }

  async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
    const before = accessToken
    const run = (): Promise<Response> => {
      const headers = new Headers(options.headers)
      headers.set('Authorization', `Bearer ${accessToken}`)
      return send(path, { ...options, headers })
    }
    let response = await run()
    if (response.status === 401) {
      // Other callers may already have refreshed this token while our request ran.
      if (accessToken === before) await refresh()
      response = await run()
    }
    if (response.status === 401) clear()
    return responseData<T>(response)
  }

  return { user, restoring, authenticated, restore, login, register, logout, request }
})
