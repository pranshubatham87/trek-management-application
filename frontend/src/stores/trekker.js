import { defineStore } from 'pinia'
import {
	bookTrek as bookTrekRequest,
	cancelTrekkerBooking,
	downloadTrekkerBookingsExport,
	getTrekkerExportStatus,
	getAvailableTreks,
	getTrekkerBookings,
	getTrekkerDashboard,
	getTrekkerProfile,
	requestTrekkerBookingsExport,
	simulateBookingPayment,
	updateTrekkerProfile,
} from '@/services/trekker_service'

export const useTrekkerStore = defineStore('trekker', {
	state: () => ({
		dashboard: null,
		availableTreks: [],
		bookedTreks: [],
		bookings: [],
		profile: null,
		loading: false,
		error: null,
	}),

	actions: {
		async loadDashboard() {
			return this.run(async () => {
				const response = await getTrekkerDashboard()
				this.dashboard = response.data
				this.availableTreks = response.data.available_treks
				this.bookedTreks = response.data.booked_treks
				return this.dashboard
			})
		},

		async loadTreks(filters = {}) {
			return this.run(async () => {
				const response = await getAvailableTreks(filters)
				this.availableTreks = response.data.treks
				return this.availableTreks
			})
		},

		async loadBookings() {
			return this.run(async () => {
				const response = await getTrekkerBookings()
				this.bookings = response.data.bookings
				this.bookedTreks = response.data.bookings
				return this.bookings
			})
		},

		async bookTrek(trekId) {
			const response = await this.run(() => bookTrekRequest(trekId))
			await Promise.allSettled([this.loadDashboard(), this.loadBookings()])
			return response.data
		},

		async cancelBooking(bookingId) {
			const response = await this.run(() => cancelTrekkerBooking(bookingId))
			await this.loadDashboard()
			await this.loadBookings()
			return response.data
		},

		async simulatePayment(bookingId) {
			const response = await this.run(() => simulateBookingPayment(bookingId))
			await this.loadBookings()
			return response.data
		},

		async exportBookings() {
			return this.run(async () => {
				const queued = await requestTrekkerBookingsExport()
				const jobId = queued.data.job_id
				let status
				for (let attempt = 0; attempt < 120; attempt += 1) {
					await new Promise((resolve) => window.setTimeout(resolve, 1000))
					status = (await getTrekkerExportStatus(jobId)).data
					if (status.status === 'completed') break
					if (status.status === 'failed') throw new Error(status.error || 'Booking history export failed')
				}
				if (status?.status !== 'completed') {
					throw new Error('Booking history export timed out. Refresh the page to check again.')
				}
				const response = await downloadTrekkerBookingsExport(jobId)
				const blob = new Blob([response.data], {
					type: response.headers['content-type'] || 'text/csv',
				})
				const url = window.URL.createObjectURL(blob)
				const link = document.createElement('a')
				link.href = url
				link.download = `booking_history_${jobId}.csv`
				document.body.appendChild(link)
				link.click()
				link.remove()
				window.URL.revokeObjectURL(url)
				return response
			})
		},

		async loadProfile() {
			return this.run(async () => {
				const response = await getTrekkerProfile()
				this.profile = response.data.user
				return this.profile
			})
		},

		async updateProfile(profileData) {
			const response = await this.run(() => updateTrekkerProfile(profileData))
			await this.loadProfile()
			return response.data
		},

		async run(operation) {
			this.loading = true
			this.error = null
			try {
				return await operation()
			} catch (error) {
				this.error = error.response?.data?.error || error.response?.data?.message || 'Trekker request failed'
				throw error
			} finally {
				this.loading = false
			}
		},
	},
})