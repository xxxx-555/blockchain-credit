import { createRouter, createWebHashHistory } from 'vue-router'
import { store } from './store.js'

const routes = [
  { path: '/login', component: () => import('./views/Login.vue'), meta: { public: true } },
  { path: '/', component: () => import('./views/Dashboard.vue') },
  { path: '/apply', component: () => import('./views/Apply.vue') },
  { path: '/review', component: () => import('./views/Review.vue') },
  { path: '/loans', component: () => import('./views/Loans.vue') },
  { path: '/audit', component: () => import('./views/Audit.vue') },
  { path: '/audit/:hash', component: () => import('./views/Audit.vue') },
  { path: '/agent', component: () => import('./views/Agent.vue') }
]
const router = createRouter({ history: createWebHashHistory(), routes })
// 路由守卫：未登录跳登录页
router.beforeEach(to => {
  if (!to.meta.public && !store.token) return '/login'
  if (to.path === '/login' && store.token) return '/'
})
export default router
