<script setup>
import { reactive } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const authStore = useAuthStore()

const form = reactive({
  email: '',
})

async function handleForgotPassword() {
  try {
    await authStore.Forget_password(form)
    await router.push('/request-reset-password')
  } catch {
    // The store exposes the server error through authStore.error.
  }
}
</script>

<template>
  <main class="container min-vh-100 d-flex align-items-center justify-content-center py-5">
    <section class="col-12 col-md-8 col-lg-5">
      <RouterLink class="link-secondary" to="/login">Back to login</RouterLink>
      <h1 class="h2 mt-4">Forgot password</h1>
      <p class="text-secondary">Enter your account email to receive a reset code.</p>
      <p v-if="authStore.error" class="alert alert-danger" role="alert">{{ authStore.error }}</p>
      <form class="vstack gap-3" @submit.prevent="handleForgotPassword">
        <div><label for="email" class="form-label">Email address</label><input id="email" v-model.trim="form.email" type="email" class="form-control" autocomplete="email" required></div>
        <button type="submit" class="btn btn-primary" :disabled="authStore.loading">{{ authStore.loading ? 'Sending...' : 'Send reset code' }}</button>
      </form>
    </section>
  </main>
</template>