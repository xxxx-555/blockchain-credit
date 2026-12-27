import { store, clearAuth } from './store.js'

// 统一 fetch 封装：带 token、解析 {"detail": "..."} 错误
async function request(path, options = {}) {
  const headers = { 'Content-Type': 'application/json', ...(options.headers || {}) }
  if (store.token) headers.Authorization = `Bearer ${store.token}`
  let res
  try {
    res = await fetch(path, { ...options, headers })
  } catch (e) {
    throw new Error('无法连接后端服务，请确认后端已启动（http://localhost:8000）')
  }
  if (res.status === 401) { clearAuth(); location.hash = '#/login' }
  const text = await res.text()
  let data = null
  try { data = text ? JSON.parse(text) : null } catch { data = text }
  if (!res.ok) throw new Error((data && data.detail) || `请求失败（${res.status}）`)
  return data
}
const get = p => request(p)
const post = (p, body) => request(p, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) })

export const api = {
  login: (username, password) => post('/api/auth/login', { username, password }),
  dashboard: () => get('/api/dashboard/stats'),
  loans: status => get('/api/loans' + (status ? `?status=${encodeURIComponent(status)}` : '')),
  createLoan: body => post('/api/loans', body),
  loan: id => get(`/api/loans/${id}`),
  approve: id => post(`/api/loans/${id}/approve`),
  reject: (id, reason) => post(`/api/loans/${id}/reject`, { reason }),
  disburse: id => post(`/api/loans/${id}/disburse`),
  markOverdue: id => post(`/api/loans/${id}/mark-overdue`),
  schedule: id => get(`/api/loans/${id}/schedule`),
  repay: (id, amount) => post(`/api/loans/${id}/repay`, amount ? { amount } : {}),
  transactions: () => get('/api/chain/transactions'),
  transaction: hash => get(`/api/chain/transactions/${encodeURIComponent(hash)}`),
  verify: loanId => post(`/api/chain/verify/${loanId}`)
}

// 智能体 SSE：POST 后逐行解析 data: {json}，回调每个事件
export async function agentChat(message, loanId, onEvent) {
  const body = { message }
  if (loanId) body.loan_id = Number(loanId)
  let res
  try {
    res = await fetch('/api/agent/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${store.token}` },
      body: JSON.stringify(body)
    })
  } catch { throw new Error('无法连接后端服务，请确认后端已启动') }
  if (!res.ok) {
    let detail = `请求失败（${res.status}）`
    try { const d = await res.json(); if (d.detail) detail = d.detail } catch {}
    throw new Error(detail)
  }
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buf = ''
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buf += decoder.decode(value, { stream: true })
    const lines = buf.split('\n'); buf = lines.pop()
    for (const line of lines) {
      const s = line.trim()
      if (!s.startsWith('data:')) continue
      const payload = s.slice(5).trim()
      if (!payload || payload === '[DONE]') continue
      try { onEvent(JSON.parse(payload)) } catch { /* 忽略非 JSON 行 */ }
    }
  }
  if (buf.trim().startsWith('data:')) {
    try { onEvent(JSON.parse(buf.trim().slice(5).trim())) } catch {}
  }
}
