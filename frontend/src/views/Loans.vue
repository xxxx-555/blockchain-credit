<template>
  <h2 class="page-title">贷款管理与还款</h2>
  <div class="card">
    <div class="toolbar">
      <h3 style="margin:0">贷款列表</h3>
      <select v-model="filter" @change="load" style="width:180px">
        <option value="">全部状态</option>
        <option v-for="(v, k) in STATUS_MAP" :key="k" :value="k">{{ v }}</option>
      </select>
    </div>
    <div v-if="loading" class="loading">加载中…</div>
    <div v-else-if="!loans.length" class="empty">暂无符合条件的贷款</div>
    <table v-else>
      <thead><tr><th>编号</th><th>借款人</th><th>金额</th><th>剩余本金</th><th>状态</th><th>下一还款日</th><th>操作</th></tr></thead>
      <tbody>
        <tr v-for="l in loans" :key="l.id" class="clickable" @click="open(l)">
          <td>#{{ l.id }}</td><td>{{ l.borrower_name || l.borrower_id }}</td><td>{{ fmtMoney(l.amount) }}</td>
          <td>{{ fmtMoney(l.remaining_principal) }}</td><td><StatusTag :status="l.status" /></td>
          <td>{{ fmtDateOnly(l.next_due_date) }}</td><td><button class="btn secondary small">详情 / 还款计划</button></td>
        </tr>
      </tbody>
    </table>
  </div>

  <div v-if="detailLoading" class="loading">加载详情…</div>
  <div v-else-if="selected" class="card">
    <h3>贷款 #{{ selected.id }} 详情 <StatusTag :status="selected.status" /></h3>
    <dl class="kv">
      <dt>借款人</dt><dd>{{ selected.borrower_name || selected.borrower_id }}</dd>
      <dt>金额 / 剩余本金</dt><dd>{{ fmtMoney(selected.amount) }} / {{ fmtMoney(selected.remaining_principal) }}</dd>
      <dt>用途</dt><dd>{{ selected.purpose }}</dd>
      <dt v-if="selected.reject_reason">拒绝原因</dt><dd v-if="selected.reject_reason">{{ selected.reject_reason }}</dd>
      <dt>批准 / 放款时间</dt><dd>{{ fmtDate(selected.approved_at) }} / {{ fmtDate(selected.disbursed_at) }}</dd>
      <dt>数据哈希</dt><dd class="mono">{{ selected.data_hash || '-' }}</dd>
    </dl>
    <div v-if="selected.status === 'Settled'" class="alert ok" style="margin-top:14px">🎉 该贷款已结清。</div>
    <div class="actions">
      <!-- 已批准待放款：信贷员放款 -->
      <button v-if="selected.status === 'Approved' && store.user?.role === 'banker'" class="btn" :disabled="acting" @click="disburse">放款</button>
      <span v-else-if="selected.status === 'Approved'" class="muted">已批准，等待信贷员放款。</span>
      <!-- 还款：仅借款人本人且还款中/逾期 -->
      <template v-if="['Repaying','Overdue'].includes(selected.status)">
        <button v-if="canRepay" class="btn" :disabled="acting" @click="repay">{{ acting ? '还款中…' : '偿还下一期' }}</button>
        <span v-else class="muted">还款需由借款人本人操作（当前账号无还款权限）。</span>
        <!-- 逾期标记：信贷员手动触发（演示失败/风控场景），逾期后信用分 -20 -->
        <button v-if="selected.status === 'Repaying' && store.user?.role === 'banker'" class="btn danger" :disabled="acting" @click="markOverdue">标记逾期</button>
      </template>
    </div>
    <h3 style="margin-top:22px">还款计划</h3>
    <div v-if="!schedule.length" class="empty">暂无还款计划（放款后生成）</div>
    <table v-else>
      <thead><tr><th>期数</th><th>到期日</th><th>本金</th><th>利息</th><th>合计</th><th>状态</th><th>链上交易</th></tr></thead>
      <tbody>
        <tr v-for="s in schedule" :key="s.id">
          <td>第 {{ s.period }} 期</td><td>{{ fmtDateOnly(s.due_date) }}</td><td>{{ fmtMoney(s.principal) }}</td>
          <td>{{ fmtMoney(s.interest) }}</td><td>{{ fmtMoney(s.total) }}</td>
          <td>{{ s.paid ? '已还' : (s.status || '未还') }}</td>
          <td><router-link v-if="s.tx_hash" class="mono" :to="`/audit/${s.tx_hash}`">{{ shortHash(s.tx_hash) }}</router-link><span v-else class="muted">-</span></td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
<script setup>
import { ref, computed, onMounted } from 'vue'
import { api } from '../api.js'
import { store, toast } from '../store.js'
import { fmtMoney, fmtDate, fmtDateOnly, shortHash, STATUS_MAP } from '../utils.js'
import StatusTag from '../components/StatusTag.vue'
const loans = ref([]), loading = ref(true), filter = ref(''), selected = ref(null), schedule = ref([]), detailLoading = ref(false), acting = ref(false)
const canRepay = computed(() => store.user?.role === 'borrower' && selected.value && Number(selected.value.borrower_id) === Number(store.user.id))
async function load() {
  loading.value = true
  try { loans.value = await api.loans(filter.value || undefined) } catch (e) { toast(e.message, 'error') } finally { loading.value = false }
}
async function open(l) {
  detailLoading.value = true
  try {
    selected.value = await api.loan(l.id)
    schedule.value = await api.schedule(l.id).catch(() => [])
  } catch (e) { toast(e.message, 'error') } finally { detailLoading.value = false }
}
async function refresh() { await load(); if (selected.value) await open(selected.value) }
async function disburse() {
  acting.value = true
  try { selected.value = await api.disburse(selected.value.id); toast('放款成功，已生成还款计划'); await refresh() }
  catch (e) { toast(e.message, 'error') } finally { acting.value = false }
}
async function markOverdue() {
  acting.value = true
  try { selected.value = await api.markOverdue(selected.value.id); toast('已标记逾期，借款人信用分 -20', 'error'); await refresh() }
  catch (e) { toast(e.message, 'error') } finally { acting.value = false }
}
async function repay() {
  acting.value = true
  try {
    const r = await api.repay(selected.value.id)
    toast(r.tx_hash ? `还款成功，链上交易 ${shortHash(r.tx_hash)}` : '还款成功')
    await refresh()
  } catch (e) { toast(e.message, 'error') } finally { acting.value = false }
}
onMounted(load)
</script>
<style scoped>
.page-title { margin: 0 0 18px; color: #0f2a44; }
.toolbar { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
.actions { margin-top: 16px; display: flex; gap: 12px; align-items: center; }
</style>
