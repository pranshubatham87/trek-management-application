<script setup>
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { useAdminUserStore } from '@/stores/admin_user'
import { activate_user, blacklist_user, deactivate_user, unblacklist_user } from '@/services/admin_service'

const adminStore = useAdminUserStore()
const query = ref('')
const notice = ref('')
const actionError = ref('')
const filteredUsers = computed(() => adminStore.users.filter((user) =>
    `${user.id} ${user.fullname} ${user.username} ${user.email}`.toLowerCase().includes(query.value.toLowerCase()),
))

onMounted(() => adminStore.loadUsers())

async function setAccountStatus(user, action) {
    notice.value = ''
    actionError.value = ''
    try {
        const request = action === 'blacklist'
            ? blacklist_user(user.id)
            : action === 'unblacklist'
                ? unblacklist_user(user.id)
                : user.is_active ? deactivate_user(user.id) : activate_user(user.id)
        const response = await request
        notice.value = response.data.message
        await adminStore.loadUsers()
    } catch (error) {
        actionError.value = error.response?.data?.message || error.response?.data?.error || 'Unable to update trekker status.'
    }
}

async function removeUser(user) {
    if (!window.confirm(`Delete trekker account for ${user.fullname}?`)) return
    notice.value = ''
    actionError.value = ''
    try {
        const response = await adminStore.deleteUser(user.id)
        notice.value = response.message
    } catch (error) {
        actionError.value = error.response?.data?.message || error.response?.data?.error || 'Unable to delete trekker account.'
    }
}
</script>

<template>
    <section>
        <div class="d-flex justify-content-between align-items-center mb-3">
            <div><p class="text-secondary mb-1">Administration</p><h1 class="h2 mb-0">Users (Trekkers)</h1></div>
            <RouterLink class="btn btn-primary" to="/admin/add_user">Add user</RouterLink>
        </div>
        <p v-if="adminStore.error || actionError" class="alert alert-danger" role="alert">{{ actionError || adminStore.error }}</p>
        <p v-if="notice" class="alert alert-success" role="status">{{ notice }}</p>
        <div class="input-group mb-3">
            <span class="input-group-text" aria-hidden="true">⌕</span>
            <input v-model.trim="query" class="form-control" type="search" placeholder="Search users..." aria-label="Search users">
        </div>
        <div class="table-responsive bg-white border rounded">
            <table class="table table-hover align-middle mb-0">
                <thead>
                    <tr><th>ID</th><th>Name</th><th>Email</th><th>Contact</th><th>Status</th><th class="text-end">Action</th></tr>
                </thead>
                <tbody>
                    <tr v-for="user in filteredUsers" :key="user.id">
                        <td>U{{ String(user.id).padStart(3, '0') }}</td>
                        <td><span class="fw-semibold">{{ user.fullname }}</span><div class="small text-secondary">{{ user.username }}</div></td>
                        <td>{{ user.email }}</td>
                        <td>{{ user.contact_no }}</td>
                        <td><span class="badge" :class="user.is_blacklist ? 'text-bg-danger' : user.is_active ? 'text-bg-success' : 'text-bg-secondary'">{{ user.is_blacklist ? 'Blacklisted' : user.is_active ? 'Active' : 'Inactive' }}</span></td>
                        <td class="text-end text-nowrap">
                            <RouterLink class="btn btn-sm btn-outline-primary me-2" :to="`/admin/update_user/${user.id}`">Edit</RouterLink>
                            <button v-if="user.is_blacklist" class="btn btn-sm btn-outline-success me-2" type="button" :disabled="adminStore.loading" @click="setAccountStatus(user, 'unblacklist')">Unblacklist</button>
                            <button v-else class="btn btn-sm me-2" :class="user.is_active ? 'btn-outline-secondary' : 'btn-outline-success'" type="button" :disabled="adminStore.loading" @click="setAccountStatus(user, 'toggle')">{{ user.is_active ? 'Deactivate' : 'Activate' }}</button>
                            <button v-if="!user.is_blacklist" class="btn btn-sm btn-outline-danger" type="button" :disabled="adminStore.loading" @click="setAccountStatus(user, 'blacklist')">Blacklist</button>
                            <button class="btn btn-sm btn-outline-danger" type="button" :disabled="adminStore.loading" @click="removeUser(user)">Delete</button>
                        </td>
                    </tr>
                    <tr v-if="!adminStore.loading && !filteredUsers.length"><td colspan="6" class="text-center text-secondary py-4">No users found.</td></tr>
                </tbody>
            </table>
        </div>
    </section>
</template>