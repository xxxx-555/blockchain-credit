<template>
  <h2 class="page-title">工作台</h2>
  <div v-if="loading" class="loading">加载中…</div>
  <div v-else-if="error" class="alert error">{{ error }} <button class="btn secondary small" @click="load">重试</button></div>
  <template v-else-if="stats">
    <div class="stats">
      <div class="stat"><div class="num">{{ stats.pending_count }}</div><div class="lbl">待审核</div></div>
      <div class="stat"><div class="num">{{ stats.repaying_count }}</div><div class="lbl">还款中</div></div>
      <div class="stat danger"><div class="num">{{ stats.overdue_count }}</div><div class="lbl">已逾期</div></div>
      <div class="stat ok"><div class="num">{{ stats.settled_count }}</div><div class="lbl">已结清</div></div>
      <div class="stat"><div class="num">{{ stats.chain_tx_count }}</div><div class="lbl">链上交易数</div></div>
      <div class="stat"><div class="num small-num">{{ fmtMoney(stats.total_amount) }}</div><div class="lbl">贷款总额（共 {{ stats.total_loans }} 笔）</div></div>
    </div>
    <div class="card">
      <h3>最近链上动态</h3>
      <div v-if="!stats.recent?.length" class="empty">暂无链上交易记录</div>
      <table v-else>
        <thead><tr><th>贷款编号</th><th>动作</th><th>交易哈希（点击查看审计详情）</th><th>时间</th></tr></thead>
        <tbody>
          <tr v-for="r in stats.recent" :key="r.id">
            <td>#{{ r.loan_id }}</td><td>{{ r.action }}</td>
            <td><router-link class="mono" :to="`/audit/${r.tx_hash}`">{{ shortHash(r.tx_hash) }}</router-link></td>
            <td>{{ fmtDate(r.created_at) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </template>
</template>
<script setup>
import { ref, onMounted } from 'vue'
import { api } from '../api.js'
import { fmtMoney, fmtDate, shortHash } from '../utils.js'
const stats = ref(null), loading = ref(true), error = ref('')
async function load() {
  loading.value = true; error.value = ''
  try { stats.value = await api.dashboard() } catch (e) { error.value = e.message } finally { loading.value = false }
}
onMounted(load)
</script>
<style scoped>
.page-title { margin: 0 0 18px; color: #0f2a44; }
.stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 16px; margin-bottom: 16px; }
.stat { background: #fff; border: 1px solid #e2e8f0; border-top: 4px solid #14509e; border-radius: 10px; padding: 18px; }
.stat.danger { border-top-color: #d92d20; } .stat.ok { border-top-color: #16a34a; }
.num { font-size: 30px; font-weight: 700; color: #0f2a44; } .small-num { font-size: 20px; padding-top: 6px; }
.lbl { color: #64748b; font-size: 13px; margin-top: 4px; }
</style>
