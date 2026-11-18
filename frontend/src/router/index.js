import { createRouter, createWebHistory } from 'vue-router'
import Login from '@/views/auth/login.vue'
import Register from '@/views/auth/register.vue'
import Forget_Password from '@/views/auth/forget_password.vue'
import AdminLayout from "@/layout/AdminLayout.vue"
import TrekkerLayout from "@/layout/TrekkerLayout.vue"
import StaffLayout from "@/layout/StaffLayout.vue"
import { useAuthStore } from '@/stores/auth'
import Reset_password from '@/views/auth/reset_password.vue'
import Manage_users from '@/views/admin/manage_user.vue'
import Add_user from '@/views/admin/add_user.vue'
import Update_user from '@/views/admin/update_user.vue'
import AdminDashboard from '@/views/admin/dashboard.vue'
import Manage_staff from '@/views/admin/manage_staff.vue'
import Manage_treks from '@/views/admin/manage_treks.vue'
import Add_staff from '@/views/admin/add_staff.vue'
import TrekkerDashboard from '@/views/user/dashboard.vue'
import TrekkerProfile from '@/views/user/profile.vue'
import StaffDashboard from '@/views/staff/dashboard.vue'
import StaffTrekDetail from '@/views/staff/trek_detail.vue'

const routes =[
    {
      path: '/',
      name: 'home',
      component: () => import('@/components/LandingPage.vue'),
      meta: { public: true, hideGlobalLayout: true } // This route is public, no authentication required
    },
    {
      path: '/login',
      name: 'login',
      component: Login,
      meta: { public: true, hideGlobalLayout: true } // This route is public, no authentication required
    },
    {
      path: '/register',
      name: 'register',
      component: Register,
      meta: { public: true, hideGlobalLayout: true } // This route is public, no authentication required
    },

    {
      path: '/forget-password',
      name: 'forget-password',
      component: Forget_Password,
      meta: { public: true, hideGlobalLayout: true } // This route is public, no authentication required
    },
    {
      path: '/request-reset-password',
      name: 'request-reset-password',
      component: Reset_password,
      meta: {public:true, hideGlobalLayout: true}
    },
    {
      path : '/admin',
      name : "admin",
      component : AdminLayout,
      meta: { requiresAuth: true, role: "admin", hideGlobalLayout: true },
      children : [
        {
          path: "",
          name: "admin-dashboard",
          component: AdminDashboard,
          meta: { requiresAuth: true, role: "admin", hideGlobalLayout: true }
        },
        {
          path: "manage_users",
          name: "manage_users",
          component: Manage_users,
          meta: { requiresAuth: true, role: "admin", hideGlobalLayout: true }
        },
        {
          path: "manage_staff",
          name: "manage_staff",
          component: Manage_staff,
          meta: { requiresAuth: true, role: "admin", hideGlobalLayout: true }
        },
        {
          path: "add_staff",
          name: "add-staff",
          component: Add_staff,
          meta: { requiresAuth: true, role: "admin", hideGlobalLayout: true }
        },
        {
          path: "manage_treks",
          name: "manage_treks",
          component: Manage_treks,
          meta: { requiresAuth: true, role: "admin", hideGlobalLayout: true }
        },
        {
          path: "bookings",
          name: "admin-bookings",
          component: () => import('@/views/admin/bookings.vue'),
          meta: { requiresAuth: true, role: "admin", hideGlobalLayout: true }
        },
        {
          path: "add_user",
          name: "add_user",
          component: Add_user,
          meta: { requiresAuth: true, role: "admin", hideGlobalLayout: true }
        },
        {
          path: "update_user/:id",
          name: "update_user",
          component: Update_user,
          meta: { requiresAuth: true, role: "admin", hideGlobalLayout: true }
        }
      ] // Add all the pages that are part of the admin layout here as children routes.
    },
    {
      path: '/trekker',
      name: 'trekker',
      component : TrekkerLayout,
      meta : { requiresAuth: true, roles: ["trekker"], hideGlobalLayout: true },
      children: [
        {
          path: '',
          name: 'trekker-dashboard',
          component: TrekkerDashboard,
          meta: { requiresAuth: true, roles: ['trekker'], hideGlobalLayout: true },
        },
        {
          path: 'browse',
          name: 'trekker-browse',
          component: () => import('@/views/user/browse.vue'),
          meta: { requiresAuth: true, roles: ['trekker'], hideGlobalLayout: true },
        },
        {
          path: 'bookings',
          name: 'trekker-bookings',
          component: () => import('@/views/user/bookings.vue'),
          meta: { requiresAuth: true, roles: ['trekker'], hideGlobalLayout: true },
        },
        {
          path: 'history',
          name: 'trekker-history',
          component: () => import('@/views/user/history.vue'),
          meta: { requiresAuth: true, roles: ['trekker'], hideGlobalLayout: true },
        },
        {
          path: 'profile',
          name: 'trekker-profile',
          component: TrekkerProfile,
          meta: { requiresAuth: true, roles: ['trekker'], hideGlobalLayout: true },
        },
      ],
    },
    {
      path: '/staff',
      name: 'staff',
      component : StaffLayout,
      meta : { requiresAuth: true, roles: ["staff"], hideGlobalLayout: true },
      children: [
        {
          path: '',
          name: 'staff-dashboard',
          component: StaffDashboard,
          meta: { requiresAuth: true, roles: ['staff'], hideGlobalLayout: true },
        },
        {
          path: 'treks/:trekId',
          name: 'staff-trek-detail',
          component: StaffTrekDetail,
          meta: { requiresAuth: true, roles: ['staff'], hideGlobalLayout: true },
        },
      ]
    }
]

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes
})

router.beforeEach((to) => {
  const authStore = useAuthStore()

  if (to.meta.requiresAuth && !authStore.isLoggedIn) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }

  if (to.meta.public && authStore.isLoggedIn) {
    return roleHome(authStore.role)
  }

  const allowedRoles = to.meta.roles || (to.meta.role ? [to.meta.role] : [])
  if (allowedRoles.length && !allowedRoles.includes(authStore.role)) {
    return roleHome(authStore.role)
  }

  return true
})

function roleHome(role) {
  return role === 'admin'
    ? { name: 'admin' }
    : role === 'staff'
      ? { name: 'staff' }
      : { name: 'trekker' }
}

export default router
