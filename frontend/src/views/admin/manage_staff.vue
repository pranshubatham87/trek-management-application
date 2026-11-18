<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import {
	delete_staff,
	get_staff,
	update_staff,
	activate_user,
	blacklist_user,
	deactivate_user,
	unblacklist_user,
} from '@/services/admin_service'

const staff = ref([])
const loading = ref(false)
const error = ref('')
const notice = ref('')
const editingId = ref(null)
const editForm = reactive({ username: '', fullname: '', email: '', contact_no: '' })
const query = ref('')
const filteredStaff = computed(() => staff.value.filter((person) =>
	`${person.id} ${person.fullname} ${person.username} ${person.email}`.toLowerCase().includes(query.value.toLowerCase()),
))

onMounted(loadStaff)

async function loadStaff() {
	loading.value = true
	error.value = ''
	try {
		const response = await get_staff()
		staff.value = response.data.all_staff || []
	} catch (requestError) {
		if (requestError.response?.status === 404) {
			staff.value = []
		} else {
			error.value = requestError.response?.data?.message || 'Unable to load staff.'
		}
	} finally {
		loading.value = false
	}
}


function beginEdit(person) {
	editingId.value = person.id
	Object.assign(editForm, {
		username: person.username,
		fullname: person.fullname,
		email: person.email,
		contact_no: person.contact_no,
	})
}

async function saveEdit() {
	loading.value = true
	error.value = ''
	notice.value = ''
	try {
		const response = await update_staff(editingId.value, { ...editForm })
		notice.value = response.data.message
		editingId.value = null
		await loadStaff()
	} catch (requestError) {
		error.value = requestError.response?.data?.message || requestError.response?.data?.error || 'Unable to update staff account.'
	} finally {
		loading.value = false
	}
}

async function remove(person) {
	if (!window.confirm(`Delete staff account for ${person.fullname}?`)) return
	loading.value = true
	error.value = ''
	notice.value = ''
	try {
		const response = await delete_staff(person.id)
		notice.value = response.data.message
		await loadStaff()
	} catch (requestError) {
		error.value = requestError.response?.data?.message || 'Unable to delete staff account.'
	} finally {
		loading.value = false
	}
}

async function updateStatus(person, action) {
	loading.value = true
	error.value = ''
	notice.value = ''
	try {
		const response = action === 'blacklist'
			? await blacklist_user(person.id)
			: action === 'unblacklist'
				? await unblacklist_user(person.id)
				: person.is_active ? await deactivate_user(person.id) : await activate_user(person.id)
		notice.value = response.data.message
		await loadStaff()
	} catch (requestError) {
		error.value = requestError.response?.data?.message || 'Unable to update staff status.'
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
				<h1 class="h2 mb-0">Trekking Staff List</h1>
			</div>
			<div class="d-flex gap-2"><RouterLink class="btn btn-primary" :to="{ name: 'add-staff' }">Create new staff</RouterLink><button class="btn btn-outline-primary" type="button" :disabled="loading" @click="loadStaff">Refresh</button></div>
		</div>

		<p v-if="error" class="alert alert-danger" role="alert">{{ error }}</p>
		<p v-if="notice" class="alert alert-success" role="status">{{ notice }}</p>

		<div class="input-group mb-3"><span class="input-group-text" aria-hidden="true">⌕</span><input v-model.trim="query" class="form-control" type="search" placeholder="Search trekking staff..." aria-label="Search staff"></div>
		<div class="d-flex justify-content-between align-items-center mb-3">
			<h2 class="h4 mb-0">Staff accounts</h2>
			<span class="text-secondary">{{ filteredStaff.length }} staff</span>
		</div>
		<div v-if="loading && !staff.length" class="text-secondary py-3" role="status">Loading staff…</div>
		<div v-else-if="!filteredStaff.length" class="alert alert-light border">No staff accounts found.</div>
		<div v-else class="table-responsive">
			<table class="table table-hover align-middle">
				<thead class="table-light"><tr><th>ID</th><th>Staff member</th><th>Email</th><th>Contact</th><th>Status</th><th class="text-end">Actions</th></tr></thead>
				<tbody>
					<tr v-for="person in filteredStaff" :key="person.id">
						<template v-if="editingId === person.id">
							<td colspan="6">
								<form class="row g-2 align-items-end" @submit.prevent="saveEdit">
									<div class="col-md-3"><label class="form-label" :for="`edit-staff-username-${person.id}`">Username</label><input :id="`edit-staff-username-${person.id}`" v-model.trim="editForm.username" class="form-control" required></div>
									<div class="col-md-3"><label class="form-label" :for="`edit-staff-name-${person.id}`">Full name</label><input :id="`edit-staff-name-${person.id}`" v-model.trim="editForm.fullname" class="form-control" required></div>
									<div class="col-md-3"><label class="form-label" :for="`edit-staff-email-${person.id}`">Email</label><input :id="`edit-staff-email-${person.id}`" v-model.trim="editForm.email" type="email" class="form-control" required></div>
									<div class="col-md-3"><label class="form-label" :for="`edit-staff-contact-${person.id}`">Contact</label><input :id="`edit-staff-contact-${person.id}`" v-model.trim="editForm.contact_no" class="form-control" required></div>
									<div class="col-12 d-flex gap-2"><button class="btn btn-sm btn-primary" type="submit" :disabled="loading">Save</button><button class="btn btn-sm btn-outline-secondary" type="button" @click="editingId = null">Cancel</button></div>
								</form>
							</td>
						</template>
						<template v-else>
							<td>TS{{ String(person.id).padStart(3, '0') }}</td><td><span class="fw-semibold">{{ person.fullname }}</span><div class="small text-secondary">{{ person.username }}</div></td>
							<td>{{ person.email }}</td>
							<td>{{ person.contact_no }}</td>
							<td><span class="badge" :class="person.is_blacklist ? 'text-bg-danger' : person.is_active ? 'text-bg-success' : 'text-bg-warning'">{{ person.is_blacklist ? 'Blacklisted' : person.is_active ? 'Active' : 'Pending' }}</span></td>
							<td class="text-end text-nowrap">
								<button class="btn btn-sm btn-outline-primary me-2" type="button" :disabled="loading" @click="beginEdit(person)">Edit</button>
								<button v-if="person.is_blacklist" class="btn btn-sm btn-outline-success me-2" type="button" :disabled="loading" @click="updateStatus(person, 'unblacklist')">Unblacklist</button>
								<button v-else class="btn btn-sm btn-outline-secondary me-2" type="button" :disabled="loading" @click="updateStatus(person, 'toggle')">{{ person.is_active ? 'Deactivate' : 'Activate' }}</button>
								<button v-if="!person.is_blacklist" class="btn btn-sm btn-outline-danger me-2" type="button" :disabled="loading" @click="updateStatus(person, 'blacklist')">Blacklist</button>
								<button class="btn btn-sm btn-outline-danger" type="button" :disabled="loading" @click="remove(person)">Delete</button>
							</td>
						</template>
					</tr>
				</tbody>
			</table>
		</div>
	</section>
</template>
