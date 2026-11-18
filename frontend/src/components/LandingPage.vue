<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { Chart, registerables } from 'chart.js'
import API_Client from '@/services/axios_api'

Chart.register(...registerables)

const statistics = ref(null)
const error = ref('')
const bookingsChart = ref(null)
const treksChart = ref(null)
let charts = []

onMounted(async () => {
  try {
    const response = await API_Client.get('/public/statistics')
    statistics.value = response.data
    charts = [
      new Chart(bookingsChart.value, {
        type: 'line',
        data: {
          labels: response.data.bookings_by_month.map((item) => item.month),
          datasets: [{
            label: 'Bookings',
            data: response.data.bookings_by_month.map((item) => item.bookings),
            borderColor: '#168b70',
            backgroundColor: 'rgba(22, 139, 112, .14)',
            fill: true,
            tension: 0.35,
          }],
        },
        options: { responsive: true, maintainAspectRatio: false },
      }),
      new Chart(treksChart.value, {
        type: 'bar',
        data: {
          labels: response.data.popular_treks.map((item) => item.name),
          datasets: [{
            label: 'Participants',
            data: response.data.popular_treks.map((item) => item.participants),
            backgroundColor: '#4475b9',
          }],
        },
        options: { responsive: true, maintainAspectRatio: false, indexAxis: 'y' },
      }),
    ]
  } catch {
    error.value = 'Trekking statistics are temporarily unavailable.'
  }
})

onBeforeUnmount(() => charts.forEach((chart) => chart.destroy()))
</script>

<template>
  <main class="min-vh-100 bg-light">
    <nav class="navbar navbar-expand bg-white border-bottom">
      <div class="container">
        <RouterLink class="navbar-brand fw-bold text-success" :to="{ name: 'home' }">Trek Together</RouterLink>
        <div class="d-flex gap-2 ms-auto">
          <RouterLink class="btn btn-outline-success" :to="{ name: 'login' }">Log in</RouterLink>
          <RouterLink class="btn btn-success" :to="{ name: 'register' }">Join a trek</RouterLink>
        </div>
      </div>
    </nav>

    <section class="container py-5">
      <div class="row align-items-center g-4 py-lg-4">
        <div class="col-lg-6">
          <p class="text-success text-uppercase fw-semibold">Find your next trail</p>
          <h1 class="display-4 fw-bold">Make the mountains part of your story.</h1>
          <p class="lead text-secondary">Explore upcoming treks, book your place, and keep every trip organized in one place.</p>
          <RouterLink class="btn btn-lg btn-success" :to="{ name: 'register' }">Explore with us</RouterLink>
        </div>
        <div class="col-lg-6">
          <img class="img-fluid rounded-4 shadow" src="https://images.unsplash.com/photo-1464822759023-fed622ff2c3b?auto=format&fit=crop&w=1400&q=85" alt="Snow-covered mountains beneath a clear sky">
        </div>
      </div>
    </section>

    <section class="container pb-5" aria-labelledby="public-statistics-heading">
      <div class="d-flex flex-wrap justify-content-between align-items-end mb-3">
        <div><p class="text-secondary mb-1">The community so far</p><h2 id="public-statistics-heading" class="h3 mb-0">Trekking statistics</h2></div>
        <span class="small text-secondary">Public aggregate data only</span>
      </div>
      <p v-if="error" class="alert alert-warning" role="status">{{ error }}</p>
      <template v-if="statistics">
        <div class="row g-3 mb-4">
          <div class="col-sm-4"><div class="card h-100"><div class="card-body"><p class="text-secondary mb-1">Routes listed</p><p class="display-6 mb-0">{{ statistics.total_treks }}</p></div></div></div>
          <div class="col-sm-4"><div class="card h-100"><div class="card-body"><p class="text-secondary mb-1">Treks completed</p><p class="display-6 mb-0">{{ statistics.completed_treks }}</p></div></div></div>
          <div class="col-sm-4"><div class="card h-100"><div class="card-body"><p class="text-secondary mb-1">Participants</p><p class="display-6 mb-0">{{ statistics.total_participants }}</p></div></div></div>
        </div>
        <div class="row g-4">
          <div class="col-lg-6"><section class="card h-100"><div class="card-body"><h3 class="h5">Monthly bookings</h3><div class="ratio ratio-16x9"><canvas ref="bookingsChart" aria-label="Monthly booking trend" role="img"></canvas></div></div></section></div>
          <div class="col-lg-6"><section class="card h-100"><div class="card-body"><h3 class="h5">Popular treks</h3><div class="ratio ratio-16x9"><canvas ref="treksChart" aria-label="Most popular treks by participants" role="img"></canvas></div></div></section></div>
        </div>
      </template>
    </section>
    <footer class="border-top bg-white py-3"><div class="container text-secondary small">Trek Together · Discover responsibly</div></footer>
  </main>
</template>
