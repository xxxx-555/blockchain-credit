<template>
  <h2 class="page-title">智能体助手</h2>
  <div class="card chat-card">
    <div class="examples">
      <span class="muted">示例问题（点击直接发送真实请求）：</span>
      <button v-for="q in examples" :key="q" class="btn secondary small" :disabled="sending" @click="send(q)">{{ q }}</button>
    </div>
    <div class="messages" ref="msgBox">
      <div v-if="!messages.length" class="empty">向智能体提问，例如查询贷款状态、计算还款计划或评估风险。工具调用过程与结构化结果会实时展示。</div>
      <div v-for="(m, i) in messages" :key="i" :class="['msg', m.role]">
        <div class="msg-head">{{ m.role === 'user' ? '我' : '🤖 智能体' }}</div>
        <!-- 用户消息 -->
        <div v-if="m.role === 'user'" class="bubble user-bubble">{{ m.text }}</div>
        <!-- 助手消息：按事件顺序渲染 -->
        <template v-else>
          <div v-for="(part, j) in m.parts" :key="j">
            <div v-if="part.type === 'token'" class="bubble">{{ part.content }}</div>
            <div v-else-if="part.type === 'tool_call'" class="tool-card">
              🔧 调用工具 <strong>{{ part.name }}</strong>
              <pre v-if="part.args">{{ pretty(part.args) }}</pre>
            </div>
            <div v-else-if="part.type === 'tool_result'" class="tool-card result">
              ✅ 工具结果 <strong>{{ part.name }}</strong>
              <pre>{{ pretty(part.result) }}</pre>
            </div>
            <div v-else-if="part.type === 'structured'" class="structured">
              <div class="structured-title">{{ structuredTitle(part.kind) }}</div>
              <!-- 还款计划表 -->
              <table v-if="isPlan(part)" >
                <thead><tr><th v-for="c in planColumns(part)" :key="c">{{ c }}</th></tr></thead>
                <tbody><tr v-for="(row, r) in planRows(part)" :key="r"><td v-for="c in planColumns(part)" :key="c">{{ formatCell(row[c]) }}</td></tr></tbody>
              </table>
              <!-- 风险评估 / 其他对象：键值卡片 -->
              <dl v-else-if="isPlainObject(part.data)" class="kv">
                <template v-for="(v, k) in part.data" :key="k"><dt>{{ k }}</dt><dd>{{ formatCell(v) }}</dd></template>
              </dl>
              <pre v-else>{{ pretty(part.data) }}</pre>
            </div>
            <div v-else-if="part.type === 'refusal'" class="alert warn">🚫 {{ part.content }}</div>
            <div v-else-if="part.type === 'error'" class="alert error">⚠️ {{ part.content }}</div>
          </div>
          <div v-if="m.streaming && !m.parts.length" class="muted">思考中…</div>
          <div v-else-if="m.streaming" class="muted">生成中…</div>
        </template>
      </div>
    </div>
    <div class="composer">
      <input v-model="loanId" type="number" placeholder="贷款编号（可选）" style="max-width:170px" />
      <input v-model.trim="input" placeholder="请输入问题，回车发送" @keyup.enter="send()" />
      <button class="btn" :disabled="sending || !input" @click="send()">{{ sending ? '发送中…' : '发送' }}</button>
    </div>
  </div>
</template>
<script setup>
import { ref, nextTick } from 'vue'
import { agentChat } from '../api.js'
import { toast } from '../store.js'
const examples = ['查询我的贷款状态', '帮我算一下还款计划', '评估一下这笔贷款的风险', '预测一下明天股票涨跌']
const messages = ref([]), input = ref(''), loanId = ref(''), sending = ref(false), msgBox = ref(null)
const pretty = v => typeof v === 'string' ? v : JSON.stringify(v, null, 2)
const isPlainObject = v => v && typeof v === 'object' && !Array.isArray(v)
function structuredTitle(kind) {
  return { repayment_plan: '📅 还款计划', risk_assessment: '⚖️ 风险评估' }[kind] || `结构化结果（${kind}）`
}
// 还款计划数据兼容：数组本身，或 {schedule/items/plan: [...]}
function planRows(part) {
  const d = part.data
  if (Array.isArray(d)) return d
  for (const k of ['schedule', 'items', 'plan', 'installments', 'rows']) if (Array.isArray(d?.[k])) return d[k]
  return []
}
const isPlan = part => part.kind === 'repayment_plan' && planRows(part).length > 0
const planColumns = part => Object.keys(planRows(part)[0] || {})
const formatCell = v => v === null || v === undefined ? '-' : (typeof v === 'object' ? JSON.stringify(v) : v)
async function scroll() { await nextTick(); if (msgBox.value) msgBox.value.scrollTop = msgBox.value.scrollHeight }
async function send(text) {
  const message = (text || input.value).trim()
  if (!message || sending.value) return
  input.value = ''
  messages.value.push({ role: 'user', text: message })
  const reply = { role: 'assistant', parts: [], streaming: true }
  messages.value.push(reply)
  sending.value = true; scroll()
  try {
    await agentChat(message, loanId.value, ev => {
      if (ev.type === 'token') {
        // 连续 token 合并到同一个气泡，实现流式渲染
        const last = reply.parts[reply.parts.length - 1]
        if (last?.type === 'token') last.content += ev.content || ''
        else reply.parts.push({ type: 'token', content: ev.content || '' })
      } else if (ev.type === 'done') {
        reply.streaming = false
      } else if (['tool_call', 'tool_result', 'structured', 'refusal', 'error'].includes(ev.type)) {
        reply.parts.push(ev)
      }
      scroll()
    })
  } catch (e) {
    reply.parts.push({ type: 'error', content: e.message })
    toast(e.message, 'error')
  } finally { reply.streaming = false; sending.value = false; scroll() }
}
</script>
<style scoped>
.page-title { margin: 0 0 18px; color: #0f2a44; }
.examples { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin-bottom: 14px; }
.messages { height: 520px; overflow-y: auto; border: 1px solid #eef2f6; border-radius: 10px; padding: 16px; background: #f8fafc; }
.msg { margin-bottom: 18px; } .msg.user { text-align: right; }
.msg-head { font-size: 12px; color: #94a3b8; margin-bottom: 5px; }
.bubble { display: inline-block; text-align: left; background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 10px 14px; white-space: pre-wrap; line-height: 1.6; max-width: 92%; margin-bottom: 8px; }
.user-bubble { background: #0f3a66; color: #fff; border-color: #0f3a66; }
.tool-card { text-align: left; background: #eff6ff; border: 1px solid #bfdbfe; border-radius: 10px; padding: 10px 14px; margin-bottom: 8px; font-size: 13.5px; }
.tool-card.result { background: #f0fdf4; border-color: #bbf7d0; }
.tool-card pre, .structured pre { white-space: pre-wrap; word-break: break-all; font-size: 12.5px; margin: 8px 0 0; max-height: 220px; overflow: auto; }
.structured { text-align: left; background: #fff; border: 1px solid #c3d0df; border-left: 4px solid #14509e; border-radius: 10px; padding: 14px; margin-bottom: 8px; overflow-x: auto; }
.structured-title { font-weight: 700; color: #0f2a44; margin-bottom: 10px; }
.composer { display: flex; gap: 10px; margin-top: 14px; }
</style>
