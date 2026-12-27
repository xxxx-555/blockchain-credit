<template>
  <div class="login-wrap">
    <div class="login-card">
      <h1>🏦 区块链商业银行信贷系统</h1>
      <p class="muted">基于区块链的信贷全流程管理 · 请登录</p>
      <form @submit.prevent="submit">
        <div class="field"><label>账号</label><input v-model.trim="username" required placeholder="请输入账号" /></div>
        <div class="field"><label>密码</label><input v-model="password" type="password" required placeholder="请输入密码" /></div>
        <div v-if="error" class="alert error">{{ error }}</div>
        <button class="btn login-btn" :disabled="loading">{{ loading ? '登录中…' : '登 录' }}</button>
      </form>
      <div class="demo">
        <p class="muted">演示账号（一键填充后点击登录，走真实登录接口）：</p>
        <div class="demo-btns">
          <button class="btn secondary small" @click="fill('borrower','borrower123')">借款人 borrower</button>
          <button class="btn secondary small" @click="fill('banker','banker123')">信贷员 banker</button>
          <button class="btn secondary small" @click="fill('auditor','auditor123')">审计员 auditor</button>
        </div>
      </div>
    </div>
  </div>
</template>
<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api.js'
import { setAuth, toast } from '../store.js'
const router = useRouter()
const username = ref(''), password = ref(''), loading = ref(false), error = ref('')
function fill(u, p) { username.value = u; password.value = p; error.value = '' }
async function submit() {
  loading.value = true; error.value = ''
  try {
    const r = await api.login(username.value, password.value)
    setAuth(r.token, r.user)
    toast(`欢迎，${r.user.display_name || r.user.username}`)
    router.push('/')
  } catch (e) { error.value = e.message } finally { loading.value = false }
}
</script>
<style scoped>
.login-wrap { min-height: 100vh; display: flex; align-items: center; justify-content: center; background: linear-gradient(160deg, #0f2a44, #14509e); padding: 20px; }
.login-card { background: #fff; border-radius: 14px; padding: 36px; width: 100%; max-width: 420px; box-shadow: 0 12px 40px rgba(0,0,0,.25); }
h1 { font-size: 21px; color: #0f2a44; margin: 0 0 6px; }
.field { margin: 16px 0; } .login-btn { width: 100%; padding: 12px; font-size: 16px; margin-top: 6px; }
.demo { margin-top: 22px; border-top: 1px solid #eef2f6; padding-top: 14px; }
.demo-btns { display: flex; gap: 8px; flex-wrap: wrap; }
</style>
