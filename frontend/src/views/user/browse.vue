<script setup>
import { onMounted, reactive, computed } from 'vue'
import { useRouter } from 'vue-router'
import { useTrekkerStore } from '@/stores/trekker'

defineOptions({ name: 'TrekBrowse' })

const trekkerStore = useTrekkerStore()
const router = useRouter()
const filters = reactive({ search: '', difficulty: '', location: '', min_duration: '', max_duration: '' })
const images = [
  'https://images.unsplash.com/photo-1464822759023-fed622ff2c3b?auto=format&fit=crop&w=1000&q=80',
  'https://images.unsplash.com/photo-1472396961693-142e6e269027?auto=format&fit=crop&w=1000&q=80',
  'https://images.unsplash.com/photo-1500530855697-b586d89ba3ee?auto=format&fit=crop&w=1000&q=80',
]
const visibleTreks = computed(() => trekkerStore.availableTreks)

onMounted(() => trekkerStore.loadTreks())

async function searchTreks() {
  try {
    await trekkerStore.loadTreks(filters)
  } catch {
    // The store exposes request errors.
  }
}

function trekImage(trekId) {
  return images[(trekId - 1) % images.length]
}

async function book(trekId) {
	const trek = visibleTreks.value.find((item) => item.id === trekId)
  try {
	  const result = await trekkerStore.bookTrek(trekId)
    await router.push({
      name: 'trekker-dashboard',
	    query: {
	      booking: 'success',
	      trek: trek?.name || 'your trek',
	      email: result.email_notification?.status,
	    },
    })
  } catch {
    // The store exposes request errors.
  }
}

function dateLabel(value) {
  return new Date(`${value}T00:00:00`).toLocaleDateString()
}
</script>

<template>
  <section>
    <div class="d-flex flex-wrap justify-content-between align-items-end gap-3 mb-4">
      <div><p class="text-secondary mb-1">Discover the outdoors</p><h1 class="h2 mb-0">Browse Treks</h1></div>
      <span class="text-secondary">{{ visibleTreks.length }} treks available</span>
    </div>
    <div v-if="trekkerStore.error" class="alert alert-danger" role="alert">{{ trekkerStore.error }}</div>
    <form class="row g-2 align-items-center mb-4" @submit.prevent="searchTreks">
      <div class="col-sm-6 col-lg-4"><label class="visually-hidden" for="browse-search">Search treks</label><input id="browse-search" v-model.trim="filters.search" class="form-control" type="search" placeholder="Search treks..."></div>
      <div class="col-sm-6 col-lg-2"><label class="visually-hidden" for="browse-difficulty">Difficulty</label><select id="browse-difficulty" v-model="filters.difficulty" class="form-select"><option value="">Difficulty: All</option><option>Easy</option><option>Medium</option><option>Hard</option></select></div>
      <div class="col-sm-6 col-lg-2"><label class="visually-hidden" for="browse-location">Location</label><input id="browse-location" v-model.trim="filters.location" class="form-control" placeholder="Location"></div>
      <div class="col-6 col-lg-1"><label class="visually-hidden" for="browse-min-duration">Minimum days</label><input id="browse-min-duration" v-model="filters.min_duration" class="form-control" type="number" min="1" placeholder="Min days"></div>
      <div class="col-6 col-lg-1"><label class="visually-hidden" for="browse-max-duration">Maximum days</label><input id="browse-max-duration" v-model="filters.max_duration" class="form-control" type="number" min="1" placeholder="Max days"></div>
      <div class="col-lg-2 d-grid"><button class="btn btn-primary" type="submit" :disabled="trekkerStore.loading">Search</button></div>
    </form>
    <div v-if="trekkerStore.loading && !visibleTreks.length" class="text-secondary py-4" role="status">Loading treks...</div>
    <div v-else-if="!visibleTreks.length" class="alert alert-light border">No treks match these filters.</div>
    <div v-else class="row g-4">
      <div v-for="trek in visibleTreks" :key="trek.id" class="col-md-6 col-xl-4">
        <article class="card h-100 border-0 shadow-sm">
          <div class="ratio ratio-4x3"><img class="card-img-top object-fit-cover" :src="trekImage(trek.id)" :alt="`Mountain landscape near ${trek.location}`"></div>
          <div class="card-body d-flex flex-column">
            <div class="d-flex justify-content-between align-items-start gap-2"><h2 class="h5 mb-1">{{ trek.name }}</h2><span class="badge text-bg-light border">{{ trek.difficulty }}</span></div>
            <p class="text-secondary mb-2">{{ trek.location }}</p>
            <p class="mb-1">{{ trek.duration_days }} days · {{ dateLabel(trek.start_date) }}</p>
            <p class="text-secondary">{{ trek.available_slots }} slots left</p>
            <button class="btn btn-outline-primary mt-auto" type="button" :disabled="trekkerStore.loading || trek.available_slots < 1" @click="book(trek.id)">{{ trek.available_slots > 0 ? 'Book Now' : 'Not Available' }}</button>
          </div>
        </article>
      </div>
    </div>
  </section>
</template>
