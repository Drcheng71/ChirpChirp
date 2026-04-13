<template>
  <div class="section">
    <div class="filter-bar">
      <select v-model="filterTeam" class="form-select" @change="resetAndLoadAudit">
        <option value="">-- 所有团队 --</option>
        <option v-for="t in teams" :key="t._id" :value="t._id">{{ t.team_name }}</option>
      </select>
      <select v-model="filterStatus" class="form-select" @change="resetAndLoadAudit">
        <option value="pending">待审核</option>
        <option value="pass">已通过/完成</option>
        <option value="rejected">已打回</option>
        <option value="">全部状态</option>
      </select>
      <input type="text" v-model="filterPhone" class="form-input" placeholder="手机号搜索" @keyup.enter="resetAndLoadAudit" style="width: 150px;">
      <input type="date" v-model="filterDate" class="form-input" @change="resetAndLoadAudit">
      <button class="btn btn-primary" @click="resetAndLoadAudit">🔍 搜索</button>
      <button class="btn btn-outline" style="margin-left: auto;" @click="exportData">📦 导出ZIP</button>
    </div>

    <div class="tbl-wrap">
      <table>
        <thead>
            <th style="width:35%">文本内容</th>
            <th>录音人</th>
            <th>手机号</th>
            <th>起止时间</th>
            <th>所属团队</th>
            <th>录音时长</th>
            <th>状态</th>
            <th>操作</th>
        </thead>
        <tbody v-if="loading"><tr><td colspan="6" style="text-align:center;padding:40px;">加载中...</td></tr></tbody>
        <tbody v-else-if="!list.length"><tr><td colspan="6" style="text-align:center;padding:40px;color:var(--text-muted)">暂无数据</td></tr></tbody>
        <tbody v-else>
          <tr v-for="a in list" :key="a._id">
            <td :title="a.text">{{ a.text || '-' }}</td>
            <td>{{ a.nickname || a.openid?.slice(0,8) || '-' }}</td>
            <td>{{ a.phone || '-' }}</td>
            <td style="font-family: monospace">{{ a.clip_start ? (a.clip_start + ' - ' + a.clip_end) : '-' }}</td>
            <td>{{ a.team_name }}</td>
            <td>{{ formatDur(a.duration) }}</td>
            <td><span :class="'badge badge-' + a.audit_status">{{ statusLabel(a.audit_status) }}</span></td>
            <td>
              <div class="btn-group">
                <button v-if="a.filename"
                        class="btn btn-sm"
                        :class="currentPlayUrl === getAudioUrl(a.filename) ? 'btn-primary' : 'btn-outline'"
                        @click="playAudio(getAudioUrl(a.filename))">
                  {{ currentPlayUrl === getAudioUrl(a.filename) ? '⏹' : '▶' }}
                </button>
                <span v-else style="color:var(--text-muted)">无文件</span>
                
                <template v-if="a.audit_status === 'pending'">
                  <button class="btn btn-success btn-sm" @click="auditAction(a._id, 'pass')">通过</button>
                  <button class="btn btn-danger btn-sm" @click="openRejectModal(a._id)">打回</button>
                </template>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- Pagination Controls -->
    <div class="pagination" v-if="totalPages > 1 && !loading">
      <button class="btn btn-outline btn-sm" :disabled="currentPage === 1" @click="changePage(currentPage - 1)">上一页</button>
      <span class="page-info">{{ currentPage }} / {{ totalPages }}</span>
      <button class="btn btn-outline btn-sm" :disabled="currentPage === totalPages" @click="changePage(currentPage + 1)">下一页</button>
      <span class="page-total">共 {{ totalItems }} 条</span>
    </div>

    <!-- Reject Modal -->
    <div v-if="showRejectModal" class="modal-overlay" @click.self="showRejectModal = false">
      <div class="modal">
        <div class="modal-title">打回音频</div>
        <div class="form-group">
          <label class="form-label">操作</label>
          <select v-model="rejectForm.action" class="form-input">
            <option value="rejected">打回</option>
            <option value="re_record">要求重录</option>
          </select>
        </div>
        <div class="form-group">
          <label class="form-label">打回原因</label>
          <input v-model="rejectForm.comment" class="form-input" placeholder="如：杂音太大，请重录">
        </div>
        <div class="modal-footer">
          <button class="btn btn-outline" @click="showRejectModal = false">取消</button>
          <button class="btn btn-danger" @click="submitReject">提交处理</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, inject, onUnmounted } from 'vue'
import { api } from '@/utils/api'

const toast = inject('toast')
const teams = ref([])
const list = ref([])
const filterTeam = ref('')
const filterStatus = ref('pending')
const filterPhone = ref('')
const filterDate = ref('')
const loading = ref(true)

// Pagination
const currentPage = ref(1)
const pageSize = ref(20)
const totalItems = ref(0)
const totalPages = ref(1)

// Audio Player
const audioObj = ref(null)
const currentPlayUrl = ref('')

onMounted(async () => {
  try {
    const data = await api('/api/admin/teams')
    teams.value = data.list || []
    await loadAudit()
  } catch (e) { toast(e.message, 'error') }
})

onUnmounted(() => {
  if (audioObj.value) {
    audioObj.value.pause()
  }
})

const formatDur = (val) => {
  if (!val) return '00:00'
  // 音频传入通常为毫秒 (如 4500ms)，如果是非常小的值则认为其可能已经是秒
  const totalSeconds = val > 500 ? Math.floor(val / 1000) : Math.floor(val)
  const m = Math.floor(totalSeconds / 60)
  const s = Math.floor(totalSeconds % 60)
  return `${m.toString().padStart(2,'0')}:${s.toString().padStart(2,'0')}`
}

