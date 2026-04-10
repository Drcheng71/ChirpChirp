<template>
  <div class="section">
    <div class="filter-bar">
      <select v-model="filterTeam" class="form-select" @change="loadPackets">
        <option value="">-- 所有团队 --</option>
        <option v-for="t in teams" :key="t._id" :value="t._id">{{ t.team_name }}</option>
      </select>
    </div>

    <div class="tbl-wrap">
      <table>
        <thead>
          <tr>
            <th>包 ID</th>
            <th>所属团队</th>
            <th>分配用户</th>
            <th>状态</th>
            <th>记录时间</th>
          </tr>
        </thead>
        <tbody v-if="loading"><tr><td colspan="5" style="text-align:center;padding:40px;">加载中...</td></tr></tbody>
        <tbody v-else-if="!packets.length"><tr><td colspan="5" style="text-align:center;padding:40px;color:var(--text-muted)">暂无数据</td></tr></tbody>
        <tbody v-else>
          <tr v-for="p in packets" :key="p._id">
            <td>{{ p.package_id }}</td>
            <td>{{ p.team_name }}</td>
            <td>{{ p.nickname || p.openid?.slice(0,8) || '-' }}</td>
            <td><span :class="'badge badge-' + p.status">{{ statusLabel(p.status) }}</span></td>
            <td style="color:var(--text-dim);font-size:12px;">{{ p.updated_at?.replace('T',' ').slice(0,19) || '-' }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, inject } from 'vue'
import { api } from '@/utils/api'

const toast = inject('toast')
const teams = ref([])
const packets = ref([])
const filterTeam = ref('')
const loading = ref(true)

const statusLabel = (s) => {
  const map = { recording: '录制中', submitted: '已提交', approved: '已通过' }
  return map[s] || s
}

onMounted(async () => {
  try {
    const data = await api('/api/admin/teams')
    teams.value = data.list || []
    await loadPackets()
  } catch (e) { toast(e.message, 'error') }
})

const loadPackets = async () => {
  loading.value = true
  try {
    const data = await api('/api/admin/packets' + (filterTeam.value ? `?team_id=${filterTeam.value}` : ''))
    packets.value = data.list || []
  } catch (e) {
    toast(e.message, 'error')
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.form-select { height: 38px; padding: 0 12px; border-radius: var(--radius-sm); border: 1px solid var(--border-solid); background: var(--card); color: var(--text); }
</style>
