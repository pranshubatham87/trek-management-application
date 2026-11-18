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
	<div class="min-vh-100">
		<nav class="navbar navbar-expand-lg navbar-light bg-white border-bottom">
			<div class="container">
				<RouterLink class="navbar-brand" :to="{ name: 'trekker-dashboard' }">Trekking Management Application</RouterLink>
				<button class="navbar-toggler" type="button" data-bs-toggle="collapse" data-bs-target="#trekkerNavbar" aria-controls="trekkerNavbar" aria-expanded="false" aria-label="Toggle navigation">
					<span class="navbar-toggler-icon"></span>
				</button>
				<div id="trekkerNavbar" class="collapse navbar-collapse">
					<div class="navbar-nav me-auto d-lg-none">
						<RouterLink class="nav-link" active-class="active" :to="{ name: 'trekker-dashboard' }">Dashboard</RouterLink>
						<RouterLink class="nav-link" active-class="active" :to="{ name: 'trekker-browse' }">Browse treks</RouterLink>
						<RouterLink class="nav-link" active-class="active" :to="{ name: 'trekker-bookings' }">My bookings</RouterLink>
						<RouterLink class="nav-link" active-class="active" :to="{ name: 'trekker-history' }">History</RouterLink>
						<RouterLink class="nav-link" active-class="active" :to="{ name: 'trekker-profile' }">Profile</RouterLink>
					</div>
					<div class="d-flex align-items-center gap-3 text-dark">
						<span class="small">{{ authStore.user?.fullname }}</span>
						<button class="btn btn-sm btn-outline-light" type="button" @click="logout">Log out</button>
					</div>
				</div>
			</div>
		</nav>
		<div class="container-fluid">
			<div class="row">
				<aside class="col-md-3 col-lg-2 d-none d-md-block bg-light border-end min-vh-100 py-4">
					<p class="small text-uppercase text-secondary fw-semibold px-3 mb-2">Trekker</p>
					<nav class="nav nav-pills flex-column gap-1">
						<RouterLink class="nav-link" active-class="active" :to="{ name: 'trekker-dashboard' }">Dashboard</RouterLink>
						<RouterLink class="nav-link" active-class="active" :to="{ name: 'trekker-browse' }">Browse Treks</RouterLink>
						<RouterLink class="nav-link" active-class="active" :to="{ name: 'trekker-bookings' }">My Bookings</RouterLink>
						<RouterLink class="nav-link" active-class="active" :to="{ name: 'trekker-history' }">History</RouterLink>
						<RouterLink class="nav-link" active-class="active" :to="{ name: 'trekker-profile' }">Profile</RouterLink>
					</nav>
				</aside>
				<main class="col-12 col-md-9 col-lg-10 px-3 px-lg-4 py-4"><RouterView /></main>
			</div>
		</div>
	</div>
</template>