<template>
  <div class="section">
    <div class="section-header">
      <h2 class="section-title">团队列表</h2>
      <button class="btn btn-primary" @click="showCreateModal = true">＋ 创建团队</button>
    </div>

    <div v-if="loading" class="empty-state">加载中...</div>
    <div v-else-if="!teams.length" class="empty-state">
      <div class="empty-icon">📋</div>
      <div class="empty-text">暂无团队</div>
    </div>
    
    <div v-else>
      <div v-for="t in teams" :key="t._id" class="card">
        <div class="card-row">
          <div class="card-info">
            <div class="card-title">{{ t.team_name }}</div>
            <div class="card-sub">{{ t.region }} · {{ t.dialect }} · 邀请码: <strong>{{ t.invite_code }}</strong></div>
          </div>
          <div class="btn-group">
            <button class="btn btn-outline btn-sm" @click="openImportModal(t)">📄 导入文本</button>
            <router-link :to="{ path: '/members', query: { team_id: t._id } }" class="btn btn-outline btn-sm">👥 成员</router-link>
            <button class="btn btn-danger btn-sm" @click="deleteTeam(t._id)">删除</button>
          </div>
        </div>
        <div class="card-stats">
          <div class="stat"><div class="stat-val">{{ t.member_count }}</div><div class="stat-lbl">成员</div></div>
          <div class="stat"><div class="stat-val">{{ t.total_tasks || 0 }}</div><div class="stat-lbl">总任务包</div></div>
          <div class="stat"><div class="stat-val" style="color:var(--text-dim)">{{ t.unclaimed_tasks || 0 }}</div><div class="stat-lbl">待领取</div></div>
          <div class="stat"><div class="stat-val" style="color:var(--warning)">{{ t.recording_tasks || 0 }}</div><div class="stat-lbl">录音中</div></div>
          <div class="stat"><div class="stat-val" style="color:var(--success)">{{ (t.submitted_tasks || 0) + (t.approved_tasks || 0) }}</div><div class="stat-lbl">提交完成</div></div>
          <div class="stat"><div class="stat-val">{{ t.audio_count }}</div><div class="stat-lbl">总音频数</div></div>
        </div>
      </div>
    </div>

    <!-- Create Team Modal -->
    <div v-if="showCreateModal" class="modal-overlay" @click.self="showCreateModal = false">
      <div class="modal">
        <div class="modal-title">创建新团队</div>
        <div class="form-group"><label class="form-label">团队名称</label><input v-model="form.team_name" class="form-input" placeholder="我的团队"></div>
        <div class="form-group"><label class="form-label">邀请码</label><input v-model="form.invite_code" class="form-input" placeholder="ABC123" style="text-transform:uppercase"></div>
        <div class="form-group"><label class="form-label">地区</label><input v-model="form.region" class="form-input" placeholder="福建龙岩"></div>
        <div class="form-group"><label class="form-label">方言</label><input v-model="form.dialect" class="form-input" placeholder="客家话"></div>
        <div class="form-group"><label class="form-label">每包条数</label><input v-model="form.packet_size" class="form-input" type="number" min="1"></div>
        <div class="modal-footer">
          <button class="btn btn-outline" @click="showCreateModal = false">取消</button>
          <button class="btn btn-primary" @click="submitCreateTeam">创建</button>
        </div>
      </div>
    </div>

    <!-- Import Modal -->
    <div v-if="showImportModal" class="modal-overlay" @click.self="showImportModal = false">
      <div class="modal">
        <div class="modal-title">导入文本 — {{ activeTeam?.team_name }}</div>
        <p style="color:var(--text-dim);font-size:13px;margin-bottom:16px;">Excel 格式：第一列 package_id，第二列 text</p>
        <div class="form-group">
          <input type="file" ref="fileInput" accept=".xlsx" class="form-input" style="padding-top:8px;">
        </div>
        <div class="modal-footer">
          <button class="btn btn-outline" @click="showImportModal = false">取消</button>
          <button class="btn btn-primary" @click="submitImportTexts">上传</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, inject } from 'vue'
import { api } from '@/utils/api'

const toast = inject('toast')
const teams = ref([])
const loading = ref(true)

const showCreateModal = ref(false)
const form = ref({ team_name: '', invite_code: '', region: '', dialect: '', packet_size: 10 })

const showImportModal = ref(false)
const activeTeam = ref(null)
const fileInput = ref(null)

const loadTeams = async () => {
  loading.value = true
  try {
    const data = await api('/api/admin/teams')
    teams.value = data.list || []
  } catch (e) {
    toast(e.message, 'error')
  } finally {
    loading.value = false
  }
}

onMounted(() => { loadTeams() })

const deleteTeam = async (id) => {
  if (!confirm('确定要删除该团队吗？此操作不可恢复！')) return
  try {
    await api('/api/admin/delete_team?team_id=' + id, 'DELETE')
    toast('删除成功')
    loadTeams()
  } catch (e) { toast(e.message, 'error') }
}

const submitCreateTeam = async () => {
  try {
    await api('/api/admin/create_team', 'POST', form.value)
    showCreateModal.value = false
    toast('创建成功')
    loadTeams()
  } catch (e) { toast(e.message, 'error') }
}

const openImportModal = (team) => {
  activeTeam.value = team
  showImportModal.value = true
}

const submitImportTexts = async () => {
  const file = fileInput.value?.files[0]
  if (!file) { toast('请选择文件', 'error'); return }
  
  const fd = new FormData()
  fd.append('file', file)
  fd.append('team_id', activeTeam.value._id)
  
  try {
    const res = await api('/api/admin/import_texts', 'POST', fd)
    showImportModal.value = false
    toast(res.message)
    loadTeams()
  } catch (e) { toast(e.message, 'error') }
}
</script>

<style scoped>
.section-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px; }
.section-title { font-size: 20px; font-weight: 700; }
.modal-overlay {
  position: fixed; inset: 0; z-index: 1000;
  background: rgba(0,0,0,0.6); backdrop-filter: blur(4px);
  display: flex; align-items: center; justify-content: center;
}
.modal {
  background: var(--card); border: 1px solid var(--border-solid);
  border-radius: var(--radius-lg); padding: 28px; width: 460px;
}
.modal-title { font-size: 18px; font-weight: 700; margin-bottom: 16px; }
.form-group { margin-bottom: 14px; }
.form-label { font-size: 12px; color: var(--text-dim); margin-bottom: 4px; display: block; }
.form-input {
  width: 100%; height: 40px; padding: 0 12px;
  background: var(--bg); border: 1px solid var(--border-solid);
  border-radius: var(--radius-sm); color: var(--text);
}
.form-input:focus { outline: none; border-color: var(--primary); }
.modal-footer { display: flex; gap: 10px; justify-content: flex-end; margin-top: 20px; }
</style>
