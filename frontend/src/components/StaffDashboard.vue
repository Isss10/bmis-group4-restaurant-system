<template>
  <div class="staff-desk">
    <h2>Staff Desk</h2>

    <section v-if="!token" class="login-panel">
      <h3>Staff sign in</h3>
      <p class="hint">
        Sign in with a waiter, manager or admin account. Customer accounts cannot
        reach the back-office endpoints.
      </p>
      <form @submit.prevent="signIn">
        <label>Email <input v-model.trim="loginForm.email" type="email" required /></label>
        <label>Password <input v-model="loginForm.password" type="password" required /></label>
        <button type="submit" :disabled="busy">Sign in</button>
      </form>
      <p v-if="notice" :class="noticeKind === 'error' ? 'notice error' : 'notice ok'">
        {{ notice }}
      </p>
    </section>

    <section v-else class="workspace">
      <div class="toolbar">
        <span>Signed in as <strong>{{ staffRole || 'staff' }}</strong></span>
        <button @click="refreshAll" :disabled="busy">Refresh</button>
        <button @click="signOut">Sign out</button>
      </div>

      <p v-if="notice" :class="noticeKind === 'error' ? 'notice error' : 'notice ok'">
        {{ notice }}
      </p>

      <h3>Reservations</h3>
      <p v-if="reservations.length === 0" class="empty">No reservations returned by the API.</p>
      <table v-else class="grid">
        <thead>
          <tr>
            <th>ID</th><th>Table</th><th>Date</th><th>Start</th>
            <th>Party</th><th>Status</th><th>Move to</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in reservations" :key="row.id">
            <td>{{ row.id }}</td>
            <td>{{ row.table_id }}</td>
            <td>{{ row.slot_date }}</td>
            <td>{{ row.slot_start }}</td>
            <td>{{ row.party_size }}</td>
            <td><span class="badge">{{ row.status }}</span></td>
            <td>
              <span v-if="nextStates('reservation', row.status).length === 0" class="muted">
                terminal
              </span>
              <template v-else>
                <button
                  v-for="target in nextStates('reservation', row.status)"
                  :key="target"
                  class="state-btn"
                  :disabled="busy"
                  @click="moveReservation(row.id, target)"
                >
                  {{ target }}
                </button>
              </template>
            </td>
          </tr>
        </tbody>
      </table>

      <h3>Orders</h3>
      <p v-if="orders.length === 0" class="empty">No orders returned by the API.</p>
      <table v-else class="grid">
        <thead>
          <tr>
            <th>ID</th><th>Customer</th><th>Total</th><th>Placed at</th>
            <th>Status</th><th>Move to</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in orders" :key="row.id">
            <td>{{ row.id }}</td>
            <td>{{ row.customer_name }}</td>
            <td>{{ row.total_price }}</td>
            <td>{{ row.created_at }}</td>
            <td><span class="badge">{{ row.status }}</span></td>
            <td>
              <span v-if="nextStates('order', row.status).length === 0" class="muted">
                terminal
              </span>
              <template v-else>
                <button
                  v-for="target in nextStates('order', row.status)"
                  :key="target"
                  class="state-btn"
                  :disabled="busy"
                  @click="moveOrder(row.id, target)"
                >
                  {{ target }}
                </button>
              </template>
            </td>
          </tr>
        </tbody>
      </table>
    </section>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import axios from 'axios'

// Frozen uppercase vocabularies (M1 ruling + M2/M5 state machines). Only legal
// next states are offered, so a waiter cannot trigger a 20003 by accident.
const RESERVATION_TRANSITIONS: Record<string, string[]> = {
  HELD: ['CONFIRMED', 'CANCELLED', 'EXPIRED'],
  CONFIRMED: ['SEATED', 'CANCELLED', 'NO_SHOW'],
  SEATED: ['COMPLETED'],
  COMPLETED: [],
  CANCELLED: [],
  NO_SHOW: [],
  EXPIRED: [],
}
const ORDER_TRANSITIONS: Record<string, string[]> = {
  PENDING: ['ACCEPTED', 'CANCELLED'],
  ACCEPTED: ['PREPARING', 'CANCELLED'],
  PREPARING: ['SERVED', 'CANCELLED'],
  SERVED: ['COMPLETED'],
  COMPLETED: [],
  CANCELLED: [],
}
const STAFF_ROLES = ['waiter', 'manager', 'admin']

interface ReservationRow {
  id: number
  table_id: number
  slot_date: string
  slot_start: string
  party_size: number
  status: string
}
interface OrderRow {
  id: number
  customer_name: string
  total_price: number
  status: string
  created_at: string | null
}

// A dedicated key keeps the staff session independent from the customer page,
// which stores its own login under "token".
const TOKEN_KEY = 'staff_token'
const ROLE_KEY = 'staff_role'

const loginForm = reactive({ email: '', password: '' })
const token = ref<string>(localStorage.getItem(TOKEN_KEY) || '')
const staffRole = ref<string>(localStorage.getItem(ROLE_KEY) || '')
const busy = ref(false)
const notice = ref('')
const noticeKind = ref<'ok' | 'error'>('ok')
const reservations = ref<ReservationRow[]>([])
const orders = ref<OrderRow[]>([])

type ListKind = 'reservation' | 'order'

const nextStates = (kind: ListKind, current: string): string[] => {
  const table = kind === 'reservation' ? RESERVATION_TRANSITIONS : ORDER_TRANSITIONS
  return table[String(current).toUpperCase()] || []
}

const setNotice = (text: string, kind: 'ok' | 'error' = 'ok') => {
  notice.value = text
  noticeKind.value = kind
}

