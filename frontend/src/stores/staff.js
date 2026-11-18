import { defineStore } from 'pinia'
import {
	addTrekSlots,
	getAssignedTrekDetails,
	getAssignedTreks,
	getStaffDashboard,
	getTrekParticipants,
	removeTrekSlots,
	updateAssignedTrekStatus,
	updateTrekParticipantStatus,
} from '@/services/staffService'

export const useStaffStore = defineStore('staff', {
	state: () => ({
		dashboard: null,
		treks: [],
		selectedTrek: null,
		participants: [],
		loading: false,
		error: null,
	}),

	actions: {
		async loadDashboard() {
			return this.run(async () => {
				const response = await getStaffDashboard()
				this.dashboard = response.data
				this.treks = response.data.treks
				return this.dashboard
			})
		},

		async loadTreks() {
			return this.run(async () => {
				const response = await getAssignedTreks()
				this.dashboard = response.data
				this.treks = response.data.treks
				return this.treks
			})
		},

		async loadTrek(trekId) {
			return this.run(async () => {
				const response = await getAssignedTrekDetails(trekId)
				this.selectedTrek = response.data.trek
				this.participants = response.data.bookings
				return this.selectedTrek
			})
		},

		async loadParticipants(trekId) {
			return this.run(async () => {
				const response = await getTrekParticipants(trekId)
				this.participants = response.data.participants
				return this.participants
			})
		},

		async addSlots(trekId, additionalSlots) {
			const response = await this.run(() => addTrekSlots(trekId, additionalSlots))
			await this.loadDashboard()
			if (this.selectedTrek?.id === trekId) await this.loadTrek(trekId)
			return response.data
		},

		async removeSlots(trekId, slotsToRemove) {
			const response = await this.run(() => removeTrekSlots(trekId, slotsToRemove))
			await this.loadDashboard()
			if (this.selectedTrek?.id === trekId) await this.loadTrek(trekId)
			return response.data
		},

		async updateTrekStatus(trekId, status) {
			const response = await this.run(() => updateAssignedTrekStatus(trekId, status))
			await this.loadDashboard()
			if (this.selectedTrek?.id === trekId) await this.loadTrek(trekId)
			return response.data
		},

		async updateParticipantStatus(trekId, bookingId, status) {
			const response = await this.run(() => updateTrekParticipantStatus(trekId, bookingId, status))
			await this.loadParticipants(trekId)
			return response.data
		},

		async run(operation) {
			this.loading = true
			this.error = null
			try {
				return await operation()
			} catch (error) {
				this.error = error.response?.data?.error || error.response?.data?.message || 'Staff request failed'
				throw error
			} finally {
				this.loading = false
			}
		},
	},
})