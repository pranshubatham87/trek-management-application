<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import {
	add_trek,
	approve_trek,
	assign_staff_to_trek,
	delete_trek,
	get_staff,
	get_treks,
	unassign_staff_from_trek,
	update_trek,
} from '@/services/admin_service'

const treks = ref([])
const staff = ref([])
const loading = ref(false)
const error = ref('')
const notice = ref('')
const selectedStaff = reactive({})
const query = ref('')
const showForm = ref(false)
const editingTrekId = ref(null)
const form = reactive({
	trek_name: '',
	location: '',
	difficulty: 'Easy',
	duration_days: 2,
	total_slots: 10,
	start_date: '',
	end_date: '',
	description: '',
})
const filteredTreks = computed(() => treks.value.filter((trek) =>
	`${trek.id} ${trek.name} ${trek.location} ${trek.difficulty}`.toLowerCase().includes(query.value.toLowerCase()),
))

onMounted(async () => {
	await Promise.all([loadTreks(), loadStaff()])
})

async function loadTreks() {
	try {
		const response = await get_treks()
		treks.value = response.data.treks || []
		for (const trek of treks.value) {
			selectedStaff[trek.id] = trek.staff_id ?? ''
		}
	} catch (requestError) {
		if (requestError.response?.status === 404) {
			treks.value = []
		} else {
			error.value = requestError.response?.data?.message || 'Unable to load treks.'
		}
	}
}

async function loadStaff() {
	try {
		const response = await get_staff()
		staff.value = (response.data.all_staff || []).filter((person) => person.is_active)
	} catch (requestError) {
		if (requestError.response?.status !== 404) {
			error.value = requestError.response?.data?.message || 'Unable to load staff for assignment.'
		}
	}
}

async function refresh() {
	loading.value = true
	error.value = ''
	await Promise.all([loadTreks(), loadStaff()])
	loading.value = false
}

async function createTrek() {
	editingTrekId.value = null
	showForm.value = true
}

function resetForm() {
	Object.assign(form, {
		trek_name: '', location: '', difficulty: 'Easy', duration_days: 2,
		total_slots: 10, start_date: '', end_date: '', description: '',
	})
}

function beginEdit(trek) {
	editingTrekId.value = trek.id
	Object.assign(form, {
		trek_name: trek.name,
		location: trek.location,
		difficulty: trek.difficulty,
		duration_days: trek.duration_days,
		total_slots: trek.total_slots,
		start_date: trek.start_date,
		end_date: trek.end_date,
		description: trek.description,
	})
	showForm.value = true
}

function closeForm() {
	showForm.value = false
	editingTrekId.value = null
	resetForm()
}

async function saveTrek() {
	loading.value = true
	error.value = ''
	notice.value = ''
	try {
		const trekData = {
			...form,
			duration_days: Number(form.duration_days),
			total_slots: Number(form.total_slots),
		}
		const response = editingTrekId.value
			? await update_trek(editingTrekId.value, trekData)
			: await add_trek(trekData)
		notice.value = response.data.message
		closeForm()
		await loadTreks()
	} catch (requestError) {
		error.value = requestError.response?.data?.message || requestError.response?.data?.error || 'Unable to save trek.'
	} finally {
		loading.value = false
	}
}

async function approve(trek) {
	loading.value = true
	error.value = ''
	notice.value = ''
	try {
		const response = await approve_trek(trek.id)
		notice.value = response.data.message
		trek.status = 'approved'
		trek.activity_status = 'open'
	} catch (requestError) {
		error.value = requestError.response?.data?.message || 'Unable to approve trek.'
	} finally {
		loading.value = false
	}
}

async function assignStaff(trek) {
	const staffId = selectedStaff[trek.id]
	if (!staffId) return
	loading.value = true
	error.value = ''
	notice.value = ''
	try {
		const response = await assign_staff_to_trek(trek.id, staffId)
		notice.value = response.data.message
		const person = staff.value.find((item) => item.id === Number(staffId))
		trek.staff_id = Number(staffId)
		trek.staff_name = person?.fullname || ''
		selectedStaff[trek.id] = ''
	} catch (requestError) {
		error.value = requestError.response?.data?.message || 'Unable to assign staff to trek.'
	} finally {
		loading.value = false
	}
}

async function unassignStaff(trek) {
	loading.value = true
	error.value = ''
	notice.value = ''
	try {
		const response = await unassign_staff_from_trek(trek.id)
		notice.value = response.data.message
		trek.staff_id = null
		trek.staff_name = null
	} catch (requestError) {
		error.value = requestError.response?.data?.message || 'Unable to remove staff assignment.'
	} finally {
		loading.value = false
	}
}

async function remove(trek) {
	if (!window.confirm(`Delete ${trek.name}?`)) return
	loading.value = true
	error.value = ''
	notice.value = ''
	try {
		const response = await delete_trek(trek.id)
		notice.value = response.data.message
		treks.value = treks.value.filter((item) => item.id !== trek.id)
	} catch (requestError) {
		error.value = requestError.response?.data?.message || 'Unable to delete trek.'
	} finally {
		loading.value = false
	}
}
</script>

