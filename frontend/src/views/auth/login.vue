<script setup>
import { reactive } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

defineOptions({ name: 'TrekkingLogin' })

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()
const form = reactive({
    email: '',
    password: '',
})

async function handleLogin() {
    try {
        const user = await authStore.login(form)
        const destinations = {
            admin: '/admin',
            staff: '/staff',
            trekker: '/trekker',
        }
        await router.push(destinations[user.role] || '/login') // Aim of this is to redirect the user to the appropriate dashboard based on their role after successful login.
    } catch {
        // The store exposes the server error through authStore.error.
    }
}
</script>

<template>
    <main class="container-fluid min-vh-100 p-0">
        <div class="row g-0 min-vh-100">
            <section class="col-lg-7 d-none d-lg-flex flex-column justify-content-between bg-light p-4 p-xl-5">
                <div>
                    <RouterLink class="text-decoration-none text-dark d-inline-flex align-items-center gap-3" to="/">
                        <span class="fs-1" aria-hidden="true">▲</span>
                        <span class="h3 mb-0">Trekking Management<br>Application</span>
                    </RouterLink>
                </div>
                <div>
                    <p class="small fw-semibold text-secondary mb-2">ROLES</p>
                    <div class="list-group">
                        <div class="list-group-item d-flex align-items-center gap-3"><span class="fs-4" aria-hidden="true">♛</span><span class="fw-semibold">Admin</span></div>
                        <div class="list-group-item d-flex align-items-center gap-3"><span class="fs-4" aria-hidden="true">♙</span><span class="fw-semibold">Trekking Staff</span></div>
                        <div class="list-group-item d-flex align-items-center gap-3"><span class="fs-4" aria-hidden="true">↟</span><span class="fw-semibold">User (Trekker)</span></div>
                    </div>
                </div>
                <div class="ratio ratio-4x3 overflow-hidden rounded-3">
                    <img class="object-fit-cover" src="https://images.unsplash.com/photo-1464822759023-fed622ff2c3b?auto=format&fit=crop&w=1400&q=85" alt="Snow-covered mountain range">
                </div>
                <p class="text-secondary mb-0">Find your next trail. Make every journey count.</p>
            </section>
            <section class="col-12 col-lg-5 d-flex align-items-center justify-content-center p-4 p-xl-5">
                <div class="w-100">
                    <RouterLink class="navbar-brand fw-semibold d-lg-none" to="/">Trekking Management Application</RouterLink>
                    <p v-if="route.query.registered === 'true' && route.query.role === 'staff'" class="alert alert-info mt-3" role="status">
                        Registration submitted. An administrator must approve your staff account before you can sign in.
                    </p>
                    <p v-else-if="route.query.registered === 'true'" class="alert alert-success mt-3" role="status">
                        Registration successful. You can now sign in.
                    </p>
                    <p v-if="authStore.error" class="alert alert-danger mt-3" role="alert">{{ authStore.error }}</p>
                    <div class="mb-4 mt-4">
                        <h1 class="h2 fw-bold mb-2">Welcome Back!</h1>
                        <p class="text-secondary mb-0">Login to your account</p>
                    </div>
                    <form class="vstack gap-3" @submit.prevent="handleLogin">
                        <div>
                            <label for="email" class="form-label">Email address</label>
                            <input type="email" id="email" v-model.trim="form.email" class="form-control form-control-lg" autocomplete="username" required>
                        </div>
                        <div>
                            <label for="password" class="form-label">Password</label>
                            <input type="password" id="password" v-model="form.password" class="form-control form-control-lg" autocomplete="current-password" required>
                        </div>
                        <div class="d-flex justify-content-end">
                            <RouterLink to="/forget-password">Forgot password?</RouterLink>
                        </div>
                        <button type="submit" class="btn btn-primary btn-lg" :disabled="authStore.loading">
                            {{ authStore.loading ? 'Signing in...' : 'Login' }}
                        </button>
                    </form>
                    <p class="text-center mt-4 mb-0">Don't have an account? <RouterLink to="/register" class="fw-semibold">Register as User (Trekker)</RouterLink></p>
                    <p class="text-secondary small mt-4 mb-0">Staff accounts are created by an administrator.</p>
                </div>
            </section>
        </div>
    </main>
</template>