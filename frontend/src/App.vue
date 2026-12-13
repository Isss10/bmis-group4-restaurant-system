<template>
  <div class="container" :class="{ 'analytics-container': currentPage === 'analytics' }">
    <h1 class="page-title">Restaurant Ordering System</h1>

    <nav class="page-nav">
      <button @click="navigateTo('ordering')">Menu</button>
      <button @click="navigateTo('booking')">Book a Table</button>
      <button @click="navigateTo('analytics')">Manager Dashboard</button>
      <button @click="navigateTo('staff')">Staff Desk</button>
      <a href="/membership/">{{ account ? 'My Account' : 'Sign in or register' }}</a>
    </nav>

    <AnalyticsDashboard
      v-if="currentPage === 'analytics' && !restoringAccount && canViewAnalytics"
    />
    <section
      v-else-if="currentPage === 'analytics' && restoringAccount"
      class="session-message"
      role="status"
    >
      Restoring manager session…
    </section>
    <section v-else-if="currentPage === 'analytics'" class="session-message">
      <p>Sign in with a manager or administrator account to view analytics.</p>
      <a href="/membership/">Sign in</a>
    </section>
    <CustomerBooking v-else-if="currentPage === 'booking'" />
    <StaffDashboard v-else-if="currentPage === 'staff'" />

    <div v-else>
      <div class="category-bar">
        <button
          v-for="cat in categoryList"
          :key="cat"
          :class="{ active: selectedCategory === cat }"
          @click="selectedCategory = cat"
        >
          {{ cat }}
        </button>
      </div>

      <p v-if="menuUnavailable" role="alert">
        Menu unavailable. <button @click="loadMenu">Retry menu</button>
      </p>
      <div class="food-list">
        <div class="food-item" v-for="food in filteredFoodList" :key="food.id">
          <h3>{{ food.name }}</h3>
          <p>Price: ${{ food.price }}</p>
          <p class="category-tag">{{ food.category }}</p>
          <button @click="addToCart(food)">Add to Cart</button>
        </div>
      </div>

      <div class="cart">
        <h2>🛒 Shopping Cart</h2>
        <div v-if="cart.length === 0" class="empty">Your cart is empty</div>
        <div v-for="(item, index) in cart" :key="index" class="cart-item">
          {{ item.name }} × {{ item.count }} = ${{ item.price * item.count }}
          <button @click="reduceCount(index)" :disabled="item.count <= 1">-</button>
        </div>
        <div v-if="cart.length > 0" class="total">
          <p>Total: ${{ totalPrice }}</p>
          <label>Name on order <input v-model.trim="customerName" maxlength="100" /></label>
          <br />
          <label>Reservation ID (Required) <input type="number" v-model.number="reservationId" /></label>
          <span v-if="restoringAccount" role="status">Checking your session…</span>
          <button v-else-if="isCustomer" @click="submitOrder">Submit Order</button>
          <a v-else href="/membership/">Sign in as a customer to order</a>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onBeforeUnmount, defineAsyncComponent } from 'vue'
import axios from 'axios'
import { ElMessage } from 'element-plus'
import CustomerBooking from './components/CustomerBooking.vue'
import StaffDashboard from './components/StaffDashboard.vue'
import { ApiError, customerSession } from './customerSession'

const AnalyticsDashboard = defineAsyncComponent(
  () => import('./components/AnalyticsDashboard.vue')
)

type Page = 'ordering' | 'booking' | 'analytics' | 'staff'

const pageFromPath = (path: string): Page =>
  path.replace(/\/+$/, '') === '/manager' ? 'analytics' : 'ordering'

const currentPage = ref<Page>(pageFromPath(window.location.pathname))
const { user: account, restoring: restoringAccount, isCustomer } = customerSession
const canViewAnalytics = computed(
  () => account.value?.role === 'manager' || account.value?.role === 'admin',
)

const navigateTo = (page: Page) => {
  currentPage.value = page
  const path = page === 'analytics' ? '/manager' : '/'
  if (window.location.pathname !== path) window.history.pushState({}, '', path)
}

const syncPageFromPath = () => {
  currentPage.value = pageFromPath(window.location.pathname)
}

interface Food {
  id: number
  name: string
  price: number
  category: string
}
interface CartItem extends Food {
  count: number
}

const menuUnavailable = ref(false)
const foodList = ref<Food[]>([])
const customerName = ref("")
const reservationId = ref<number | null>(null)
const cart = ref<CartItem[]>([])
const selectedCategory = ref<string>('All')

