// 状态中文映射与格式化工具
export const STATUS_MAP = {
  Pending: '待审核', Approved: '已批准', Rejected: '已拒绝',
  Repaying: '还款中', Settled: '已结清', Overdue: '已逾期'
}
export const ROLE_MAP = { borrower: '借款人', banker: '信贷员', auditor: '审计员' }
export const statusText = s => STATUS_MAP[s] || s || '-'
export const roleText = r => ROLE_MAP[r] || r || '-'
export function fmtMoney(v) {
  if (v === null || v === undefined || v === '') return '-'
  const n = Number(v)
  return isNaN(n) ? String(v) : '¥' + n.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}
export function fmtDate(v) {
  if (!v) return '-'
  const d = new Date(v)
  return isNaN(d) ? String(v) : d.toLocaleString('zh-CN', { hour12: false })
}
export function fmtDateOnly(v) {
  if (!v) return '-'
  const d = new Date(v)
  return isNaN(d) ? String(v) : d.toLocaleDateString('zh-CN')
}
export const shortHash = h => h ? (h.length > 18 ? h.slice(0, 10) + '…' + h.slice(-8) : h) : '-'
// 信用分风险分档（仅展示用，审批结论由后端/信贷员决定）
export function riskLevel(score) {
  if (score === null || score === undefined) return { label: '未知', cls: 'gray', tip: '暂无信用分数据' }
  if (score >= 750) return { label: '低风险', cls: 'green', tip: '信用优秀，建议正常审批' }
  if (score >= 650) return { label: '中低风险', cls: 'blue', tip: '信用良好，注意核实还款能力' }
  if (score >= 550) return { label: '中高风险', cls: 'orange', tip: '信用一般，建议审慎评估或降低额度' }
  return { label: '高风险', cls: 'red', tip: '信用较差，建议重点审查' }
}
