<template>
  <div id="mainApp">
    <!-- Header -->
    <header class="app-header">
      <div class="brand">
        <img src="@/assets/logo.png" alt="Logo" class="logo">
        <span class="brand-name">叽叽喳喳 · 管理后台</span>
      </div>
      <div class="header-right">
        <span class="user-badge">👤 {{ username }}</span>
        <button class="logout-btn" @click="handleLogout">退出登录</button>
      </div>
    </header>

    <!-- Tabs -->
    <nav class="tab-bar">
      <router-link to="/teams" class="tab-btn" active-class="active">📋 团队管理</router-link>
      <router-link to="/members" class="tab-btn" active-class="active">👥 用户管理</router-link>
      <router-link to="/audit" class="tab-btn" active-class="active">🎧 审核管理</router-link>
      <router-link to="/packets" class="tab-btn" active-class="active">📦 包管理</router-link>
    </nav>

    <div class="main-content">
      <router-view></router-view>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'

const router = useRouter()
const username = ref(localStorage.getItem('admin_user') || 'admin')

const handleLogout = () => {
  localStorage.removeItem('admin_token')
  localStorage.removeItem('admin_user')
  router.push('/login')
}
</script>

<style scoped>
.app-header {
  background: var(--bg-surface);
  border-bottom: 1px solid var(--border);
  padding: 16px 32px;
  display: flex; align-items: center; justify-content: space-between;
}
.brand { display: flex; align-items: center; gap: 12px; }
.brand-icon { font-size: 28px; }
.logo {
  width: auto; height: auto;
  border-radius: 8px; object-fit: cover;
}
.brand-name {
  font-size: 20px; font-weight: 800;
  background: linear-gradient(135deg, var(--primary), #a78bfa);
  -webkit-background-clip: text; -webkit-text-fill-color: transparent;
}
.header-right { display: flex; align-items: center; gap: 16px; }
.user-badge {
  font-size: 13px; color: var(--text-dim);
  background: var(--card); padding: 6px 14px;
  border-radius: 999px; border: 1px solid var(--border-solid);
}
.logout-btn {
  background: transparent; border: 1px solid var(--danger);
  color: var(--danger); padding: 6px 16px; border-radius: var(--radius-sm);
  font-size: 13px; cursor: pointer; font-weight: 600; transition: all 0.2s;
}
.logout-btn:hover { background: var(--danger); color: #fff; }

.tab-bar {
  background: var(--bg-surface); padding: 0 32px;
  display: flex; gap: 4px; border-bottom: 1px solid var(--border);
}
.tab-btn {
  padding: 12px 20px; font-size: 14px; font-weight: 600;
  color: var(--text-dim); background: transparent; border: none;
  cursor: pointer; border-bottom: 3px solid transparent; transition: all 0.2s;
  text-decoration: none;
}
.tab-btn:hover { color: var(--text); }
.tab-btn.active { color: var(--primary); border-bottom-color: var(--primary); }

.main-content { padding: 24px 32px; }
</style>
