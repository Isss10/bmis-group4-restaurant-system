<template>
  <div class="booking-container">
    <h2>📅 Book a Table</h2>

    <p v-if="restoring" role="status">Checking your session…</p>
    <p v-else-if="!isCustomer"><a href="/membership/">Sign in as a customer to book a table</a></p>
    <template v-else>
    <div class="form-group">
      <div class="date-field">
        <label for="booking-date">Date</label>
        <ElConfigProvider :locale="en">
          <el-date-picker
            id="booking-date"
            v-model="bookingForm.slot_date"
            type="date"
            placeholder="Select a date"
            format="DD MMM YYYY"
            value-format="YYYY-MM-DD"
            :empty-values="['', null, undefined]"
            value-on-clear=""
          />
        </ElConfigProvider>
      </div>
      <label>Time:
        <select v-model="bookingForm.slot_start">
          <option value="12:00:00">12:00</option>
          <option value="12:30:00">12:30</option>
          <option value="18:00:00">18:00</option>
          <option value="18:30:00">18:30</option>
          <option value="19:00:00">19:00</option>
        </select>
      </label>
      <label>Table ID: <input type="number" v-model="bookingForm.table_id" min="1" max="20" /></label>
      <label>Guests: <input type="number" v-model="bookingForm.party_size" min="1" /></label>
      <button @click="submitBooking">Book Now</button>
    </div>

    <h3>My Reservations</h3>
    <div v-if="myReservations.length === 0">No reservations yet.</div>
    <ul class="reservation-list">
      <li v-for="res in myReservations" :key="res.id" class="res-item">
        <p>{{ res.slot_date }} at {{ res.slot_start }} - {{ res.party_size }} people (ID: {{ res.id }})</p>
        <span :class="'status-' + res.status.toLowerCase()">Status: {{ res.status }}</span>

        <button v-if="['HELD', 'CONFIRMED'].includes(res.status)" @click="cancelBooking(res.id)" class="cancel-btn">
          Cancel
        </button>
      </li>
    </ul>
    </template>
  </div>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import { ElConfigProvider, ElMessage } from 'element-plus'
import en from 'element-plus/es/locale/lang/en'
import { ApiError, customerSession } from '../customerSession'

const bookingForm = ref({
  slot_date: '',
  slot_start: '18:00:00',
  table_id: 1,
  party_size: 2
})

interface Reservation {
  id: number
  slot_date: string
  slot_start: string
  party_size: number
  status: string
}

const myReservations = ref<Reservation[]>([])
const { user, restoring, isCustomer, request } = customerSession

const fetchReservations = async () => {
  const accountId = user.value?.id
  try {
    const reservations = await request<Reservation[]>('/reservations')
    if (user.value?.id === accountId) myReservations.value = reservations
  } catch (error) {
    if (isCustomer.value) ElMessage.error(error instanceof ApiError ? error.message : 'Failed to load reservations')
  }
}

const submitBooking = async () => {
  if (!bookingForm.value.slot_date) {
    ElMessage.warning("Please fill in date")
    return
  }
  try {
    await request('/reservations/book', { method: 'POST', body: JSON.stringify(bookingForm.value) })
    ElMessage.success('Reservation created!')
    await fetchReservations()
  } catch (error) {
    ElMessage.error(error instanceof ApiError ? error.message : 'Failed to create reservation')
  }
}

const cancelBooking = async (id: number) => {
  try {
    await request(`/reservations/${id}/cancel`, { method: 'POST' })
    ElMessage.success('Reservation cancelled')
    await fetchReservations()
  } catch (error) {
    ElMessage.error(error instanceof ApiError ? error.message : 'Failed to cancel reservation')
  }
}

watch(() => user.value?.id, () => {
  myReservations.value = []
  if (isCustomer.value) void fetchReservations()
}, { immediate: true })
</script>

<style scoped>
.booking-container { max-width: 600px; margin: 20px auto; padding: 20px; border: 1px solid #ddd; border-radius: 8px; }
.form-group { display: flex; gap: 10px; margin-bottom: 20px; align-items: center; flex-wrap: wrap; }
.date-field { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.reservation-list { list-style: none; padding: 0; }
.res-item { border-bottom: 1px solid #eee; padding: 10px 0; display: flex; justify-content: space-between; align-items: center; }
.status-held { color: orange; font-weight: bold; }
.status-confirmed { color: green; font-weight: bold; }
.status-cancelled { color: red; font-weight: bold; }
.cancel-btn { background: #ff4d4f; color: white; border: none; border-radius: 4px; padding: 4px 8px; cursor: pointer; }
</style>
