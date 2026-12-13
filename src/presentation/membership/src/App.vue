<script setup lang="ts">
import { onMounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ApiError, roleNames, useAuth, type Role, type User, type UserPage } from './auth'

const auth = useAuth()
const mode = ref<'login' | 'register'>('login')
const busy = ref(false)
const loadingUsers = ref(false)
const errorMessage = ref('')
const form = reactive({ email: '', password: '', display_name: '' })
const staff = reactive({ email: '', password: '', display_name: '', role: 'waiter' as Role })
const creatingStaff = ref(false)
const users = ref<User[]>([])
const total = ref(0)
const page = ref(1)
const roleChoices: Role[] = ['customer', 'waiter', 'manager', 'admin']

function showError(error: unknown): void {
  if (error === 'cancel' || error === 'close') return
  errorMessage.value = error instanceof ApiError
    ? `${error.message}${error.requestId ? ` (Request ID: ${error.requestId})` : ''}`
    : 'Unable to connect. Check your connection and try again.'
}

function checkPassword(password: string): boolean {
  if (Array.from(password).length < 12 || new TextEncoder().encode(password).length > 72) {
    errorMessage.value = 'Use at least 12 characters and no more than 72 UTF-8 bytes.'
    return false
  }
  return true
}

function validateForm(event: SubmitEvent): boolean {
  const target = event.currentTarget
  if (target instanceof HTMLFormElement && !target.checkValidity()) {
    ElMessage.warning('Enter a valid email address and complete all required fields.')
    target.querySelector<HTMLElement>(':invalid')?.focus()
    return false
  }
  return true
}

async function submit(event: SubmitEvent): Promise<void> {
  errorMessage.value = ''
  if (!validateForm(event)) return
  if (mode.value === 'register' && !checkPassword(form.password)) return
  busy.value = true
  try {
    if (mode.value === 'register') {
      await auth.register(form.email, form.password, form.display_name)
      mode.value = 'login'
      ElMessage.success('Account created. Please sign in.')
    } else {
      await auth.login(form.email, form.password)
    }
  } catch (error) { showError(error) }
  finally { form.password = ''; busy.value = false }
}

async function logout(): Promise<void> {
  errorMessage.value = ''
  busy.value = true
  try { await auth.logout() }
  catch (error) { showError(error) }
  finally { users.value = []; busy.value = false }
}

async function loadUsers(): Promise<void> {
  if (auth.user?.role !== 'admin') return
  loadingUsers.value = true
  try {
    const data = await auth.request<UserPage>(`/users?page=${page.value}&page_size=20`)
    users.value = data.items
    total.value = data.total
  } catch (error) { showError(error) }
  finally { loadingUsers.value = false }
}

async function createStaff(event: SubmitEvent): Promise<void> {
  errorMessage.value = ''
  if (!validateForm(event)) return
  if (!checkPassword(staff.password)) return
  busy.value = true
  try {
    await auth.request<User>('/users', { method: 'POST', body: JSON.stringify(staff) })
    creatingStaff.value = false
    Object.assign(staff, { email: '', password: '', display_name: '', role: 'waiter' })
    ElMessage.success('Account created.')
    await loadUsers()
  } catch (error) { showError(error) }
  finally { busy.value = false; staff.password = '' }
}

async function changeRole(target: User, role: Role): Promise<void> {
  if (target.role === role) return
  errorMessage.value = ''
  try {
    await ElMessageBox.confirm(
      `Change ${target.display_name}'s role from ${roleNames[target.role]} to ${roleNames[role]}? Their existing sessions will be signed out.`,
      'Change account role', { confirmButtonText: 'Change role', cancelButtonText: 'Cancel', type: 'warning' },
    )
    await auth.request<User>(`/users/${target.id}/role`, {
      method: 'PATCH', body: JSON.stringify({ role, version: target.version }),
    })
    if (target.id === auth.user?.id) {
      await auth.logout()
      ElMessage.info('Your permissions have changed. Please sign in again.')
    } else { await loadUsers(); ElMessage.success('Role updated.') }
  } catch (error) {
    showError(error)
    if (error instanceof ApiError && error.status === 409) await loadUsers()
  }
}

