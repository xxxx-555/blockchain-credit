<template>
  <h2 class="page-title">信贷审批</h2>
  <div v-if="store.user?.role !== 'banker'" class="alert warn">
    当前角色为「{{ roleText(store.user?.role) }}」，无审批权限，仅可查看待审列表与详情。如需审批，请退出后以信贷员（banker）账号登录。
  </div>
  <div class="card">
    <h3>待审核贷款</h3>
    <div v-if="loading" class="loading">加载中…</div>
    <div v-else-if="!loans.length" class="empty">暂无待审核贷款</div>
    <table v-else>
      <thead><tr><th>编号</th><th>借款人</th><th>金额</th><th>期限</th><th>用途</th><th>信用分</th><th>申请时间</th></tr></thead>
      <tbody>
        <tr v-for="l in loans" :key="l.id" class="clickable" @click="select(l)">
          <td>#{{ l.id }}</td><td>{{ l.borrower_name || l.borrower_id }}</td><td>{{ fmtMoney(l.amount) }}</td>
          <td>{{ l.term_months }} 个月</td><td>{{ l.purpose }}</td><td>{{ l.credit_score_snapshot ?? '-' }}</td><td>{{ fmtDate(l.created_at) }}</td>
        </tr>
      </tbody>
    </table>
  </div>
  <div v-if="detailLoading" class="loading">加载详情…</div>
  <div v-else-if="selected" class="card">
    <h3>贷款 #{{ selected.id }} 详情</h3>
    <dl class="kv">
      <dt>借款人</dt><dd>{{ selected.borrower_name || selected.borrower_id }}</dd>
      <dt>金额 / 期限 / 年利率</dt><dd>{{ fmtMoney(selected.amount) }} / {{ selected.term_months }} 个月 / {{ (selected.annual_rate * 100).toFixed(2) }}%</dd>
      <dt>用途</dt><dd>{{ selected.purpose }}</dd>
      <dt>信用分</dt><dd>{{ selected.credit_score_snapshot ?? '-' }}　<span :class="['risk', risk.cls]">{{ risk.label }}</span> <span class="muted">{{ risk.tip }}</span></dd>
      <dt>状态</dt><dd><StatusTag :status="selected.status" /></dd>
      <dt>数据哈希</dt><dd class="mono">{{ selected.data_hash || '-' }}</dd>
    </dl>
    <template v-if="store.user?.role === 'banker' && selected.status === 'Pending'">
      <div class="actions">
        <button class="btn" :disabled="acting" @click="approve">批准</button>
      </div>
      <div class="reject-box">
        <label>拒绝原因（拒绝时必填）</label>
        <div class="reject-row">
          <input v-model.trim="reason" placeholder="请输入拒绝原因" />
          <button class="btn danger" :disabled="acting" @click="reject">拒绝</button>
        </div>
      </div>
    </template>
    <p v-else-if="selected.status !== 'Pending'" class="muted" style="margin-top:14px">该贷款已处理（{{ statusText(selected.status) }}），不可再次审批。</p>
  </div>
</template>
<script setup>
import { ref, computed, onMounted } from 'vue'
import { api } from '../api.js'
import { store, toast } from '../store.js'
import { fmtMoney, fmtDate, roleText, statusText, riskLevel } from '../utils.js'
import StatusTag from '../components/StatusTag.vue'
const loans = ref([]), loading = ref(true), selected = ref(null), detailLoading = ref(false), acting = ref(false), reason = ref('')
const risk = computed(() => riskLevel(selected.value?.credit_score_snapshot))
async function load() {
  loading.value = true
  try { loans.value = await api.loans('Pending') } catch (e) { toast(e.message, 'error') } finally { loading.value = false }
}
async function select(l) {
  detailLoading.value = true; reason.value = ''
  try { selected.value = await api.loan(l.id) } catch (e) { toast(e.message, 'error') } finally { detailLoading.value = false }
}
async function approve() {
  acting.value = true
  try { selected.value = await api.approve(selected.value.id); toast('已批准该贷款'); await load() }
  catch (e) { toast(e.message, 'error') } finally { acting.value = false }
}
async function reject() {
  if (!reason.value) { toast('请填写拒绝原因', 'error'); return }
  acting.value = true
  try { selected.value = await api.reject(selected.value.id, reason.value); toast('已拒绝该贷款'); await load() }
  catch (e) { toast(e.message, 'error') } finally { acting.value = false }
}
onMounted(load)
</script>
<style scoped>
.page-title { margin: 0 0 18px; color: #0f2a44; }
.actions { margin-top: 18px; } .reject-box { margin-top: 16px; max-width: 560px; }
.reject-row { display: flex; gap: 10px; }
.risk { padding: 2px 10px; border-radius: 999px; font-size: 12px; background: #eef2f6; }
.risk.green { background: #dcfce7; color: #166534; } .risk.blue { background: #dbeafe; color: #1e40af; }
.risk.orange { background: #ffedd5; color: #9a3412; } .risk.red { background: #fee2e2; color: #991b1b; }
</style>
