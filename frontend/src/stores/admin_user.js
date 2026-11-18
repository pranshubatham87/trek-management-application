import { defineStore } from 'pinia'
import {
	add_user,
	delete_user,
	export_monthly_report,
	get_Admin_dashboard_Data,
	get_specific_user,
	get_user,
	refresh_dashboard,
	update_user,
} from '@/services/admin_service'

export const useAdminUserStore = defineStore('adminUser', {
	state: () => ({
		users: [],
		selectedUser: null,
		dashboard: null,
		loading: false,
		error: null,
	}),

	actions: {
		async loadDashboard() {
			return this.run(async () => {
				const response = await get_Admin_dashboard_Data()
				this.dashboard = response.data
				return this.dashboard
			})
		},

		async refreshDashboard() {
			return this.run(async () => {
				await refresh_dashboard()
				return this.loadDashboard()
			})
		},

		async exportMonthlyReport() {
			return this.run(async () => {
				const response = await export_monthly_report()
				const blob = new Blob([response.data], {
					type: response.headers['content-type'] || 'text/html',
				})
				const url = window.URL.createObjectURL(blob)
				const link = document.createElement('a')
				link.href = url
				link.download = 'monthly_report.html'
				document.body.appendChild(link)
				link.click()
				link.remove()
				window.URL.revokeObjectURL(url)
				return response
			})
		},

		async loadUsers() {
			return this.run(async () => {
				const response = await get_user()
				this.users = response.data.all_users
				return this.users
			})
		},

		async loadUser(userId) {
			return this.run(async () => {
				const response = await get_specific_user(userId)
				this.selectedUser = response.data.user
				return this.selectedUser
			})
		},

		async addUser(formData) {
			return this.run(async () => {
				const response = await add_user(formData)
				await this.loadUsers()
				return response.data
			})
		},

		async updateUser(userId, formData) {
			return this.run(async () => {
				const response = await update_user(userId, formData)
				await this.loadUsers()
				return response.data
			})
		},

		async deleteUser(userId) {
			return this.run(async () => {
				const response = await delete_user(userId)
				this.users = this.users.filter((user) => user.id !== userId)
				return response.data
			})
		},

		async run(operation) {
			this.loading = true
			this.error = null
			try {
				return await operation()
			} catch (error) {
				this.error = error.response?.data?.error || error.response?.data?.message || 'Admin request failed'
				throw error
			} finally {
				this.loading = false
			}
		},
	},
})
