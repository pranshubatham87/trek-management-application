import axios from 'axios'

const API_HOST = window.location.hostname === '127.0.0.1' ? '127.0.0.1' : 'localhost'

// Aim of this is to create a reusable axios instance that can be used throughout the application for making API requests. This instance is configured with a base URL and default headers, which helps to avoid repeating these configurations in every request. It also allows us to set up interceptors for handling authentication and token refresh logic in one place, making the code cleaner and easier to maintain.
const API_Client = axios.create({
    baseURL: `http://${API_HOST}:8000/api`,
    withCredentials: true,
    headers: {
        'Content-Type': 'application/json',
        'Accept': 'application/json'
    }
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

