<template>
  <h2 class="page-title">链上存证 / 审计</h2>

  <div v-if="detailLoading" class="loading">加载交易详情…</div>
  <div v-else-if="detail" class="card">
    <h3>交易详情</h3>
    <dl class="kv">
      <dt>交易哈希</dt><dd class="mono">{{ detail.tx_hash }}</dd>
      <dt>贷款编号</dt><dd>#{{ detail.loan_id }}</dd>
      <dt>动作</dt><dd>{{ detail.action }}</dd>
      <dt>区块高度</dt><dd>{{ detail.block_number ?? '-' }}</dd>
      <dt>发送方</dt><dd class="mono">{{ detail.from_address || '-' }}</dd>
      <dt>接收方</dt><dd class="mono">{{ detail.to_address || '-' }}</dd>
      <dt>时间</dt><dd>{{ fmtDate(detail.created_at) }}</dd>
      <template v-for="(v, k) in extraFields" :key="k"><dt>{{ k }}</dt><dd class="mono">{{ typeof v === 'object' ? JSON.stringify(v) : v }}</dd></template>
    </dl>
    <div style="margin-top:14px"><router-link to="/audit">← 返回交易列表</router-link></div>
  </div>
  <div v-else-if="route.params.hash && detailError" class="alert error">{{ detailError }} <router-link to="/audit">返回列表</router-link></div>

  <div class="card">
    <h3>哈希校验（校验贷款数据是否被篡改）</h3>
    <div class="verify-row">
      <select v-model="verifyLoanId" style="max-width:320px">
        <option value="">选择贷款编号…</option>
        <option v-for="l in loans" :key="l.id" :value="l.id">#{{ l.id }} {{ l.borrower_name || '' }} {{ fmtMoney(l.amount) }}（{{ statusText(l.status) }}）</option>
      </select>
      <input v-model="verifyLoanId" type="number" placeholder="或手动输入 loan_id" style="max-width:200px" />
      <button class="btn" :disabled="!verifyLoanId || verifying" @click="verify">{{ verifying ? '校验中…' : '开始校验' }}</button>
    </div>
    <div v-if="verifyResult" :class="['alert', verifyResult.matched ? 'ok' : 'error']" style="margin-top:14px">
      <strong>{{ verifyResult.matched ? '✅ 校验通过：链上哈希与当前数据一致' : '❌ 校验不一致：数据可能已被篡改！' }}</strong><br />
      贷款 #{{ verifyResult.loan_id }}，校验时间 {{ fmtDate(verifyResult.checked_at) }}<br />
      链上哈希：<span class="mono">{{ verifyResult.onchain_hash || '-' }}</span><br />
      重算哈希：<span class="mono">{{ verifyResult.computed_hash || '-' }}</span>
    </div>
  </div>

  <div class="card">
    <h3>链上交易列表</h3>
    <div v-if="loading" class="loading">加载中…</div>
    <div v-else-if="!txs.length" class="empty">暂无链上交易</div>
    <table v-else>
      <thead><tr><th>贷款编号</th><th>动作</th><th>交易哈希</th><th>区块高度</th><th>时间</th></tr></thead>
      <tbody>
        <tr v-for="t in txs" :key="t.id">
          <td>#{{ t.loan_id }}</td><td>{{ t.action }}</td>
          <td><router-link class="mono" :to="`/audit/${t.tx_hash}`">{{ shortHash(t.tx_hash) }}</router-link></td>
          <td>{{ t.block_number ?? '-' }}</td><td>{{ fmtDate(t.created_at) }}</td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../api.js'
import { toast } from '../store.js'
import { fmtMoney, fmtDate, shortHash, statusText } from '../utils.js'
const route = useRoute()
const txs = ref([]), loans = ref([]), loading = ref(true)
const detail = ref(null), detailLoading = ref(false), detailError = ref('')
const verifyLoanId = ref(''), verifying = ref(false), verifyResult = ref(null)
const KNOWN = ['id','tx_hash','loan_id','action','block_number','from_address','to_address','created_at']
const extraFields = computed(() => {
  if (!detail.value) return {}
  return Object.fromEntries(Object.entries(detail.value).filter(([k]) => !KNOWN.includes(k)))
})
async function loadDetail(hash) {
  detail.value = null; detailError.value = ''
  if (!hash) return
  detailLoading.value = true
  try { detail.value = await api.transaction(hash) }
  catch (e) { detailError.value = e.message } finally { detailLoading.value = false }
}
watch(() => route.params.hash, loadDetail, { immediate: true })
async function verify() {
  verifying.value = true; verifyResult.value = null
  try {
    verifyResult.value = await api.verify(verifyLoanId.value)
    toast(verifyResult.value.matched ? '哈希校验通过' : '哈希校验不一致', verifyResult.value.matched ? 'success' : 'error')
  } catch (e) { toast(e.message, 'error') } finally { verifying.value = false }
}
onMounted(async () => {
  try {
    [txs.value, loans.value] = await Promise.all([api.transactions(), api.loans().catch(() => [])])
  } catch (e) { toast(e.message, 'error') } finally { loading.value = false }
})
</script>
<style scoped>
.page-title { margin: 0 0 18px; color: #0f2a44; }
.verify-row { display: flex; gap: 10px; flex-wrap: wrap; }
</style>
