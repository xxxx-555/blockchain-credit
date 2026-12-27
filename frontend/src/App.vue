<template>
  <Toast />
  <router-view v-if="$route.path === '/login'" />
  <div v-else class="layout">
    <aside class="sidebar">
      <div class="brand">🏦 区块链信贷系统</div>
      <div class="brand-sub">商业银行信贷全流程管理</div>
      <nav>
        <router-link to="/" exact-active-class="active">📊 工作台</router-link>
        <router-link to="/apply" active-class="active">📝 贷款申请</router-link>
        <router-link to="/review" active-class="active">✅ 信贷审批</router-link>
        <router-link to="/loans" active-class="active">💳 贷款管理与还款</router-link>
        <router-link to="/audit" active-class="active">🔗 链上存证 / 审计</router-link>
        <router-link to="/agent" active-class="active">🤖 智能体助手</router-link>
      </nav>
    </aside>
    <div class="main">
      <header class="topbar">
        <span class="muted">基于区块链的商业银行信贷全流程管理系统</span>
        <span v-if="store.user" class="user">
          {{ store.user.display_name || store.user.username }}（{{ roleText(store.user.role) }}）
          <span v-if="store.user.credit_score != null" class="muted">信用分 {{ store.user.credit_score }}</span>
          <button class="btn secondary small" @click="logout">退出 / 切换账号</button>
        </span>
      </header>
      <div class="content"><router-view /></div>
    </div>
  </div>
</template>
<script setup>
import { useRouter } from 'vue-router'
import Toast from './components/Toast.vue'
import { store, clearAuth } from './store.js'
import { roleText } from './utils.js'
const router = useRouter()
function logout() { clearAuth(); router.push('/login') }
</script>
<style scoped>
.layout { display: flex; min-height: 100vh; }
.sidebar { width: 230px; background: #0f2a44; color: #dbe7f3; padding: 22px 0; flex-shrink: 0; }
.brand { font-size: 18px; font-weight: 700; color: #fff; padding: 0 20px; }
.brand-sub { font-size: 12px; color: #8fb0d1; padding: 6px 20px 20px; border-bottom: 1px solid rgba(255,255,255,.12); margin-bottom: 14px; }
nav a { display: block; padding: 12px 20px; color: #dbe7f3; font-size: 15px; }
nav a:hover { background: rgba(255,255,255,.08); text-decoration: none; }
nav a.active { background: #14509e; color: #fff; }
.main { flex: 1; min-width: 0; }
.topbar { background: #fff; border-bottom: 1px solid #e2e8f0; padding: 14px 24px; display: flex; justify-content: space-between; align-items: center; gap: 16px; flex-wrap: wrap; }
.user { display: flex; align-items: center; gap: 12px; font-size: 14px; }
.content { padding: 24px; max-width: 1180px; margin: 0 auto; }
@media (max-width: 760px) { .sidebar { width: 64px; } .brand, .brand-sub, nav a { font-size: 0; } nav a::first-letter { font-size: 18px; } }
</style>
