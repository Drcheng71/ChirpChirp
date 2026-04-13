<template>
  <div class="section">
    <div class="filter-bar">
      <select v-model="filterTeam" class="form-select" @change="loadMembers">
        <option value="">-- 所有团队 --</option>
        <option v-for="t in teams" :key="t._id" :value="t._id">{{ t.team_name }}</option>
      </select>
      <input type="date" v-model="filterDate" class="form-select" style="margin-left: 12px" @change="loadMembers" />
    </div>

    <div class="tbl-wrap">
      <table>
        <thead>
          <tr>
            <th>用户ID</th>
            <th>昵称</th>
            <th>所属团队</th>
            <th>已领包数</th>
            <th>提交录音</th>
            <th>加入时间</th>
            <th>状态</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody v-if="loading"><tr><td colspan="8" style="text-align:center;padding:40px;">加载中...</td></tr></tbody>
        <tbody v-else-if="!members.length"><tr><td colspan="8" style="text-align:center;padding:40px;color:var(--text-muted)">暂无数据</td></tr></tbody>
        <tbody v-else>
          <tr v-for="m in members" :key="m.user_id + m.team_id">
            <td>{{ m.user_id }}</td>
            <td>{{ m.nickname || '-' }}</td>
            <td>{{ m.team_name }}</td>
            <td>{{ m.packets_claimed }}</td>
            <td>{{ m.audio_submitted }}</td>
            <td>{{ m.joined_at?.replace('T',' ').slice(0,19) || '-' }}</td>
            <td>
              <span v-if="m.is_blacklisted" class="badge badge-blacklisted">已拉黑</span>
              <span v-else class="badge badge-normal">正常</span>
            </td>
            <td>
              <button v-if="m.is_blacklisted" class="btn btn-success btn-sm" @click="unblacklistUser(m.user_id, m.team_id)">解除拉黑</button>
              <button v-else class="btn btn-danger btn-sm" @click="blacklistUser(m.user_id, m.team_id)">拉黑</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, inject } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '@/utils/api'

const toast = inject('toast')
const route = useRoute()
const teams = ref([])
const members = ref([])
const filterTeam = ref(route.query.team_id || '')
const filterDate = ref('')
const loading = ref(true)

onMounted(async () => {
  try {
    const data = await api('/api/admin/teams')
    teams.value = data.list || []
    await loadMembers()
  } catch (e) { toast(e.message, 'error') }
})

const loadMembers = async () => {
  loading.value = true
  try {
    const params = new URLSearchParams()
    if (filterTeam.value) params.append('team_id', filterTeam.value)
    if (filterDate.value) params.append('date', filterDate.value)
    const data = await api(`/api/admin/team_members?${params.toString()}`)
    members.value = data.list || []
  } catch (e) {
    toast(e.message, 'error')
  } finally {
    loading.value = false
  }
}

const blacklistUser = async (userId, teamId) => {
  if (!confirm('确定拉黑此用户吗？\n拉黑后该用户将无法继续参与本团队任务。')) return
  try {
    await api('/api/admin/blacklist_user', 'POST', { user_id: userId, team_id: teamId })
    toast('已拉黑')
    loadMembers()
  } catch (e) { toast(e.message, 'error') }
}

const unblacklistUser = async (userId, teamId) => {
  try {
    await api('/api/admin/unblacklist_user', 'POST', { user_id: userId, team_id: teamId })
    toast('已解除拉黑')
    loadMembers()
  } catch (e) { toast(e.message, 'error') }
}
</script>

<style scoped>
.form-select { height: 38px; padding: 0 12px; border-radius: var(--radius-sm); border: 1px solid var(--border-solid); background: var(--card); color: var(--text); }
</style>
