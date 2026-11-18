<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useStaffStore } from '@/stores/staff'

const route = useRoute()
const staffStore = useStaffStore()
const additionalSlots = ref(1)
const slotsToRemove = ref(1)
const notice = ref('')
const trekId = computed(() => Number(route.params.trekId))
const trek = computed(() => staffStore.selectedTrek)

onMounted(() => staffStore.loadTrek(trekId.value))
watch(trekId, (id) => staffStore.loadTrek(id))

async function addSlots() {
	notice.value = ''
	try {
		const result = await staffStore.addSlots(trekId.value, additionalSlots.value)
		notice.value = result.message
	} catch {
		// The store exposes the request error.
	}
}

async function removeSlots() {
	notice.value = ''
	try {
		const result = await staffStore.removeSlots(trekId.value, slotsToRemove.value)
		notice.value = result.message
	} catch {
		// The store exposes the request error.
	}
}

async function setTrekStatus(status) {
	notice.value = ''
	try {
		const result = await staffStore.updateTrekStatus(trekId.value, status)
		notice.value = result.message
	} catch {
		// The store exposes the request error.
	}
}

async function setParticipantStatus(bookingId, status) {
	notice.value = ''
	try {
		const result = await staffStore.updateParticipantStatus(trekId.value, bookingId, status)
		notice.value = result.message
	} catch {
		// The store exposes the request error.
	}
}
</script>

