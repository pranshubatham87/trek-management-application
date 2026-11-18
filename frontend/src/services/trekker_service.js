import API_Client from './axios_api'

const USER_API_BASE = `${new URL(API_Client.defaults.baseURL).origin}/user`

export const getTrekkerDashboard = () => {
	return API_Client.get(`${USER_API_BASE}/dashboard`)
}

export const getAvailableTreks = (filters = {}) => {
	const params = {
		location: filters.location,
		difficulty: filters.difficulty,
		q: filters.search,
		min_duration: filters.min_duration,
		max_duration: filters.max_duration,
	}
	return API_Client.get(`${USER_API_BASE}/treks`, { params })
}

export const bookTrek = (trekId) => {
	return API_Client.post(`${USER_API_BASE}/treks/${trekId}/book`)
}

export const getTrekkerBookings = () => {
	return API_Client.get(`${USER_API_BASE}/bookings`)
}

export const requestTrekkerBookingsExport = () => {
	return API_Client.get(`${USER_API_BASE}/bookings/export`)
}

export const getTrekkerExportStatus = (jobId) => {
	return API_Client.get(`${USER_API_BASE}/bookings/export/${encodeURIComponent(jobId)}`)
}

export const downloadTrekkerBookingsExport = (jobId) => {
	return API_Client.get(`${USER_API_BASE}/bookings/export/${encodeURIComponent(jobId)}/download`, {
		responseType: 'blob',
	})
}

export const cancelTrekkerBooking = (bookingId) => {
	return API_Client.post(`${USER_API_BASE}/bookings/${bookingId}/cancel`)
}

export const simulateBookingPayment = (bookingId) => {
	return API_Client.post(`${USER_API_BASE}/bookings/${bookingId}/simulate-payment`)
}

export const getTrekkerProfile = () => {
	return API_Client.get(`${USER_API_BASE}/profile`)
}

export const updateTrekkerProfile = (profileData) => {
	return API_Client.patch(`${USER_API_BASE}/profile`, profileData)
}
