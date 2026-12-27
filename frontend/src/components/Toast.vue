<template>
  <div class="toasts">
    <div v-for="t in toasts" :key="t.id" :class="['toast', t.type]">{{ t.msg }}</div>
  </div>
</template>
<script setup>
import { toasts } from '../store.js'
</script>
<style scoped>
.toasts { position: fixed; top: 20px; right: 20px; z-index: 999; display: flex; flex-direction: column; gap: 10px; }
.toast { background: #0f3a66; color: #fff; padding: 12px 18px; border-radius: 8px; box-shadow: 0 4px 16px rgba(0,0,0,.18); font-size: 14px; max-width: 380px; }
.toast.error { background: #b42318; }
</style>
