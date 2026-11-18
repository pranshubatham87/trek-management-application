<script setup>
import { reactive } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const authStore = useAuthStore()

const form = reactive({
  otp: '',
  password: '',
  confirmPassword: '',
})

async function handleResetPassword() {
  if (!form.password || !form.confirmPassword) {
    authStore.error = 'Please fill in both password fields.'
    return
  }

  if (!form.otp) {
    authStore.error = 'Enter the OTP from the email.'
    return
  }

  if (form.password.length < 8) {
    authStore.error = 'Password must contain at least 8 characters.'
    return
  }

  if (form.password !== form.confirmPassword) {
    authStore.error = 'Passwords do not match.'
    return
  }

  try {
    await authStore.Reset_password({
      otp: form.otp,
      new_password: form.password,
      confirm_password: form.confirmPassword,
    })
    await router.push('/login')
  } catch {
    // The store exposes the server error through authStore.error.
  }
}
</script>

<template>
  <main class="container min-vh-100 d-flex align-items-center justify-content-center py-5">
    <section class="col-12 col-md-8 col-lg-5">
      <RouterLink class="link-secondary" to="/login">Back to login</RouterLink>
      <h1 class="h2 mt-4">Reset password</h1>
      <p class="text-secondary">Enter the six-digit code and choose a new password.</p>
      <p v-if="authStore.error" class="alert alert-danger" role="alert">{{ authStore.error }}</p>
      <form class="vstack gap-3" @submit.prevent="handleResetPassword">
        <div><label for="otp" class="form-label">Reset code</label><input id="otp" v-model="form.otp" class="form-control" inputmode="numeric" maxlength="6" required></div>
        <div><label for="password" class="form-label">New password</label><input id="password" v-model="form.password" type="password" class="form-control" autocomplete="new-password" required></div>
        <div><label for="confirmPassword" class="form-label">Confirm password</label><input id="confirmPassword" v-model="form.confirmPassword" type="password" class="form-control" autocomplete="new-password" required></div>
        <button type="submit" class="btn btn-primary" :disabled="authStore.loading">{{ authStore.loading ? 'Resetting...' : 'Reset password' }}</button>
      </form>
    </section>
  </main>
</template>
