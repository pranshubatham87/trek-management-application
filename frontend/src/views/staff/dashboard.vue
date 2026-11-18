<script setup>
import { computed, onMounted } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { useStaffStore } from '@/stores/staff'

defineOptions({ name: 'StaffDashboard' })

const authStore = useAuthStore()
const staffStore = useStaffStore()
const participantCount = computed(() => staffStore.treks.reduce((total, trek) => total + trek.registered_users, 0))
const ongoingCount = computed(() => staffStore.treks.filter((trek) => trek.status === 'started').length)

onMounted(async () => {
	try {
		await staffStore.loadDashboard()
	} catch {
		// The store exposes the request error in the dashboard.
	}
})
</script>

<template>
	<section>
		<div class="d-flex flex-wrap justify-content-between align-items-center gap-3 mb-4">
			<div><p class="text-secondary mb-1">My dashboard</p><h1 class="h2 mb-0">Welcome, {{ authStore.user?.fullname }}</h1></div>
			<button class="btn btn-outline-primary" type="button" :disabled="staffStore.loading" @click="staffStore.loadDashboard()">Refresh</button>
		</div>
		<div v-if="staffStore.error" class="alert alert-danger" role="alert">{{ staffStore.error }}</div>
		<div class="row g-3 mb-4">
			<div v-for="item in [['Assigned Treks', staffStore.dashboard?.assigned_treks ?? 0, '▣'], ['Total Participants', participantCount, '♧'], ['Ongoing Treks', ongoingCount, '▲']]" :key="item[0]" class="col-sm-6 col-xl-4"><div class="card h-100 border-0 shadow-sm"><div class="card-body d-flex justify-content-between align-items-center"><div><p class="text-secondary mb-1">{{ item[0] }}</p><p class="display-6 mb-0">{{ item[1] }}</p></div><span class="fs-1 text-primary" aria-hidden="true">{{ item[2] }}</span></div></div></div>
		</div>
		<h2 class="h4 mb-3">My Assigned Treks</h2>
		<div v-if="staffStore.loading && !staffStore.dashboard" class="text-secondary py-3" role="status">Loading assigned treks…</div>
		<div v-else-if="!staffStore.treks.length" class="alert alert-light border">No treks have been assigned to you yet.</div>
		<div v-else class="table-responsive">
			<table class="table table-hover align-middle">
				<thead class="table-light"><tr><th scope="col">Trek name</th><th scope="col">Dates</th><th scope="col">Participants</th><th scope="col">Slots</th><th scope="col">Status</th><th scope="col"><span class="visually-hidden">Action</span></th></tr></thead>
				<tbody>
					<tr v-for="trek in staffStore.treks" :key="trek.id">
						<td class="fw-semibold">{{ trek.name }}<div class="small text-secondary">{{ trek.location }}</div></td><td>{{ new Date(`${trek.start_date}T00:00:00`).toLocaleDateString() }} – {{ new Date(`${trek.end_date}T00:00:00`).toLocaleDateString() }}</td><td>{{ trek.registered_users }}</td><td>{{ trek.available_slots }} / {{ trek.total_slots }}</td><td><span class="badge" :class="trek.status === 'open' ? 'text-bg-success' : trek.status === 'completed' ? 'text-bg-secondary' : 'text-bg-warning'">{{ trek.status }}</span></td>
						<td class="text-end"><RouterLink class="btn btn-sm btn-outline-primary" :to="{ name: 'staff-trek-detail', params: { trekId: trek.id } }">Manage</RouterLink></td>
					</tr>
				</tbody>
			</table>
		</div>
	</section>
</template>