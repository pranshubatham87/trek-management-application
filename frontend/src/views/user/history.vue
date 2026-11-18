<script setup>
import { computed, onMounted } from 'vue'
import { useTrekkerStore } from '@/stores/trekker'

defineOptions({ name: 'TrekkerHistory' })

const trekkerStore = useTrekkerStore()
const history = computed(() => trekkerStore.bookings.filter((booking) => booking.status === 'cancelled' || booking.trek_activity_status === 'completed'))

onMounted(() => trekkerStore.loadBookings())

function dateLabel(value) {
  return new Date(`${value}T00:00:00`).toLocaleDateString()
}
</script>

<template>
  <section>
    <div class="d-flex flex-wrap justify-content-between align-items-end gap-3 mb-4">
      <div><p class="text-secondary mb-1">Past trips</p><h1 class="h2 mb-0">Trekking History</h1></div>
      <button class="btn btn-outline-primary" type="button" :disabled="trekkerStore.loading" @click="trekkerStore.loadBookings()">Refresh</button>
    </div>
    <div v-if="trekkerStore.error" class="alert alert-danger" role="alert">{{ trekkerStore.error }}</div>
    <div v-if="!trekkerStore.loading && !history.length" class="alert alert-light border">Your completed and cancelled treks will appear here.</div>
    <div v-else-if="history.length" class="table-responsive bg-white border rounded">
      <table class="table table-hover align-middle mb-0">
        <thead class="table-light"><tr><th>Trek name</th><th>Trek dates</th><th>Completed on</th><th>Status</th></tr></thead>
        <tbody><tr v-for="booking in history" :key="booking.id"><td><span class="fw-semibold">{{ booking.trek_name }}</span><div class="small text-secondary">{{ booking.location }}</div></td><td>{{ dateLabel(booking.start_date) }} – {{ dateLabel(booking.end_date) }}</td><td>{{ booking.trek_activity_status === 'completed' ? dateLabel(booking.end_date) : '—' }}</td><td><span class="badge" :class="booking.status === 'cancelled' ? 'text-bg-secondary' : 'text-bg-success'">{{ booking.status === 'cancelled' ? 'Cancelled' : 'Completed' }}</span></td></tr></tbody>
      </table>
    </div>
  </section>
</template>
