import { defineStore } from 'pinia'
import { LoginUser, getCurrentUser, logoutUser, registerUser, forget_password, reset_password } from '@/services/authService'

function readUser() {
	return null
}

export const useAuthStore = defineStore('auth', {
	state: () => ({
		user: readUser(),
		loading: false,
		error: null,
	}),


	getters: {
		isLoggedIn: (state) => Boolean(state.user),
		role: (state) => state.user?.role || null,
	},

	actions: {
		async register(form) {
			this.loading = true
			this.error = null
			try {
				return await registerUser(form)
			} catch (error) {
				this.error = error.response?.data?.error || 'Registration failed'
				throw error
			} finally {
				this.loading = false
			}
		},

		async login(form) {
			this.loading = true
			this.error = null
			try {
				const response = await LoginUser(form)
				const { user } = response.data
				this.user = user
				return user
			} catch (error) {
				this.error = error.response?.data?.error || 'Login failed'
				throw error
			} finally {
				this.loading = false
			}
		},

		async restoreSession() {
			try {
				const response = await getCurrentUser()
				this.user = response.data.user
				return true
			} catch {
				this.clearSession()
				return false
			}
		},

		clearSession() {
			this.user = null
		},

		async logout() {
			try {
				await logoutUser()
			} finally {
				this.clearSession()
			}
		},

		async Forget_password(form) {
			this.loading = true
			this.error = null
			try {
				return await forget_password(form)
			} catch (error) {
				this.error = error.response?.data?.error || 'Failed to send password reset email'
				throw error
			} finally {
				this.loading = false
			}
		},

		async Reset_password(form) {
			this.loading = true
			this.error = null
			try {
				return await reset_password(form)
			} catch (error) {
				this.error = error.response?.data?.error || 'Failed to reset password'
				throw error
			} finally {
				this.loading = false
			}
		},
	
	}
})
