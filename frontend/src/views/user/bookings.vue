<script setup>
import { computed, onMounted } from 'vue'
import { ref } from 'vue'
import { useTrekkerStore } from '@/stores/trekker'

defineOptions({ name: 'TrekkerBookings' })

const trekkerStore = useTrekkerStore()
const notice = ref('')
const actionError = ref('')
const currentBookings = computed(() => trekkerStore.bookings.filter((booking) => booking.status !== 'cancelled' && booking.trek_activity_status !== 'completed'))

onMounted(() => trekkerStore.loadBookings())

async function cancelBooking(bookingId) {
  notice.value = ''
  actionError.value = ''
  try {
    const result = await trekkerStore.cancelBooking(bookingId)
    notice.value = result.message
    if (result.email_notification?.status === 'failed') {
      actionError.value = result.email_notification.message
    } else if (result.email_notification?.status === 'queued') {
      notice.value += ' Cancellation email queued.'
    }
  } catch (error) {
    actionError.value = error.response?.data?.message || trekkerStore.error
  }
}

async function pay(bookingId) {
  notice.value = ''
  actionError.value = ''
  try {
    const result = await trekkerStore.simulatePayment(bookingId)
    notice.value = result.message
  } catch (error) {
    actionError.value = error.response?.data?.message || trekkerStore.error
  }
}

async function downloadBookingHistory() {
  notice.value = 'Preparing your booking history CSV…'
  actionError.value = ''
  try {
    await trekkerStore.exportBookings()
    notice.value = 'Your booking history CSV is ready.'
  } catch (error) {
    actionError.value = error.response?.data?.message || error.message || trekkerStore.error
    notice.value = ''
  }
}

function dateLabel(value) {
  return new Date(`${value}T00:00:00`).toLocaleDateString()
}
</script>

<template>
  <section>
    <div class="d-flex flex-wrap justify-content-between align-items-end gap-3 mb-4">
      <div><p class="text-secondary mb-1">Your trips</p><h1 class="h2 mb-0">My Bookings</h1></div>
      <div class="d-flex gap-2">
        <button class="btn btn-outline-primary" type="button" :disabled="trekkerStore.loading" @click="trekkerStore.loadBookings()">Refresh</button>
        <button class="btn btn-primary" type="button" :disabled="trekkerStore.loading" @click="downloadBookingHistory">{{ trekkerStore.loading ? 'Preparing CSV…' : 'Download CSV' }}</button>
      </div>
    </div>
    <div v-if="trekkerStore.error" class="alert alert-danger" role="alert">{{ trekkerStore.error }}</div>
    <div v-if="actionError" class="alert alert-danger" role="alert">{{ actionError }}</div>
    <div v-if="notice" class="alert alert-success" role="status">{{ notice }}</div>
    <div v-if="!trekkerStore.loading && !currentBookings.length" class="alert alert-light border">You have no active bookings. <RouterLink :to="{ name: 'trekker-browse' }">Browse available treks</RouterLink>.</div>
    <div v-else-if="currentBookings.length" class="table-responsive bg-white border rounded">
      <table class="table table-hover align-middle mb-0">
        <thead class="table-light"><tr><th>Trek name</th><th>Dates</th><th>Booked on</th><th>Status</th><th>Payment</th><th class="text-end">Action</th></tr></thead>
        <tbody><tr v-for="booking in currentBookings" :key="booking.id"><td><span class="fw-semibold">{{ booking.trek_name }}</span><div class="small text-secondary">{{ booking.location }}</div></td><td>{{ dateLabel(booking.start_date) }} – {{ dateLabel(booking.end_date) }}</td><td>{{ new Date(booking.booking_date).toLocaleDateString() }}</td><td><span class="badge" :class="booking.status === 'confirmed' ? 'text-bg-success' : 'text-bg-warning'">{{ booking.status }}</span></td><td><span class="badge" :class="booking.payment_status === 'paid' ? 'text-bg-success' : 'text-bg-secondary'">{{ booking.payment_status }}</span></td><td class="text-end text-nowrap"><button v-if="booking.payment_status !== 'paid' && booking.status === 'confirmed'" class="btn btn-sm btn-outline-success me-2" type="button" :disabled="trekkerStore.loading" @click="pay(booking.id)">Simulate payment</button><button v-if="booking.status === 'confirmed' || booking.status === 'pending'" class="btn btn-sm btn-outline-danger" type="button" :disabled="trekkerStore.loading" @click="cancelBooking(booking.id)">Cancel</button></td></tr></tbody>
      </table>
    </div>
  </section>
</template>
