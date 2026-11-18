<script setup>
import { computed, onMounted, ref } from 'vue'
import { useAdminUserStore } from '@/stores/admin_user'
import { get_bookings } from '@/services/admin_service'

defineOptions({ name: 'AdminDashboard' })

const adminStore = useAdminUserStore()
const bookings = ref([])
const bookingError = ref('')
const recentBookings = computed(() => bookings.value.slice(0, 5))

onMounted(async () => {
  await Promise.all([adminStore.loadDashboard(), loadBookings()])
})

async function loadBookings() {
  try {
    const response = await get_bookings()
    bookings.value = response.data.bookings || []
  } catch (error) {
    bookingError.value = error.response?.data?.message || 'Unable to load recent bookings.'
  }
}

async function downloadMonthlyReport() {
  try {
    await adminStore.exportMonthlyReport()
  } catch {
    // Store handles the error state.
  }
}
</script>

<template>
  <section>
    <div class="d-flex justify-content-between align-items-center mb-3">
      <h1 class="h2 mb-0">Dashboard</h1>
      <div class="d-flex gap-2">
        <button class="btn btn-outline-primary" type="button" :disabled="adminStore.loading" @click="adminStore.refreshDashboard()">
          Refresh
        </button>
        <button class="btn btn-primary" type="button" :disabled="adminStore.loading" @click="downloadMonthlyReport">
          Download Monthly Report
        </button>
      </div>
    </div>
    <p v-if="adminStore.error" class="alert alert-danger">{{ adminStore.error }}</p>
    <div v-if="adminStore.dashboard" class="row g-3">
      <div class="col-sm-6 col-xl-3" v-for="item in [
        ['Treks', adminStore.dashboard.total_treks],
        ['Trekkers', adminStore.dashboard.total_users],
        ['Staff', adminStore.dashboard.total_staff],
        ['Bookings', adminStore.dashboard.total_bookings]
      ]" :key="item[0]">
        <div class="card h-100 border-0 shadow-sm">
          <div class="card-body d-flex justify-content-between align-items-center">
            <div><h2 class="h6 text-secondary">{{ item[0] }}</h2><p class="display-6 mb-0">{{ item[1] }}</p></div>
            <span class="fs-2 text-primary" aria-hidden="true">{{ item[0] === 'Treks' ? '▲' : item[0] === 'Bookings' ? '▣' : '♙' }}</span>
          </div>
        </div>
      </div>
    </div>
    <section class="mt-5" aria-labelledby="recent-bookings-heading">
      <div class="d-flex justify-content-between align-items-center mb-3">
        <h2 id="recent-bookings-heading" class="h4 mb-0">Recent bookings</h2>
        <RouterLink class="link-primary fw-semibold text-decoration-none" :to="{ name: 'admin-bookings' }">View all bookings →</RouterLink>
      </div>
      <p v-if="bookingError" class="alert alert-warning" role="alert">{{ bookingError }}</p>
      <div v-else-if="!recentBookings.length" class="alert alert-light border">No bookings to show.</div>
      <div v-else class="table-responsive bg-white border rounded">
        <table class="table table-hover align-middle mb-0">
          <thead class="table-light"><tr><th>Booking ID</th><th>User (Trekker)</th><th>Trek</th><th>Booking date</th><th>Status</th></tr></thead>
          <tbody><tr v-for="booking in recentBookings" :key="booking.id"><td>B{{ String(booking.id).padStart(3, '0') }}</td><td>{{ booking.user_name }}</td><td>{{ booking.trek_name }}</td><td>{{ new Date(booking.booking_date).toLocaleDateString() }}</td><td><span class="badge" :class="booking.status === 'confirmed' ? 'text-bg-success' : booking.status === 'cancelled' ? 'text-bg-secondary' : 'text-bg-warning'">{{ booking.status }}</span></td></tr></tbody>
        </table>
      </div>
    </section>
  </section>
</template>
