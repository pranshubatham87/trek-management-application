<script setup>
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { add_staff } from '@/services/admin_service'

const router = useRouter()
const loading = ref(false)
const error = ref('')
const form = reactive({ username: '', fullname: '', email: '', contact_no: '', password: '' })
const confirmPassword = ref('')

async function createStaff() {
  error.value = ''
  if (form.password !== confirmPassword.value) {
    error.value = 'Passwords do not match.'
    return
  }
  loading.value = true
  try {
    await add_staff({ ...form })
    await router.push({ name: 'manage_staff', query: { created: 'true' } })
  } catch (requestError) {
    error.value = requestError.response?.data?.message || requestError.response?.data?.error || 'Unable to create staff account.'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <section class="col-xl-9">
    <RouterLink class="link-secondary text-decoration-none" :to="{ name: 'manage_staff' }">← Back to staff list</RouterLink>
    <div class="my-4"><p class="text-secondary mb-1">Administration</p><h1 class="h2 mb-0">Create New Trekking Staff</h1></div>
    <p v-if="error" class="alert alert-danger" role="alert">{{ error }}</p>
    <form class="row g-3" @submit.prevent="createStaff">
      <div class="col-md-6"><label for="staff-fullname" class="form-label">Full name</label><input id="staff-fullname" v-model.trim="form.fullname" class="form-control" autocomplete="name" required></div>
      <div class="col-md-6"><label for="staff-username" class="form-label">Username</label><input id="staff-username" v-model.trim="form.username" class="form-control" autocomplete="username" required></div>
      <div class="col-md-6"><label for="staff-email" class="form-label">Email address</label><input id="staff-email" v-model.trim="form.email" type="email" class="form-control" autocomplete="email" required></div>
      <div class="col-md-6"><label for="staff-contact" class="form-label">Contact number</label><input id="staff-contact" v-model.trim="form.contact_no" type="tel" class="form-control" autocomplete="tel" required></div>
      <div class="col-md-6"><label for="staff-password" class="form-label">Password</label><input id="staff-password" v-model="form.password" type="password" class="form-control" autocomplete="new-password" minlength="8" required></div>
      <div class="col-md-6"><label for="staff-confirm-password" class="form-label">Confirm password</label><input id="staff-confirm-password" v-model="confirmPassword" type="password" class="form-control" autocomplete="new-password" minlength="8" required></div>
      <div class="col-12 d-flex gap-2"><button class="btn btn-primary" type="submit" :disabled="loading">{{ loading ? 'Creating staff...' : 'Create Staff' }}</button><RouterLink class="btn btn-outline-secondary" :to="{ name: 'manage_staff' }">Cancel</RouterLink></div>
    </form>
    <p class="alert alert-primary mt-4" role="note">New staff accounts are activated when created and can log in with these credentials.</p>
  </section>
</template>
