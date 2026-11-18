<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import Footer from './components/Footer.vue'
import Navbar from './components/Navbar.vue'

const route = useRoute()
const hideGlobalLayout = computed(() => route.meta.hideGlobalLayout === true)
</script>

<template>
  <Navbar v-if="!hideGlobalLayout" />
  <main>
    <RouterView />
  </main>
  <Footer v-if="!hideGlobalLayout" />
</template>

