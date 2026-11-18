import API_Client from './axios_api'

const ADMIN_API_BASE = `${new URL(API_Client.defaults.baseURL).origin}/admin`

export const get_Admin_dashboard_Data = async () => {
    return await API_Client.get(`${ADMIN_API_BASE}/get-admin-dash-data`)
}

export const refresh_dashboard = async () => {
    return await API_Client.post(`${ADMIN_API_BASE}/refresh-dashboard-cache`)
}

export const export_monthly_report = async () => {
    return await API_Client.get(`${ADMIN_API_BASE}/monthly-report/export`, {
        responseType: 'blob',
    })
}

export const add_user = async (formData) => {
    return await API_Client.post(`${ADMIN_API_BASE}/add-user`, formData)
}

export const delete_user = async (userId) => {
    return await API_Client.delete(`${ADMIN_API_BASE}/delete-user/${userId}`)
}

export const update_user = async (userId, formData) => {
    return await API_Client.patch(`${ADMIN_API_BASE}/update-user/${userId}`, formData)
}

export const get_specific_user = async (userId) => {
    return await API_Client.get(`${ADMIN_API_BASE}/single-user/${userId}`)
}

export const get_user = async () => {
    return await API_Client.get(`${ADMIN_API_BASE}/get-user`)
}

export const add_staff = async (formData) => {
    return await API_Client.post(`${ADMIN_API_BASE}/add-staff`, formData)
}

export const get_staff = async () => {
    return await API_Client.get(`${ADMIN_API_BASE}/get-all-staff`)
}

export const get_specific_staff = async (staffId) => {
    return await API_Client.get(`${ADMIN_API_BASE}/get-staff/${staffId}`)
}

export const update_staff = async (staffId, formData) => {
    return await API_Client.patch(`${ADMIN_API_BASE}/update-staff/${staffId}`, formData)
}

export const delete_staff = async (staffId) => {
    return await API_Client.delete(`${ADMIN_API_BASE}/delete-staff/${staffId}`)
}

export const approve_staff = async (staffId) => {
    return await API_Client.post(`${ADMIN_API_BASE}/approve-staff/${staffId}`)
}

export const search_admin = async (query, type) => {
    return await API_Client.get(`${ADMIN_API_BASE}/search`, {
        params: { q: query, type },
    })
}

export const get_treks = async () => {
    return await API_Client.get(`${ADMIN_API_BASE}/treks`)
}

export const add_trek = async (formData) => {
    return await API_Client.post(`${ADMIN_API_BASE}/treks`, formData)
}

export const update_trek = async (trekId, formData) => {
    return await API_Client.put(`${ADMIN_API_BASE}/treks/${trekId}`, formData)
}

export const delete_trek = async (trekId) => {
    return await API_Client.delete(`${ADMIN_API_BASE}/treks/${trekId}`)
}

export const approve_trek = async (trekId) => {
    return await API_Client.post(`${ADMIN_API_BASE}/treks/${trekId}/approve`)
}

export const assign_staff_to_trek = async (trekId, staffId) => {
    return await API_Client.put(`${ADMIN_API_BASE}/treks/${trekId}/staff/${staffId}`)
}

export const unassign_staff_from_trek = async (trekId) => {
    return await API_Client.delete(`${ADMIN_API_BASE}/treks/${trekId}/staff`)
}

export const get_bookings = async () => {
    return await API_Client.get(`${ADMIN_API_BASE}/bookings`)
}

export const cancel_booking = async (bookingId) => {
    return await API_Client.post(`${ADMIN_API_BASE}/bookings/${bookingId}/cancel`)
}

export const blacklist_user = async (userId) => {
    return await API_Client.post(`${ADMIN_API_BASE}/users/${userId}/blacklist`)
}

export const unblacklist_user = async (userId) => {
    return await API_Client.post(`${ADMIN_API_BASE}/users/${userId}/unblacklist`)
}

export const deactivate_user = async (userId) => {
    return await API_Client.post(`${ADMIN_API_BASE}/users/${userId}/deactivate`)
}

export const activate_user = async (userId) => {
    return await API_Client.post(`${ADMIN_API_BASE}/users/${userId}/activate`)
}