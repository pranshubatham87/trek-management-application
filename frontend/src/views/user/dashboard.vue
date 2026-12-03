<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { useTrekkerStore } from '@/stores/trekker'

defineOptions({ name: 'TrekkerDashboard' })

const authStore = useAuthStore()
const trekkerStore = useTrekkerStore()
const route = useRoute()
const bookingNotice = ref('')
const bookingNoticeError = ref(false)
const bookedTrekName = computed(() => route.query.booking === 'success' ? route.query.trek : '')
const activeBookings = computed(() => trekkerStore.bookings.filter((booking) => booking.status !== 'cancelled' && booking.trek_activity_status !== 'completed'))
const featuredTreks = computed(() => trekkerStore.availableTreks.slice(0, 3))
const landscapeImages = [
	'https://images.unsplash.com/photo-1464822759023-fed622ff2c3b?auto=format&fit=crop&w=900&q=80',
	'https://images.unsplash.com/photo-1472396961693-142e6e269027?auto=format&fit=crop&w=900&q=80',
	'https://images.unsplash.com/photo-1500530855697-b586d89ba3ee?auto=format&fit=crop&w=900&q=80',
]

onMounted(async () => {
	await Promise.all([trekkerStore.loadDashboard(), trekkerStore.loadBookings()])
})

async function book(trekId) {
	try {
		const result = await trekkerStore.bookTrek(trekId)
		bookingNoticeError.value = result.email_notification?.status === 'failed'
		bookingNotice.value = result.email_notification?.message
			|| 'Booking successful. A confirmation email has been queued.'
		await trekkerStore.loadBookings()
	} catch {
		// The store exposes the request error.
	}
}

function dateLabel(value) {
	return new Date(`${value}T00:00:00`).toLocaleDateString()
}

function trekImage(trekId) {
	return landscapeImages[(trekId - 1) % landscapeImages.length]
}
</script>

<template>
	<section>
		<div class="d-flex flex-wrap justify-content-between align-items-center gap-3 mb-4">
			<div>
				<p class="text-secondary mb-1">Dashboard</p>
				<h1 class="h2 mb-0">Welcome, {{ authStore.user?.fullname }}</h1>
			</div>
			<RouterLink class="btn btn-outline-primary" :to="{ name: 'trekker-browse' }">Browse all treks</RouterLink>
		</div>

		<div v-if="trekkerStore.error" class="alert alert-danger" role="alert">{{ trekkerStore.error }}</div>
		<div v-if="bookingNotice" class="alert" :class="bookingNoticeError ? 'alert-warning' : 'alert-success'" role="status">{{ bookingNotice }}</div>
		<div v-if="bookedTrekName" class="alert alert-success" role="status">
			<strong>Booking successful.</strong> {{ bookedTrekName }} has been added to your bookings. You can review it below.
			<div v-if="route.query.email === 'queued'">A confirmation email has been queued.</div>
			<div v-else-if="route.query.email === 'failed'" class="mt-1">The booking succeeded, but its email notification could not be queued.</div>
		</div>

		<section class="mb-5" aria-labelledby="available-treks-heading">
			<div class="d-flex justify-content-between align-items-center mb-3"><h2 id="available-treks-heading" class="h4 mb-0">Available Treks</h2><RouterLink class="link-primary text-decoration-none" :to="{ name: 'trekker-browse' }">Browse all →</RouterLink></div>
			<div v-if="!featuredTreks.length" class="alert alert-light border">No treks are available right now.</div>
			<div v-else class="row g-3">
				<div v-for="trek in featuredTreks" :key="trek.id" class="col-md-6 col-xl-4">
					<article class="card h-100 border-0 shadow-sm">
						<div class="ratio ratio-16x9"><img class="card-img-top object-fit-cover" :src="trekImage(trek.id)" :alt="`Mountain landscape near ${trek.location}`"></div>
						<div class="card-body"><h3 class="h5">{{ trek.name }}</h3><p class="mb-1">{{ trek.location }}</p><p class="text-secondary mb-1">{{ trek.difficulty }} · {{ trek.duration_days }} days</p><p class="text-secondary">Slots left: {{ trek.available_slots }}</p><button class="btn btn-outline-primary w-100" type="button" :disabled="trekkerStore.loading || trek.available_slots < 1" @click="book(trek.id)">{{ trek.available_slots > 0 ? 'Book Now' : 'Not Available' }}</button></div>
					</article>
				</div>
			</div>
		</section>

		<section aria-labelledby="booking-history-heading">
			<div class="d-flex justify-content-between align-items-center mb-3"><h2 id="booking-history-heading" class="h4 mb-0">My Bookings</h2><RouterLink class="link-primary text-decoration-none" :to="{ name: 'trekker-bookings' }">View all →</RouterLink></div>
			<div v-if="!trekkerStore.bookedTreks.length" class="alert alert-light border">You have no bookings yet.</div>
			<div v-else class="table-responsive bg-white border rounded"><table class="table table-hover align-middle mb-0"><thead class="table-light"><tr><th>Trek name</th><th>Booking date</th><th>Trek dates</th><th>Status</th><th class="text-end">Action</th></tr></thead><tbody><tr v-for="booking in activeBookings.slice(0, 5)" :key="booking.id"><td><span class="fw-semibold">{{ booking.trek_name }}</span></td><td>{{ new Date(booking.booking_date).toLocaleDateString() }}</td><td>{{ dateLabel(booking.start_date) }} – {{ dateLabel(booking.end_date) }}</td><td><span class="badge" :class="booking.status === 'confirmed' ? 'text-bg-success' : 'text-bg-warning'">{{ booking.status }}</span></td><td class="text-end"><RouterLink class="btn btn-sm btn-outline-primary" :to="{ name: 'trekker-bookings' }">View details</RouterLink></td></tr></tbody></table></div>
		</section>
	</section>
</template>