<script setup>
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

defineOptions({ name: 'TrekkerRegistration' })

const router = useRouter()
const authStore = useAuthStore()
const error = ref('')
const form = reactive({
    username: '',
    fullname: '',
    email: '',
    contact_no: '',
    password: '',
})
const confirmPassword = ref('')

async function handleRegister() {
    error.value = ''
    if (form.password !== confirmPassword.value) {
        error.value = 'Passwords do not match.'
        return
    }
    try {
        await authStore.register({ ...form, role: 'trekker' })
        await router.push({ name: 'login', query: { registered: 'true', role: 'trekker' } })
    } catch {
        error.value = authStore.error
    }
}
</script>

<template>
    <main class="container-fluid min-vh-100 p-0">
        <div class="row g-0 min-vh-100">
            <section class="col-lg-6 d-none d-lg-flex flex-column justify-content-between bg-light p-4 p-xl-5">
                <RouterLink class="text-decoration-none text-dark h3" to="/">Trekking Management Application</RouterLink>
                <div class="ratio ratio-4x3 overflow-hidden rounded-3">
                    <img class="object-fit-cover" src="https://images.unsplash.com/photo-1472396961693-142e6e269027?auto=format&fit=crop&w=1400&q=85" alt="A hiker looking toward a mountain valley">
                </div>
                <div class="alert alert-primary mb-0" role="note"><strong>Note:</strong> Only trekkers can register themselves. Trekking staff are created by an administrator.</div>
            </section>
            <section class="col-12 col-lg-6 d-flex align-items-center justify-content-center p-4 p-xl-5">
                <div class="w-100">
                    <RouterLink class="navbar-brand fw-semibold d-lg-none" to="/">Trekking Management Application</RouterLink>
                    <div class="text-center my-4">
                        <h1 class="h2 fw-bold mb-1">Create User Account</h1>
                        <p class="text-secondary mb-0">Register as a Trekker</p>
                    </div>
                    <p v-if="error" class="alert alert-danger" role="alert">{{ error }}</p>
                    <form class="row g-3" @submit.prevent="handleRegister">
                        <div class="col-md-6"><label for="fullname" class="form-label">Full name</label><input id="fullname" v-model.trim="form.fullname" class="form-control" autocomplete="name" required></div>
                        <div class="col-md-6"><label for="username" class="form-label">Username</label><input id="username" v-model.trim="form.username" class="form-control" autocomplete="username" required></div>
                        <div class="col-12"><label for="email" class="form-label">Email address</label><input id="email" v-model.trim="form.email" type="email" class="form-control" autocomplete="email" required></div>
                        <div class="col-12"><label for="contact_no" class="form-label">Contact number</label><input id="contact_no" v-model.trim="form.contact_no" type="tel" class="form-control" autocomplete="tel" required></div>
                        <div class="col-md-6"><label for="password" class="form-label">Password</label><input id="password" v-model="form.password" type="password" class="form-control" autocomplete="new-password" minlength="8" required></div>
                        <div class="col-md-6"><label for="confirm-password" class="form-label">Confirm password</label><input id="confirm-password" v-model="confirmPassword" type="password" class="form-control" autocomplete="new-password" minlength="8" required></div>
                        <div class="col-12"><button type="submit" class="btn btn-primary w-100" :disabled="authStore.loading">{{ authStore.loading ? 'Creating account...' : 'Register' }}</button></div>
                    </form>
                    <p class="text-center mt-4 mb-0">Already have an account? <RouterLink to="/login" class="fw-semibold">Login here</RouterLink></p>
                </div>
            </section>
        </div>
    </main>
</template>
