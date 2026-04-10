<template>
  <router-view></router-view>
  <div v-if="toastMsg" :class="['toast', 'toast-' + toastType]">
    {{ toastMsg }}
  </div>
</template>

<script setup>
import { ref, provide } from 'vue'

const toastMsg = ref('')
const toastType = ref('success')

const showToast = (msg, type = 'success') => {
  toastMsg.value = msg
  toastType.value = type
  setTimeout(() => { toastMsg.value = '' }, 3000)
}

provide('toast', showToast)
</script>

<style>
/* Toast global styles */
.toast {
  position: fixed; top: 20px; right: 20px; z-index: 5000;
  padding: 12px 24px; border-radius: var(--radius-sm);
  font-size: 14px; font-weight: 600; color: #fff;
  animation: slideUp 0.2s ease;
}
.toast-success { background: var(--success); }
.toast-error { background: var(--danger); }

@keyframes slideUp { from { opacity: 0; transform: translateY(20px); } to { opacity: 1; transform: translateY(0); } }
</style>
