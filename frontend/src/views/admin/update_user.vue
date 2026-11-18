<script setup>
import { onMounted, reactive } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAdminUserStore } from '@/stores/admin_user'

const route = useRoute()
const router = useRouter()
const adminStore = useAdminUserStore()
const form = reactive({ username: '', fullname: '', email: '', contact_no: '', role: 'trekker', password: '' })

onMounted(async () => {
    try {
        const user = await adminStore.loadUser(route.params.id)
        Object.assign(form, { ...user, password: '' })
    } catch {
        // The store exposes the server error.
    }
})

async function submit() {
    const payload = { ...form }
    if (!payload.password) delete payload.password
    try {
        await adminStore.updateUser(route.params.id, payload)
        await router.push('/admin/manage_users')
    } catch {
        // The store exposes the server error.
    }
}
</script>

<template>
  <section>
    <h1>Update user</h1>
    <p v-if="adminStore.error" class="alert alert-danger">{{ adminStore.error }}</p>
    <form class="row g-3" @submit.prevent="submit">
      <div class="col-md-6"><label class="form-label" for="username">Username</label><input id="username" v-model="form.username" class="form-control" required></div>
      <div class="col-md-6"><label class="form-label" for="fullname">Full name</label><input id="fullname" v-model="form.fullname" class="form-control" required></div>
      <div class="col-md-6"><label class="form-label" for="email">Email</label><input id="email" v-model="form.email" type="email" class="form-control" required></div>
      <div class="col-md-6"><label class="form-label" for="contact_no">Contact number</label><input id="contact_no" v-model="form.contact_no" class="form-control" required></div>
      <div class="col-md-6"><label class="form-label" for="password">New password</label><input id="password" v-model="form.password" type="password" class="form-control"></div>
      <div class="col-md-6"><label class="form-label" for="role">Role</label><select id="role" v-model="form.role" class="form-select"><option value="trekker">Trekker</option><option value="staff">Staff</option></select></div>
      <div class="col-12"><button class="btn btn-primary" type="submit" :disabled="adminStore.loading">Save changes</button></div>
    </form>
  </section>
</template>