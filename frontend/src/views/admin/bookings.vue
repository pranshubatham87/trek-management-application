<script setup>
import { computed, onMounted, ref } from 'vue'
import { cancel_booking, get_bookings } from '@/services/admin_service'

defineOptions({ name: 'AdminBookings' })

const bookings = ref([])
const query = ref('')
const loading = ref(false)
const error = ref('')
const notice = ref('')
const visibleBookings = computed(() => bookings.value.filter((booking) =>
  `${booking.user_name} ${booking.trek_name} ${booking.id}`.toLowerCase().includes(query.value.toLowerCase()),
))

onMounted(loadBookings)

async function loadBookings() {
  loading.value = true
  error.value = ''
  try {
    const response = await get_bookings()
    bookings.value = response.data.bookings || []
  } catch (requestError) {
    error.value = requestError.response?.data?.message || 'Unable to load bookings.'
  } finally {
    loading.value = false
  }
}

async function cancel(booking) {
  if (!window.confirm(`Cancel booking B${String(booking.id).padStart(3, '0')}?`)) return
  loading.value = true
  error.value = ''
  notice.value = ''
  try {
    const response = await cancel_booking(booking.id)
    notice.value = response.data.message
    await loadBookings()
  } catch (requestError) {
    error.value = requestError.response?.data?.message || 'Unable to cancel booking.'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <section>
    <div class="d-flex flex-wrap justify-content-between align-items-center gap-3 mb-4">
      <div><p class="text-secondary mb-1">Administration</p><h1 class="h2 mb-0">Bookings</h1></div>
      <button class="btn btn-outline-primary" type="button" :disabled="loading" @click="loadBookings">Refresh</button>
    </div>
    <p v-if="error" class="alert alert-danger" role="alert">{{ error }}</p>
    <p v-if="notice" class="alert alert-success" role="status">{{ notice }}</p>
    <div class="input-group mb-3"><span class="input-group-text" aria-hidden="true">⌕</span><input v-model.trim="query" class="form-control" type="search" placeholder="Search bookings..." aria-label="Search bookings"></div>
    <div v-if="loading && !bookings.length" class="text-secondary py-3" role="status">Loading bookings...</div>
    <div v-else-if="!visibleBookings.length" class="alert alert-light border">No bookings found.</div>
    <div v-else class="table-responsive bg-white border rounded">
      <table class="table table-hover align-middle mb-0">
        <thead class="table-light"><tr><th>Booking ID</th><th>User (Trekker)</th><th>Trek</th><th>Booking date</th><th>Status</th><th class="text-end">Action</th></tr></thead>
        <tbody><tr v-for="booking in visibleBookings" :key="booking.id"><td>B{{ String(booking.id).padStart(3, '0') }}</td><td>{{ booking.user_name }}</td><td>{{ booking.trek_name }}</td><td>{{ new Date(booking.booking_date).toLocaleDateString() }}</td><td><span class="badge" :class="booking.status === 'confirmed' ? 'text-bg-success' : booking.status === 'cancelled' ? 'text-bg-secondary' : 'text-bg-warning'">{{ booking.status }}</span></td><td class="text-end"><button v-if="booking.status === 'pending'" class="btn btn-sm btn-outline-danger" type="button" :disabled="loading" @click="cancel(booking)">Cancel</button><span v-else class="text-secondary small">—</span></td></tr></tbody>
      </table>
    </div>
  </section>
</template>
