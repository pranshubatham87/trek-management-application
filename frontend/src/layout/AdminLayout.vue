<script setup>
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const router = useRouter()

async function logout() {
  await authStore.logout()
  await router.replace({ name: 'login' })
}
</script>

<template>
  <div class="min-vh-100 bg-light">
    <nav class="navbar navbar-expand-lg bg-white border-bottom">
      <div class="container-fluid px-3 px-lg-4">
        <RouterLink class="navbar-brand fw-semibold" :to="{ name: 'admin-dashboard' }">Trekking Management Application</RouterLink>
        <button class="navbar-toggler" type="button" data-bs-toggle="collapse" data-bs-target="#adminNavbar" aria-controls="adminNavbar" aria-expanded="false" aria-label="Toggle navigation">
          <span class="navbar-toggler-icon"></span>
        </button>
        <div id="adminNavbar" class="collapse navbar-collapse">
          <nav class="navbar-nav me-auto d-lg-none">
            <RouterLink class="nav-link" :to="{ name: 'admin-dashboard' }">Dashboard</RouterLink>
            <RouterLink class="nav-link" :to="{ name: 'manage_treks' }">Treks</RouterLink>
            <RouterLink class="nav-link" :to="{ name: 'manage_staff' }">Trekking Staff</RouterLink>
            <RouterLink class="nav-link" :to="{ name: 'manage_users' }">Users (Trekkers)</RouterLink>
            <RouterLink class="nav-link" :to="{ name: 'admin-bookings' }">Bookings</RouterLink>
          </nav>
          <div class="d-flex align-items-center gap-3 ms-auto">
            <span class="small text-secondary">{{ authStore.user?.fullname || 'Admin' }}</span>
            <button class="btn btn-sm btn-outline-primary" type="button" @click="logout">Log out</button>
          </div>
        </div>
      </div>
    </nav>
    <div class="container-fluid">
      <div class="row">
        <aside class="col-md-3 col-lg-2 d-none d-md-block bg-white border-end min-vh-100 py-4">
          <p class="small text-uppercase text-secondary fw-semibold px-3 mb-2">Administration</p>
          <nav class="nav nav-pills flex-column gap-1">
            <RouterLink class="nav-link" active-class="active" :to="{ name: 'admin-dashboard' }">Dashboard</RouterLink>
            <RouterLink class="nav-link" active-class="active" :to="{ name: 'manage_treks' }">Treks</RouterLink>
            <RouterLink class="nav-link" active-class="active" :to="{ name: 'manage_staff' }">Trekking Staff</RouterLink>
            <RouterLink class="nav-link" active-class="active" :to="{ name: 'manage_users' }">Users (Trekkers)</RouterLink>
            <RouterLink class="nav-link" active-class="active" :to="{ name: 'admin-bookings' }">Bookings</RouterLink>
          </nav>
        </aside>
        <main class="col-12 col-md-9 col-lg-10 px-3 px-lg-4 py-4">
          <RouterView />
        </main>
      </div>
    </div>
  </div>
</template>