import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  {
    path: '/login',
    name: 'Login',
    component: () => import('../views/Login.vue'),
    meta: { requiresAuth: false }
  },
  {
    path: '/',
    name: 'Dashboard',
    component: () => import('../views/Dashboard.vue'),
    meta: { requiresAuth: true },
    children: [
      { path: 'teams', name: 'Teams', component: () => import('../components/TeamManage.vue') },
      { path: 'members', name: 'Members', component: () => import('../components/UserManage.vue') },
      { path: 'audit', name: 'Audit', component: () => import('../components/AuditManage.vue') },
      { path: 'packets', name: 'Packets', component: () => import('../components/PacketManage.vue') },
      { path: '', redirect: '/teams' }
    ]
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

router.beforeEach((to, from, next) => {
  const token = localStorage.getItem('admin_token')
  if (to.meta.requiresAuth && !token) {
    next('/login')
  } else if (to.path === '/login' && token) {
    next('/')
  } else {
    next()
  }
})

export default router
