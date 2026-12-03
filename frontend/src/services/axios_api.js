import axios from 'axios'

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL
    || `${window.location.protocol}//${window.location.hostname}:8000/api`

// Aim of this is to create a reusable axios instance that can be used throughout the application for making API requests. This instance is configured with a base URL and default headers, which helps to avoid repeating these configurations in every request. It also allows us to set up interceptors for handling authentication and token refresh logic in one place, making the code cleaner and easier to maintain.
const API_Client = axios.create({
    baseURL: API_BASE_URL,
    withCredentials: true,
    headers: {
        'Content-Type': 'application/json',
        'Accept': 'application/json'
    }
})

function readCookie(name) {
    const prefix = `${name}=`
    const cookie = document.cookie
        .split(';')
        .map((item) => item.trim())
        .find((item) => item.startsWith(prefix))
    return cookie ? decodeURIComponent(cookie.slice(prefix.length)) : null
}

API_Client.interceptors.request.use((config) => {
    if (['post', 'put', 'patch', 'delete'].includes((config.method || 'get').toLowerCase())) {
        const csrfToken = config.url === '/refresh'
            ? readCookie('csrf_refresh_token')
            : readCookie('csrf_access_token')
        if (csrfToken) {
            config.headers['X-CSRF-TOKEN'] = csrfToken
        }
    }
    return config
})

let refreshRequest = null

// Refresh the HttpOnly access cookie after it expires, then retry the request once.
API_Client.interceptors.response.use(
    (response) => response,
    async (error) => {
        const originalRequest = error.config
        if (error.response?.status !== 401 || originalRequest?._retry || originalRequest?.url === '/refresh') {
            return Promise.reject(error)
        }

        originalRequest._retry = true
        refreshRequest ||= API_Client.post('/refresh')

        try {
            await refreshRequest
            return API_Client(originalRequest)
        } catch (refreshError) {
            window.dispatchEvent(new Event('auth:session-expired'))
            return Promise.reject(refreshError)
        } finally {
            refreshRequest = null
        }
    }
)

export default API_Client

