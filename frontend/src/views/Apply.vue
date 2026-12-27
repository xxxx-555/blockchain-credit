<template>
  <h2 class="page-title">贷款申请</h2>
  <div v-if="store.user?.role !== 'borrower'" class="alert warn">
    当前角色为「{{ roleText(store.user?.role) }}」，无贷款申请权限。下方为系统申请列表（只读）；如需申请，请退出后以借款人账号登录。
  </div>
  <div v-else class="card">
    <h3>填写申请</h3>
    <form @submit.prevent="submit">
      <div class="form-grid">
        <div><label>贷款金额（元）</label><input v-model.number="form.amount" type="number" min="1" step="0.01" required /></div>
        <div><label>期限（月）</label><input v-model.number="form.term_months" type="number" min="1" max="360" required /></div>
        <div><label>年利率（如 0.045 表示 4.5%）</label><input v-model.number="form.annual_rate" type="number" min="0" step="0.0001" required /></div>
        <div><label>贷款用途</label><input v-model.trim="form.purpose" required placeholder="如：经营周转" /></div>
        <!-- 借款主体档案字段：课设可选填，后续信贷档案在此扩展 -->
        <div><label>主体类型</label>
          <select v-model="form.subject_type">
            <option value="individual">个人</option>
            <option value="enterprise">企业</option>
            <option value="farmer">借款主体</option>
          </select>
        </div>
        <div><label>经营类型（可选）</label><input v-model.trim="form.business_type" placeholder="如：种植 / 养殖 / 经营" /></div>
        <div><label>所在地区（可选）</label><input v-model.trim="form.region" placeholder="如：示例县示例镇" /></div>
      </div>
      <div style="margin-top:16px"><button class="btn" :disabled="submitting">{{ submitting ? '提交中…' : '提交申请并上链存证' }}</button></div>
    </form>
    <div v-if="created" class="alert ok" style="margin-top:16px">
      申请成功！贷款编号 #{{ created.id }}，金额 {{ fmtMoney(created.amount) }}，状态 {{ statusText(created.status) }}<br />
      数据哈希 data_hash：<span class="mono">{{ created.data_hash || '-' }}</span>
    </div>
  </div>
  <div class="card">
    <h3>{{ store.user?.role === 'borrower' ? '我的申请' : '申请列表（只读）' }}</h3>
    <div v-if="loading" class="loading">加载中…</div>
    <div v-else-if="!loans.length" class="empty">暂无贷款申请</div>
    <table v-else>
      <thead><tr><th>编号</th><th>借款人</th><th>金额</th><th>期限</th><th>年利率</th><th>用途</th><th>状态</th><th>申请时间</th></tr></thead>
      <tbody>
        <tr v-for="l in loans" :key="l.id">
          <td>#{{ l.id }}</td><td>{{ l.borrower_name || l.borrower_id }}</td><td>{{ fmtMoney(l.amount) }}</td>
          <td>{{ l.term_months }} 个月</td><td>{{ (l.annual_rate * 100).toFixed(2) }}%</td><td>{{ l.purpose }}</td>
          <td><StatusTag :status="l.status" /></td><td>{{ fmtDate(l.created_at) }}</td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
<script setup>
import { ref, reactive, onMounted } from 'vue'
import { api } from '../api.js'
import { store, toast } from '../store.js'
import { fmtMoney, fmtDate, roleText, statusText } from '../utils.js'
import StatusTag from '../components/StatusTag.vue'
const form = reactive({ amount: 100000, term_months: 12, annual_rate: 0.045, purpose: '', subject_type: 'individual', business_type: '', region: '' })
const loans = ref([]), loading = ref(true), submitting = ref(false), created = ref(null)
async function load() {
  loading.value = true
  try { loans.value = await api.loans() } catch (e) { toast(e.message, 'error') } finally { loading.value = false }
}
async function submit() {
  submitting.value = true
  try {
    created.value = await api.createLoan({ ...form })
    toast('贷款申请提交成功，已上链存证')
    await load()
  } catch (e) { toast(e.message, 'error') } finally { submitting.value = false }
}
onMounted(load)
</script>
<style scoped>.page-title { margin: 0 0 18px; color: #0f2a44; }</style>
