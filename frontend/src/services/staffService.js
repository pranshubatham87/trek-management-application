import API_Client from './axios_api'

const STAFF_API_BASE = `${new URL(API_Client.defaults.baseURL).origin}/staff`

export const getStaffDashboard = () => {
	return API_Client.get(`${STAFF_API_BASE}/dashboard`)
}

export const getAssignedTreks = () => {
	return API_Client.get(`${STAFF_API_BASE}/treks`)
}

export const getAssignedTrekDetails = (trekId) => {
	return API_Client.get(`${STAFF_API_BASE}/treks/${trekId}`)
}

export const getTrekParticipants = (trekId) => {
	return API_Client.get(`${STAFF_API_BASE}/treks/${trekId}/participants`)
}

export const addTrekSlots = (trekId, additionalSlots) => {
	return API_Client.patch(`${STAFF_API_BASE}/treks/${trekId}/slots`, {
		additional_slots: additionalSlots,
	})
}

export const removeTrekSlots = (trekId, slotsToRemove) => {
	return API_Client.patch(`${STAFF_API_BASE}/treks/${trekId}/slots/remove`, {
		slots_to_remove: slotsToRemove,
	})
}

export const updateAssignedTrekStatus = (trekId, status) => {
	return API_Client.patch(`${STAFF_API_BASE}/treks/${trekId}/status`, { status })
}

export const updateTrekParticipantStatus = (trekId, bookingId, status) => {
	return API_Client.patch(
		`${STAFF_API_BASE}/treks/${trekId}/participants/${bookingId}`,
		{ status },
	)
}