<template>
	<section>
		<div class="mb-4">
			<RouterLink :to="{ name: 'staff-dashboard' }" class="link-secondary text-decoration-none">← Assigned treks</RouterLink>
			<div class="d-flex flex-wrap justify-content-between align-items-start gap-3 mt-3">
				<div v-if="trek"><p class="text-secondary mb-1">Trek management</p><h1 class="h2 mb-1">{{ trek.name }}</h1><p class="mb-0 text-secondary">{{ trek.location }} · {{ trek.difficulty }} · {{ trek.duration }} days</p></div>
				<div v-else><h1 class="h2">Trek details</h1></div>
				<span v-if="trek" class="badge fs-6" :class="trek.status === 'completed' ? 'text-bg-success' : trek.status === 'started' ? 'text-bg-primary' : 'text-bg-secondary'">{{ trek.status }}</span>
			</div>
		</div>
		<div v-if="staffStore.error" class="alert alert-danger" role="alert">{{ staffStore.error }}</div>
		<div v-if="notice" class="alert alert-success" role="status">{{ notice }}</div>
		<div v-if="staffStore.loading && !trek" class="text-secondary py-3" role="status">Loading trek…</div>
		<div v-else-if="!trek" class="alert alert-warning">This trek could not be loaded or is not assigned to you.</div>
		<template v-else>
			<div class="row g-3 mb-4">
				<div class="col-md-4"><div class="card h-100"><div class="card-body"><p class="text-secondary mb-1">Participants</p><p class="h3 mb-0">{{ staffStore.participants.length }}</p></div></div></div>
				<div class="col-md-4"><div class="card h-100"><div class="card-body"><p class="text-secondary mb-1">Available slots</p><p class="h3 mb-0">{{ trek.available_slots }} / {{ trek.total_slots }}</p></div></div></div>
				<div class="col-md-4"><div class="card h-100"><div class="card-body"><p class="text-secondary mb-1">Dates</p><p class="h6 mb-0">{{ new Date(`${trek.start_date}T00:00:00`).toLocaleDateString() }} – {{ new Date(`${trek.end_date}T00:00:00`).toLocaleDateString() }}</p></div></div></div>
			</div>

			<div class="row g-4 mb-5">
				<div class="col-lg-5">
					<section class="border rounded p-3 h-100" aria-labelledby="trek-controls-heading">
						<h2 id="trek-controls-heading" class="h5 mb-3">Trek controls</h2>
						<div class="row g-3 mb-4">
							<form class="col-md-6" @submit.prevent="addSlots">
								<label for="additional-slots" class="form-label">Add slots</label>
								<div class="input-group"><input id="additional-slots" v-model.number="additionalSlots" class="form-control" type="number" min="1" step="1" required><button class="btn btn-outline-primary" type="submit" :disabled="staffStore.loading || trek.status === 'started' || trek.status === 'completed'">Add</button></div>
							</form>
							<form class="col-md-6" @submit.prevent="removeSlots">
								<label for="slots-to-remove" class="form-label">Remove unbooked slots</label>
								<div class="input-group"><input id="slots-to-remove" v-model.number="slotsToRemove" class="form-control" type="number" min="1" :max="trek.available_slots" required><button class="btn btn-outline-danger" type="submit" :disabled="staffStore.loading || trek.status === 'started' || trek.status === 'completed' || trek.available_slots < 1">Remove</button></div>
							</form>
						</div>
						<div class="d-flex flex-wrap gap-2">
							<button v-if="trek.status === 'open'" class="btn btn-outline-secondary" type="button" :disabled="staffStore.loading" @click="setTrekStatus('closed')">Close bookings</button>
							<button v-if="trek.status === 'closed'" class="btn btn-outline-primary" type="button" :disabled="staffStore.loading" @click="setTrekStatus('open')">Reopen bookings</button>
							<button v-if="trek.status === 'open'" class="btn btn-primary" type="button" :disabled="staffStore.loading" @click="setTrekStatus('started')">Mark started</button>
							<button v-if="trek.status === 'started'" class="btn btn-success" type="button" :disabled="staffStore.loading || !staffStore.participants.some((participant) => participant.status === 'confirmed')" @click="setTrekStatus('completed')">Mark completed</button>
						</div>
						<p v-if="trek.status === 'started' && !staffStore.participants.some((participant) => participant.status === 'confirmed')" class="form-text mt-2 mb-0">At least one confirmed participant is required to complete this trek.</p>
					</section>
				</div>
				<div class="col-lg-7"><section class="border rounded p-3 h-100" aria-labelledby="description-heading"><h2 id="description-heading" class="h5">Description</h2><p class="mb-0 text-secondary">{{ trek.description }}</p></section></div>
			</div>

			<section aria-labelledby="participants-heading">
				<div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
					<h2 id="participants-heading" class="h4 mb-0">Participants</h2>
					<button class="btn btn-sm btn-outline-secondary" type="button" :disabled="staffStore.loading" @click="staffStore.loadParticipants(trekId)">Refresh</button>
				</div>
				<div v-if="!staffStore.participants.length" class="alert alert-light border">No active participants are registered for this trek.</div>
				<div v-else class="table-responsive">
					<table class="table table-hover align-middle">
						<thead><tr><th scope="col">Participant</th><th scope="col">Contact</th><th scope="col">Booked</th><th scope="col">Status</th><th scope="col"><span class="visually-hidden">Actions</span></th></tr></thead>
						<tbody>
							<tr v-for="participant in staffStore.participants" :key="participant.booking_id">
								<td><span class="fw-semibold">{{ participant.name }}</span><div class="small text-secondary">{{ participant.email }}</div></td>
								<td>{{ participant.contact_no }}</td><td>{{ new Date(participant.booking_date).toLocaleDateString() }}</td>
								<td><span class="badge" :class="participant.status === 'confirmed' ? 'text-bg-success' : 'text-bg-warning'">{{ participant.status }}</span></td>
								<td class="text-end"><div v-if="trek.status !== 'started' && trek.status !== 'completed'" class="d-inline-flex gap-2"><button v-if="participant.status === 'pending'" class="btn btn-sm btn-outline-success" type="button" :disabled="staffStore.loading" @click="setParticipantStatus(participant.booking_id, 'confirmed')">Confirm</button><button class="btn btn-sm btn-outline-danger" type="button" :disabled="staffStore.loading" @click="setParticipantStatus(participant.booking_id, 'cancelled')">Cancel</button></div></td>
							</tr>
						</tbody>
					</table>
				</div>
			</section>
		</template>
	</section>
</template>