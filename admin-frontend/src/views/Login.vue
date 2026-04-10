<template>
  <div class="login-overlay">
    <div class="login-card">
      <div class="login-logo">🐦</div>
      <div class="login-title">叽叽喳喳</div>
      <div class="login-subtitle">管理后台登录</div>
      <input v-model="username" class="login-input" type="text" placeholder="管理员账号" @keyup.enter="handleLogin">
      <input v-model="password" class="login-input" type="password" placeholder="密码" @keyup.enter="handleLogin">
      <button class="login-btn" @click="handleLogin" :disabled="loading">
        {{ loading ? '登录中...' : '登 录' }}
      </button>
      <div class="login-error">{{ errorMsg }}</div>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '@/utils/api'

const router = useRouter()
const username = ref('')
const password = ref('')
const errorMsg = ref('')
const loading = ref(false)

const handleLogin = async () => {
  if (!username.value || !password.value) {
    errorMsg.value = '请输入账号和密码'
    return
  }
  loading.value = true
  errorMsg.value = ''
  try {
    const res = await api('/api/admin/login', 'POST', { username: username.value, password: password.value })
    localStorage.setItem('admin_token', res.token)
    localStorage.setItem('admin_user', res.username)
    router.push('/')
  } catch (err) {
    errorMsg.value = err.message
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-overlay {
  position: fixed; inset: 0; z-index: 9999;
  background: var(--bg);
  display: flex; align-items: center; justify-content: center;
}
.login-card {
  background: var(--card); border: 1px solid var(--border-solid);
  border-radius: var(--radius-lg); padding: 48px 40px;
  width: 380px; text-align: center;
}
.login-logo { font-size: 48px; margin-bottom: 12px; }
.login-title { font-size: 24px; font-weight: 800; margin-bottom: 4px; }
.login-subtitle { color: var(--text-dim); font-size: 14px; margin-bottom: 32px; }
.login-input {
  width: 100%; height: 46px;
  background: var(--bg); border: 1px solid var(--border-solid);
  border-radius: var(--radius-sm); padding: 0 16px;
  color: var(--text); font-size: 14px; margin-bottom: 14px; transition: border-color 0.2s;
}
.login-input:focus { outline: none; border-color: var(--primary); }
.login-btn {
  width: 100%; height: 46px; margin-top: 8px;
  background: linear-gradient(135deg, var(--primary), #a78bfa);
  color: #fff; border: none; border-radius: var(--radius-sm);
  font-size: 15px; font-weight: 700; cursor: pointer; transition: transform 0.15s;
}
.login-btn:hover { transform: scale(1.01); }
.login-btn:active { transform: scale(0.99); }
.login-error { color: var(--danger); font-size: 13px; margin-top: 12px; min-height: 20px; }
</style>