const describeBody = (body: any): string => {
  if (!body || typeof body !== 'object') return 'Unexpected response from server'
  const code = body.code === undefined ? '' : String(body.code)
  const detail = typeof body.detail === 'string' ? body.detail : ''
  const message = String(body.message || detail || '')
  return [code, message].filter(Boolean).join(': ') || 'Unexpected response from server'
}

const describeFailure = (err: any): string => {
  const body = err?.response?.data
  if (body && typeof body === 'object') return describeBody(body)
  if (err instanceof Error && err.message) return err.message
  return 'Cannot reach the backend server'
}

const call = (method: 'get' | 'patch', url: string, data?: { status: string }) =>
  axios.request({
    method,
    url,
    data,
    headers: { Authorization: `Bearer ${token.value}` },
  })

const check = (body: any, fallback: string): void => {
  if (!body || body.code !== 0) {
    throw new Error(body ? describeBody(body) : fallback)
  }
}

const loadReservations = async () => {
  const res = await call('get', '/api/v1/staff/reservations')
  check(res.data, 'Failed to load reservations')
  if (!Array.isArray(res.data.data)) throw new Error('Reservation list has an unexpected shape')
  reservations.value = res.data.data as ReservationRow[]
}

const loadOrders = async () => {
  const res = await call('get', '/api/v1/staff/orders')
  check(res.data, 'Failed to load orders')
  if (!Array.isArray(res.data.data)) throw new Error('Order list has an unexpected shape')
  orders.value = res.data.data as OrderRow[]
}

const refreshAll = async () => {
  if (!token.value) return
  busy.value = true
  try {
    await Promise.all([loadReservations(), loadOrders()])
    setNotice('Live data loaded from the staff API.', 'ok')
  } catch (err: any) {
    if (err?.response?.status === 401) {
      signOut()
      setNotice('Session expired or not a staff account. Please sign in again.', 'error')
    } else {
      setNotice(describeFailure(err), 'error')
    }
  } finally {
    busy.value = false
  }
}

const signIn = async () => {
  busy.value = true
  try {
    const res = await axios.post('/api/v1/auth/login', {
      email: loginForm.email,
      password: loginForm.password,
    })
    const body = res.data
    if (!body || body.code !== 0 || !body.data?.access_token) {
      throw new Error(describeBody(body))
    }
    const role = String(body.data.user?.role || '').toLowerCase()
    if (!STAFF_ROLES.includes(role)) {
      throw new Error('This account is not a staff role (waiter / manager / admin)')
    }
    token.value = String(body.data.access_token)
    staffRole.value = role
    localStorage.setItem(TOKEN_KEY, token.value)
    localStorage.setItem(ROLE_KEY, role)
    loginForm.password = ''
    setNotice('Signed in. Loading live data…', 'ok')
    await refreshAll()
  } catch (err: any) {
    setNotice(describeFailure(err), 'error')
  } finally {
    busy.value = false
  }
}

const signOut = () => {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(ROLE_KEY)
  token.value = ''
  staffRole.value = ''
  reservations.value = []
  orders.value = []
}

const moveReservation = async (id: number, status: string) => {
  busy.value = true
  try {
    const res = await call('patch', `/api/v1/staff/reservations/${id}`, { status })
    check(res.data, 'Failed to update reservation')
    setNotice(`Reservation #${id} moved to ${status}.`, 'ok')
    await refreshAll()
  } catch (err: any) {
    if (err?.response?.status === 401) {
      signOut()
      setNotice('Session expired or not a staff account. Please sign in again.', 'error')
    } else {
      setNotice(describeFailure(err), 'error')
    }
  } finally {
    busy.value = false
  }
}

const moveOrder = async (id: number, status: string) => {
  busy.value = true
  try {
    const res = await call('patch', `/api/v1/staff/orders/${id}`, { status })
    check(res.data, 'Failed to update order')
    setNotice(`Order #${id} moved to ${status}.`, 'ok')
    await refreshAll()
  } catch (err: any) {
    if (err?.response?.status === 401) {
      signOut()
      setNotice('Session expired or not a staff account. Please sign in again.', 'error')
    } else {
      setNotice(describeFailure(err), 'error')
    }
  } finally {
    busy.value = false
  }
}

onMounted(() => {
  if (token.value) void refreshAll()
})
</script>

<style scoped>
.staff-desk { max-width: 960px; margin: 20px auto; padding: 20px; text-align: left; }
.login-panel { max-width: 420px; margin: 0 auto; padding: 20px; border: 1px solid #ddd; border-radius: 8px; }
.hint { font-size: 0.85rem; color: #666; }
.login-panel form { display: flex; flex-direction: column; gap: 12px; margin-top: 16px; }
.login-panel label { display: flex; flex-direction: column; gap: 4px; font-size: 0.9rem; }
.login-panel input { padding: 8px; border: 1px solid #ccc; border-radius: 6px; }
.toolbar { display: flex; align-items: center; gap: 12px; margin-bottom: 12px; }
.toolbar span { margin-right: auto; }
.notice { padding: 8px 12px; border-radius: 6px; font-size: 0.9rem; }
.notice.ok { background: #f0fdf4; color: #166534; }
.notice.error { background: #fef2f2; color: #991b1b; }
.empty { color: #666; font-size: 0.9rem; }
.grid { width: 100%; border-collapse: collapse; margin-bottom: 24px; font-size: 0.85rem; }
.grid th, .grid td { border: 1px solid #e5e4e7; padding: 6px 8px; text-align: left; }
.grid th { background: #f8fafc; }
.badge { font-weight: 700; }
.muted { color: #999; }
.state-btn { margin: 2px 4px 2px 0; padding: 4px 8px; border: 1px solid #ccc; background: #fff; border-radius: 6px; cursor: pointer; }
button:disabled { opacity: 0.55; cursor: not-allowed; }
</style>
