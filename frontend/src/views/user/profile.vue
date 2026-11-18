<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useTrekkerStore } from '@/stores/trekker'

const trekkerStore = useTrekkerStore()
const notice = ref('')
const form = reactive({ username: '', fullname: '', email: '', contact_no: '', password: '' })

onMounted(async () => {
	try {
		const profile = await trekkerStore.loadProfile()
		Object.assign(form, profile)
	} catch {
		// The store exposes the request error.
	}
})

async function saveProfile() {
	notice.value = ''
	const data = { ...form }
	if (!data.password) delete data.password
	try {
		const result = await trekkerStore.updateProfile(data)
		Object.assign(form, trekkerStore.profile, { password: '' })
		notice.value = result.message
	} catch {
		// The store exposes the request error.
	}
}
</script>

<template>
	<section class="col-lg-8 mx-auto">
		<div class="mb-4">
			<p class="text-secondary mb-1">Account</p>
			<h1 class="h2 mb-0">Profile</h1>
		</div>
		<div v-if="trekkerStore.error" class="alert alert-danger" role="alert">{{ trekkerStore.error }}</div>
		<div v-if="notice" class="alert alert-success" role="status">{{ notice }}</div>
		<form class="card" @submit.prevent="saveProfile">
			<div class="card-body">
				<div class="row g-3">
					<div class="col-md-6"><label for="profile-username" class="form-label">Username</label><input id="profile-username" v-model.trim="form.username" class="form-control" required></div>
					<div class="col-md-6"><label for="profile-fullname" class="form-label">Full name</label><input id="profile-fullname" v-model.trim="form.fullname" class="form-control" required></div>
					<div class="col-md-6"><label for="profile-email" class="form-label">Email</label><input id="profile-email" v-model.trim="form.email" type="email" class="form-control" required></div>
					<div class="col-md-6"><label for="profile-contact" class="form-label">Contact number</label><input id="profile-contact" v-model.trim="form.contact_no" type="tel" class="form-control" required></div>
					<div class="col-12"><label for="profile-password" class="form-label">New password</label><input id="profile-password" v-model="form.password" type="password" class="form-control" autocomplete="new-password" minlength="8" placeholder="Leave blank to keep current password"><div class="form-text">Leave blank to keep the current password.</div></div>
				</div>
			</div>
			<div class="card-footer d-flex justify-content-end"><button class="btn btn-primary" type="submit" :disabled="trekkerStore.loading">{{ trekkerStore.loading ? 'Saving…' : 'Save changes' }}</button></div>
		</form>
	</section>
</template>