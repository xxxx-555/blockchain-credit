import { reactive } from 'vue'

// 登录态：localStorage 持久化
export const store = reactive({
  token: localStorage.getItem('bc_token') || '',
  user: JSON.parse(localStorage.getItem('bc_user') || 'null')
})
export function setAuth(token, user) {
  store.token = token; store.user = user
  localStorage.setItem('bc_token', token)
  localStorage.setItem('bc_user', JSON.stringify(user))
}
export function clearAuth() {
  store.token = ''; store.user = null
  localStorage.removeItem('bc_token'); localStorage.removeItem('bc_user')
}

// 简单 Toast（全局队列）
export const toasts = reactive([])
let seq = 0
export function toast(msg, type = 'success') {
  const id = ++seq
  toasts.push({ id, msg, type })
  setTimeout(() => { const i = toasts.findIndex(t => t.id === id); if (i >= 0) toasts.splice(i, 1) }, 3500)
}
