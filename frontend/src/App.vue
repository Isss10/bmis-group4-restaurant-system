<template>
  <div class="container">
    <h1>Restaurant Ordering System</h1>

    <nav class="page-nav">
      <button @click="currentPage = 'ordering'">Menu</button>
      <button @click="currentPage = 'booking'">Book a Table</button>
      <button @click="currentPage = 'analytics'">Manager Dashboard</button>
      <button @click="currentPage = 'staff'">Staff Desk</button>
    </nav>

    <AnalyticsDashboard v-if="currentPage === 'analytics'" />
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
          <button @click="submitOrder">Submit Order</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import axios from 'axios'
import { ElMessage } from 'element-plus'

import AnalyticsDashboard from './components/AnalyticsDashboard.vue'
import CustomerBooking from './components/CustomerBooking.vue'
import StaffDashboard from './components/StaffDashboard.vue'

const currentPage = ref<'ordering' | 'booking' | 'analytics' | 'staff'>('ordering')

interface Food {
  id: number
  name: string
  price: number
  category: string
}
interface CartItem extends Food {
  count: number
}

const mockFoodList: Food[] = [
  { id: 1, name: 'Signature Fried Rice', price: 18, category: 'Main' },
  { id: 2, name: 'Tomato with Egg', price: 16, category: 'Main' },
  { id: 3, name: 'Coke Chicken Wings', price: 28, category: 'Main' },
  { id: 4, name: 'Seaweed Egg Soup', price: 8, category: 'Soup' },
  { id: 5, name: 'Coca-Cola', price: 4, category: 'Drink' },
  { id: 6, name: 'Spring Rolls', price: 12, category: 'Appetizer' },
]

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
    if (res.data.code === 0) {
      foodList.value = res.data.data
    }
  } catch (err: any) {
    foodList.value = mockFoodList
  }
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

const submitOrder = async () => {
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
    const token = localStorage.getItem("token")
    const res = await axios.post("/api/v1/orders/", submitData, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
    if (res.data.code === 0) {
      ElMessage.success(`Order submitted successfully! Total: $${totalPrice.value}`)
      cart.value = []
      reservationId.value = null
    } else {
      ElMessage.error(`Order failed: ${res.data.message}`)
    }
  } catch (err: any) {
    if (err.response?.data?.detail) {
      ElMessage.error(`Error: ${err.response.data.detail}`)
    } else {
      ElMessage.error("Cannot connect to backend server")
    }
  }
}

onMounted(() => {
  loadMenu()
})
</script>

<style scoped>
.container { max-width: 700px; margin: 30px auto; padding: 0 20px; }
.page-nav { display: flex; gap: 10px; margin-bottom: 20px; }
.page-nav button { padding: 8px 16px; cursor: pointer; }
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