const statusLabel = (s) => {
  const map = { pending: '待审核', pass: '已通过', rejected: '已弃用', re_record: '要求重录' }
  return map[s] || s
}

const resetAndLoadAudit = () => {
  currentPage.value = 1;
  loadAudit();
}

const changePage = (page) => {
  if (page < 1 || page > totalPages.value) return;
  currentPage.value = page;
  loadAudit();
}

const loadAudit = async () => {
  loading.value = true
  try {
    let qs = `?audit_status=${filterStatus.value}&page=${currentPage.value}&pageSize=${pageSize.value}`
    if (filterTeam.value) qs += `&team_id=${filterTeam.value}`
    if (filterPhone.value) qs += `&phone=${filterPhone.value.trim()}`
    if (filterDate.value) qs += `&date=${filterDate.value}`
    const data = await api('/api/admin/audit_list' + qs)
    list.value = data.list || []
    totalItems.value = data.total || 0
    totalPages.value = Math.ceil(totalItems.value / pageSize.value) || 1
  } catch (e) {
    toast(e.message, 'error')
  } finally {
    loading.value = false
  }
}

const exportData = () => {
  let qs = `?audit_status=${filterStatus.value}`
  if (filterTeam.value) qs += `&team_id=${filterTeam.value}`
  if (filterPhone.value) qs += `&phone=${filterPhone.value.trim()}`
  if (filterDate.value) qs += `&date=${filterDate.value}`
  
  toast('开始生成导出文件，请稍候...', 'info')
  const baseUrl = localStorage.getItem('SERVER_URL') || 'http://127.0.0.1:5000'
  const token = localStorage.getItem('admin_token') || ''
  
  // Use fetch to handle download with auth
  fetch(`${baseUrl}/api/admin/export_audit${qs}`, {
    method: 'GET',
    headers: { 'Authorization': `Bearer ${token}` }
  })
  .then(res => {
    if (!res.ok) {
      if (res.status === 404) throw new Error('没有符合条件的数据可导出')
      throw new Error('导出失败')
    }
    return res.blob()
  })
  .then(blob => {
    const url = window.URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.style.display = 'none'
    a.href = url
    a.download = `export_${Date.now()}.zip`
    document.body.appendChild(a)
    a.click()
    window.URL.revokeObjectURL(url)
    toast('导出完成', 'success')
  })
  .catch(err => {
    toast(err.message || '导出发生了错误', 'error')
  })
}

const getAudioUrl = (filename) => {
  return filename ? '/uploads/' + filename : ''
}

const playAudio = (url) => {
  if (!url) { toast('音频文件不存在', 'error'); return }

  // Stop currently playing
  if (audioObj.value) {
    audioObj.value.pause()
    if (currentPlayUrl.value === url) {
      currentPlayUrl.value = ''
      audioObj.value = null
      return
    }
  }

  currentPlayUrl.value = url
  audioObj.value = new Audio(url)
  audioObj.value.play().catch(e => {
    console.error('播放失败', e)
    toast('播放失败', 'error')
    currentPlayUrl.value = ''
    audioObj.value = null
  })

  audioObj.value.onended = () => {
    currentPlayUrl.value = ''
    audioObj.value = null
  }
}

const auditAction = async (id, status) => {
  try {
    await api('/api/admin/audit_audio', 'POST', { record_id: id, status })
    toast('操作成功')
    loadAudit()
  } catch (e) { toast(e.message, 'error') }
}

const showRejectModal = ref(false)
const rejectForm = ref({ record_id: '', action: 'rejected', comment: '' })

const openRejectModal = (id) => {
  rejectForm.value = { record_id: id, action: 'rejected', comment: '' }
  showRejectModal.value = true
}

const submitReject = async () => {
  if (!rejectForm.value.comment.trim()) { toast('必须填写打回原因', 'error'); return }
  try {
    await api('/api/admin/audit_audio', 'POST', { 
      record_id: rejectForm.value.record_id, 
      status: rejectForm.value.action, 
      comment: rejectForm.value.comment 
    })
    showRejectModal.value = false
    toast('操作成功')
    loadAudit()
  } catch (e) { toast(e.message, 'error') }
}
</script>

<style scoped>
.form-select, .form-input { height: 38px; padding: 0 12px; border-radius: var(--radius-sm); border: 1px solid var(--border-solid); background: var(--card); color: var(--text); }
.modal-overlay {
  position: fixed; inset: 0; z-index: 1000;
  background: rgba(0,0,0,0.6); backdrop-filter: blur(4px);
  display: flex; align-items: center; justify-content: center;
}
.modal {
  background: var(--card); border: 1px solid var(--border-solid);
  border-radius: var(--radius-lg); padding: 28px; width: 400px;
}
.modal-title { font-size: 18px; font-weight: 700; margin-bottom: 16px; }
.form-group { margin-bottom: 14px; }
.form-label { font-size: 12px; color: var(--text-dim); margin-bottom: 4px; display: block; }
.modal-footer { display: flex; gap: 10px; justify-content: flex-end; margin-top: 20px; }
.pagination { display: flex; align-items: center; justify-content: flex-end; gap: 12px; margin-top: 16px; font-size: 13px; color: var(--text-dim); }
.pagination .btn { min-width: 60px; }
.pagination .btn:disabled { opacity: 0.5; cursor: not-allowed; }
.page-info { font-weight: 600; color: var(--text); }
</style>
