import API_Client from './axios_api'

export const registerUser = async(formData)=>{
    return await API_Client.post('/register', formData)
}
export const LoginUser = async(formData)=>{
    return await API_Client.post('/login', formData)
}

export const forget_password = async(formData)=>{
    return await API_Client.post('/forget-password', formData)
}

export const reset_password = async(formData)=>{
    return await API_Client.post('/reset-password', formData)
}

export const refreshAccessToken = async(_refreshToken)=>{
    return await API_Client.post('/refresh')
}
export const getCurrentUser = async()=>{
    return await API_Client.get('/me')
}
export const logoutUser = async()=>{
    return await API_Client.post('/logout')
}
