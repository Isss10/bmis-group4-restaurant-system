<template>
  <div class="booking-container">
    <h2>📅 Book a Table</h2>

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
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import axios from 'axios'
import { ElConfigProvider, ElMessage } from 'element-plus'
import en from 'element-plus/es/locale/lang/en'

const bookingForm = ref({
  slot_date: '',
  slot_start: '18:00:00',
  table_id: 1,
  party_size: 2
})

const myReservations = ref<any[]>([])
const token = localStorage.getItem("token")
const authHeaders = token ? { Authorization: `Bearer ${token}` } : {}

const fetchReservations = async () => {
  try {
    const res = await axios.get('/api/v1/reservations/', { headers: authHeaders })
    if (res.data.code === 0) {
      myReservations.value = res.data.data
    }
  } catch (error) {
    console.error('Failed to fetch reservations', error)
  }
}

const submitBooking = async () => {
  if (!bookingForm.value.slot_date) {
    ElMessage.warning("Please fill in date")
    return
  }
  try {
    const res = await axios.post('/api/v1/reservations/', bookingForm.value, { headers: authHeaders })
    if (res.data.code === 0) {
      ElMessage.success("Reservation created!")
      fetchReservations()
    }
  } catch (error: any) {
    if (error.response?.data?.code === 20001) {
      ElMessage.error("This table and time is already booked.")
    } else {
      ElMessage.error("Failed to create reservation")
    }
  }
}

const cancelBooking = async (id: number) => {
  try {
    const res = await axios.post(`/api/v1/reservations/${id}/cancel`, {}, { headers: authHeaders })
    if (res.data.code === 0) {
      ElMessage.success("Reservation cancelled")
      fetchReservations()
    }
  } catch (error) {
    ElMessage.error("Failed to cancel")
  }
}

onMounted(() => {
  fetchReservations()
})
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
