import { createApp } from 'vue'
import { createPinia } from 'pinia'
import 'bootstrap/dist/css/bootstrap.min.css'
import 'bootstrap/dist/js/bootstrap.bundle.min.js'

import App from './App.vue'
import router from './router'
import { useAuthStore } from './stores/auth'

const app = createApp(App)

if (import.meta.env.PROD && 'serviceWorker' in navigator) {
	window.addEventListener('load', () => {
		navigator.serviceWorker.register('/sw.js').catch((error) => {
			console.error('Service worker registration failed:', error)
		})
	})
}

const pinia = createPinia()
const authStore = useAuthStore(pinia)
window.addEventListener('auth:session-expired', () => authStore.clearSession())

async function startup() {
	await authStore.restoreSession()
	app.use(pinia)
	app.use(router)
	app.mount('#app')
}

startup()