<template>
	<section>
		<div class="d-flex flex-wrap justify-content-between align-items-center gap-3 mb-4">
			<div>
				<p class="text-secondary mb-1">Administration</p>
				<h1 class="h2 mb-0">Manage treks</h1>
			</div>
			<div class="d-flex gap-2">
				<button class="btn btn-primary" type="button" :disabled="loading" @click="createTrek">Create trek</button>
				<button class="btn btn-outline-primary" type="button" :disabled="loading" @click="refresh">Refresh</button>
			</div>
		</div>

		<p v-if="error" class="alert alert-danger" role="alert">{{ error }}</p>
		<p v-if="notice" class="alert alert-success" role="status">{{ notice }}</p>
		<div class="input-group mb-3"><span class="input-group-text" aria-hidden="true">⌕</span><input v-model.trim="query" class="form-control" type="search" placeholder="Search treks..." aria-label="Search treks"></div>

		<section v-if="showForm" class="card mb-4" aria-labelledby="add-trek-heading">
			<div class="card-header d-flex justify-content-between align-items-center">
				<h2 id="add-trek-heading" class="h5 mb-0">{{ editingTrekId ? 'Edit trek' : 'Create trek' }}</h2>
				<button class="btn-close" type="button" aria-label="Close form" @click="closeForm"></button>
			</div>
			<div class="card-body">
			<form class="row g-3" @submit.prevent="saveTrek">
				<div class="col-md-6"><label class="form-label" for="trek-name">Trek name</label><input id="trek-name" v-model.trim="form.trek_name" class="form-control" required maxlength="150"></div>
				<div class="col-md-6"><label class="form-label" for="trek-location">Location</label><input id="trek-location" v-model.trim="form.location" class="form-control" required></div>
				<div class="col-md-3"><label class="form-label" for="trek-difficulty">Difficulty</label><select id="trek-difficulty" v-model="form.difficulty" class="form-select"><option>Easy</option><option>Medium</option><option>Hard</option></select></div>
				<div class="col-md-3"><label class="form-label" for="trek-duration">Duration (days)</label><input id="trek-duration" v-model.number="form.duration_days" type="number" min="1" max="365" class="form-control" required></div>
				<div class="col-md-3"><label class="form-label" for="trek-slots">Total slots</label><input id="trek-slots" v-model.number="form.total_slots" type="number" min="1" class="form-control" required></div>
				<div class="col-md-3"><label class="form-label" for="trek-start">Start date</label><input id="trek-start" v-model="form.start_date" type="date" class="form-control" required></div>
				<div class="col-md-3"><label class="form-label" for="trek-end">End date</label><input id="trek-end" v-model="form.end_date" type="date" class="form-control" required></div>
				<div class="col-md-9"><label class="form-label" for="trek-description">Description</label><input id="trek-description" v-model.trim="form.description" class="form-control" required maxlength="1000"></div>
				<div class="col-12 d-flex gap-2"><button class="btn btn-primary" type="submit" :disabled="loading">{{ editingTrekId ? 'Save changes' : 'Create trek' }}</button><button class="btn btn-outline-secondary" type="button" :disabled="loading" @click="closeForm">Cancel</button></div>
			</form>
			</div>
		</section>

		<div class="d-flex justify-content-between align-items-center mb-3">
			<h2 class="h4 mb-0">Treks</h2>
			<span class="text-secondary">{{ filteredTreks.length }} treks</span>
		</div>
		<div v-if="loading && !treks.length" class="text-secondary py-3" role="status">Loading treks…</div>
		<div v-else-if="!filteredTreks.length" class="alert alert-light border">No treks found.</div>
		<div v-else class="table-responsive">
			<table class="table table-hover align-middle">
				<thead><tr><th>Trek</th><th>Location</th><th>Difficulty</th><th>Dates</th><th>Slots</th><th>Status</th><th>Staff</th><th class="text-end">Actions</th></tr></thead>
				<tbody>
					<tr v-for="trek in filteredTreks" :key="trek.id">
						<td><span class="fw-semibold">{{ trek.name }}</span><div class="small text-secondary">{{ trek.duration_days }} days</div></td>
						<td>{{ trek.location }}</td>
						<td>{{ trek.difficulty }}</td>
						<td>{{ trek.start_date }}</td>
						<td>{{ trek.available_slots }} / {{ trek.total_slots }}</td>
						<td><span class="badge" :class="trek.activity_status === 'open' ? 'text-bg-success' : trek.activity_status === 'completed' ? 'text-bg-secondary' : 'text-bg-warning'">{{ trek.activity_status }}</span><div class="small text-secondary">{{ trek.status }}</div></td>
						<td>
							<div v-if="trek.staff_id" class="d-flex flex-wrap align-items-center gap-2">
								<span>{{ trek.staff_name || 'Assigned' }}</span>
								<button class="btn btn-sm btn-outline-danger" type="button" :disabled="loading" @click="unassignStaff(trek)">Remove</button>
							</div>
							<div v-else class="d-flex gap-2">
								<select v-model="selectedStaff[trek.id]" class="form-select form-select-sm" :aria-label="`Staff for ${trek.name}`">
									<option value="">Assign staff</option>
									<option v-for="person in staff" :key="person.id" :value="person.id">{{ person.fullname }}</option>
								</select>
								<button class="btn btn-sm btn-outline-primary" type="button" :disabled="loading || !selectedStaff[trek.id]" @click="assignStaff(trek)">Assign</button>
							</div>
						</td>
						<td class="text-end text-nowrap">
							<button v-if="trek.status === 'pending'" class="btn btn-sm btn-outline-success me-2" type="button" :disabled="loading" @click="approve(trek)">Approve</button>
							<button class="btn btn-sm btn-outline-primary me-2" type="button" :disabled="loading" @click="beginEdit(trek)">Edit</button>
							<button class="btn btn-sm btn-outline-danger" type="button" :disabled="loading" @click="remove(trek)">Delete</button>
						</td>
					</tr>
				</tbody>
			</table>
		</div>
	</section>
</template>
