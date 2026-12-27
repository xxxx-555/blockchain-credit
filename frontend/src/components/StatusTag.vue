<template><span :class="['tag', status]">{{ statusText(status) }}</span></template>
<script setup>
import { statusText } from '../utils.js'
defineProps({ status: String })
</script>