const categoryList = computed(() => {
  const cats = new Set(foodList.value.map(f => f.category))
  return ['All', ...cats]
})

const filteredFoodList = computed(() => {
  if (selectedCategory.value === 'All') return foodList.value
  return foodList.value.filter(f => f.category === selectedCategory.value)
})

const loadMenu = async () => {
  try {
    const res = await axios.get("/api/v1/orders/menu")
    if (res.data.code === 0 && Array.isArray(res.data.data)) {
      foodList.value = res.data.data
      menuUnavailable.value = false
      return
    }
  } catch {
    // A failed request must never expose sample dish IDs for ordering.
  }
  foodList.value = []
  menuUnavailable.value = true
}

const addToCart = (food: Food) => {
  const found = cart.value.find(i => i.id === food.id)
  if (found) {
    found.count++
  } else {
    cart.value.push({ ...food, count: 1 })
  }
}

const reduceCount = (index: number) => {
  const item = cart.value[index]
  item.count--
  if (item.count <= 0) {
    cart.value.splice(index, 1)
  }
}

const totalPrice = computed(() => {
  return cart.value.reduce((sum, item) => sum + item.price * item.count, 0)
})

const orderErrorMessages: Record<number, string> = {
  10001: 'Check your order details and try again.',
  20003: 'Choose an active reservation before placing an order.',
  30001: 'Sign in as a customer to place an order.',
  30002: 'Your session has expired. Sign in and try again.',
  30003: 'Only a customer account can place an order.',
  40001: 'Check that the reservation belongs to your account and try again.',
}

const showOrderError = (code: number | undefined) => {
  ElMessage.error(orderErrorMessages[code ?? 0] ?? 'Could not place the order. Please try again.')
}

const submitOrder = async () => {
  if (!isCustomer.value) return
  if (cart.value.length === 0) {
    ElMessage.warning("Cart is empty, cannot submit order")
    return
  }
  if (!reservationId.value) {
    ElMessage.warning("Please enter a valid Reservation ID to place an order")
    return
  }

  try {
    const submitData = {
      reservation_id: reservationId.value,
      customer_name: customerName.value || "Guest",
      items: cart.value.map(item => ({
        dish_id: item.id,
        quantity: item.count
      }))
    }
    await customerSession.request('/orders/', {
      method: 'POST', body: JSON.stringify(submitData),
    })
    ElMessage.success(`Order submitted successfully! Total: $${totalPrice.value}`)
    cart.value = []
    reservationId.value = null
  } catch (err: unknown) {
    if (err instanceof ApiError) {
      showOrderError(err.status === 401 ? 30002 : err.code)
      return
    }
    ElMessage.error("Cannot connect to backend server")
  }
}

onMounted(() => {
  window.addEventListener('popstate', syncPageFromPath)
  loadMenu()
  void customerSession.restore().catch(() => ElMessage.error('Could not check your session. Reload to try again.'))
})

onBeforeUnmount(() => {
  window.removeEventListener('popstate', syncPageFromPath)
})
</script>

<style scoped>
.container { width: 100%; max-width: 740px; margin: 30px auto; padding: 0 20px; box-sizing: border-box; }
.container.analytics-container { max-width: 1126px; width: 100%; }
.page-title {
  margin: 0 0 24px;
  font-size: clamp(2.25rem, 5.2vw, 3.8rem);
  line-height: 1.08;
  font-weight: 650;
  letter-spacing: -0.045em;
  text-align: left;
  text-wrap: balance;
}
.page-nav { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin-bottom: 20px; }
.page-nav button { margin-left: 0; padding: 8px 16px; cursor: pointer; }
.category-bar { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 20px; }
.category-bar button { padding: 6px 12px; border: 1px solid #ccc; background: #fff; border-radius: 6px; cursor: pointer; }
.category-bar button.active { background: #222; color: white; border-color: #222; }
.food-list { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-bottom: 30px; }
.food-item { border: 1px solid #ddd; padding: 12px; border-radius: 8px; }
.category-tag { font-size: 0.8rem; color: #666; margin: 4px 0; }
.cart { border: 1px solid #ccc; padding: 16px; border-radius: 8px; }
.cart-item { margin: 6px 0; }
button { margin-left: 8px; padding: 4px 8px; cursor: pointer; }
</style>