async function changeStatus(target: User): Promise<void> {
  errorMessage.value = ''
  try {
    await ElMessageBox.confirm(
      `${target.is_active ? 'Deactivate' : 'Activate'} ${target.display_name}'s account?${target.is_active ? ' Their existing sessions will be signed out.' : ''}`,
      'Change account status', { confirmButtonText: target.is_active ? 'Deactivate' : 'Activate', cancelButtonText: 'Cancel', type: 'warning' },
    )
    await auth.request<User>(`/users/${target.id}/status`, {
      method: 'PATCH', body: JSON.stringify({ is_active: !target.is_active, version: target.version }),
    })
    if (target.id === auth.user?.id) { await auth.logout() }
    else { await loadUsers(); ElMessage.success('Account status updated.') }
  } catch (error) {
    showError(error)
    if (error instanceof ApiError && error.status === 409) await loadUsers()
  }
}

watch(() => auth.user?.id, () => { page.value = 1; void loadUsers() })
watch(page, () => { void loadUsers() })
watch(mode, () => { errorMessage.value = ''; form.password = '' })
onMounted(async () => {
  try { await auth.restore() }
  catch (error) { showError(error) }
})
</script>

<template>
  <div class="page-shell">
    <header class="site-header">
      <a class="brand" href="/membership/" aria-label="Membership home"><span class="brand-mark">G4</span><span>GROUP 4 <small>RESTAURANT</small></span></a>
      <a class="header-label" href="../">Browse restaurant</a>
    </header>

    <main>
      <el-alert v-if="errorMessage" :title="errorMessage" type="error" show-icon class="page-error" @close="errorMessage = ''" />
      <div v-if="auth.restoring" class="restoring" role="status">Restoring your session…</div>

      <section v-else-if="!auth.authenticated" class="welcome-grid">
        <div class="welcome-copy">
          <span class="eyebrow">YOUR TABLE, YOUR MOMENTS</span>
          <h1>Good food.<br />Great company.</h1>
          <p>Sign in to manage your restaurant account and get ready for your next visit.</p>
          <div class="welcome-note"><strong>One account for every visit</strong><p>Customers and staff sign in with their own accounts.</p></div>
        </div>
        <div class="auth-panel">
          <span class="eyebrow">WELCOME TO GROUP 4</span>
          <h2>{{ mode === 'login' ? 'Welcome back' : 'Create your account' }}</h2>
          <p class="panel-description">{{ mode === 'login' ? 'Sign in with your email and password.' : 'Enter your details to create a customer account.' }}</p>
          <el-form label-position="top" novalidate @submit.prevent="submit">
            <el-form-item v-if="mode === 'register'" label="Name">
              <el-input v-model="form.display_name" maxlength="80" autocomplete="name" required placeholder="Your name" />
            </el-form-item>
            <el-form-item label="Email">
              <el-input v-model="form.email" type="email" maxlength="254" autocomplete="username" required placeholder="name@example.com" />
            </el-form-item>
            <el-form-item label="Password">
              <el-input v-model="form.password" type="password" show-password :autocomplete="mode === 'login' ? 'current-password' : 'new-password'" required placeholder="Enter your password" />
              <span v-if="mode === 'register'" class="field-hint">At least 12 characters; no more than 72 UTF-8 bytes.</span>
            </el-form-item>
            <el-button type="primary" native-type="submit" :loading="busy" class="full-width">{{ mode === 'login' ? 'Sign in' : 'Create account' }}</el-button>
          </el-form>
          <div class="switch-mode">
            {{ mode === 'login' ? 'New here?' : 'Already have an account?' }}
            <el-button link type="primary" :disabled="busy" @click="mode = mode === 'login' ? 'register' : 'login'">{{ mode === 'login' ? 'Register' : 'Back to sign in' }}</el-button>
          </div>
          <p class="auth-footnote">Staff accounts are created by an administrator.</p>
        </div>
      </section>

      <section v-else-if="auth.user" class="dashboard">
        <div class="dashboard-heading">
          <div><span class="eyebrow">MY ACCOUNT</span><h1>Hello, {{ auth.user.display_name }}</h1><p>Welcome to your restaurant account.</p></div>
          <el-button :loading="busy" @click="logout">Sign out</el-button>
        </div>
        <div class="profile-grid">
          <article class="profile-card"><span class="card-label">Account details</span><h2>{{ auth.user.display_name }}</h2><p>{{ auth.user.email }}</p><el-tag effect="plain">{{ roleNames[auth.user.role] }}</el-tag></article>
          <article class="loyalty-card"><span class="card-label">Membership services</span><h2>Make every visit count.</h2><p>Points, membership tiers and coupons will appear here when the loyalty service is connected.</p></article>
        </div>

        <section v-if="auth.user.role === 'admin'" class="admin-panel">
          <div class="section-heading"><div><span class="eyebrow">ADMINISTRATION</span><h2>Account management</h2><p>Manage account roles and access.</p></div><el-button type="primary" @click="creatingStaff = true">Create account</el-button></div>
          <div class="table-scroll"><el-table v-loading="loadingUsers" :data="users" stripe empty-text="No accounts found">
            <el-table-column prop="display_name" label="Name" min-width="140" />
            <el-table-column prop="email" label="Email" min-width="220" />
            <el-table-column label="Role" width="168"><template #default="scope"><el-select :model-value="scope.row.role" aria-label="Change account role" @change="(role: Role) => changeRole(scope.row, role)"><el-option v-for="role in roleChoices" :key="role" :label="roleNames[role]" :value="role" /></el-select></template></el-table-column>
            <el-table-column label="Status" width="112"><template #default="scope"><el-tag :type="scope.row.is_active ? 'success' : 'info'">{{ scope.row.is_active ? 'Active' : 'Inactive' }}</el-tag></template></el-table-column>
            <el-table-column label="Actions" width="132"><template #default="scope"><el-button link :type="scope.row.is_active ? 'danger' : 'primary'" @click="changeStatus(scope.row)">{{ scope.row.is_active ? 'Deactivate' : 'Activate' }}</el-button></template></el-table-column>
          </el-table></div>
          <el-pagination v-model:current-page="page" :page-size="20" :total="total" layout="prev, pager, next" class="pagination" />
        </section>
      </section>
    </main>

    <footer>JC2001 · BMIS GROUP 4 <span>A place for every gathering</span></footer>

    <el-dialog v-model="creatingStaff" title="Create account" width="min(460px, 92vw)" :close-on-click-modal="false" @closed="staff.password = ''">
      <el-form label-position="top" novalidate @submit.prevent="createStaff">
        <el-form-item label="Name"><el-input v-model="staff.display_name" maxlength="80" required autocomplete="off" /></el-form-item>
        <el-form-item label="Email"><el-input v-model="staff.email" type="email" maxlength="254" required autocomplete="off" /></el-form-item>
        <el-form-item label="Initial password"><el-input v-model="staff.password" type="password" show-password required autocomplete="new-password" /><span class="field-hint">At least 12 characters; no more than 72 UTF-8 bytes.</span></el-form-item>
        <el-form-item label="Role"><el-select v-model="staff.role" class="full-width"><el-option v-for="role in roleChoices" :key="role" :label="roleNames[role]" :value="role" /></el-select></el-form-item>
        <el-button type="primary" native-type="submit" :loading="busy" class="full-width">Create account</el-button>
      </el-form>
    </el-dialog>
  </div>
</template>
