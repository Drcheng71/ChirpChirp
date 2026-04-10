// pages/history/history.js — 我的录音（团队 + 个人）
var requestFn = require('../../utils/request').request

var app = getApp()

Page({
  data: {
    tab: 'team',     // 'team' | 'personal'
    list: [],
    total: 0,
    page: 1,
    pageSize: 20,
    loading: false,
    noMore: false,
    playingId: null
  },

  onShow: function() {
    this.setData({ page: 1, noMore: false, list: [] })
    this._loadList()
  },

  onPullDownRefresh: function() {
    var self = this
    this.setData({ page: 1, noMore: false, list: [] })
    this._loadList().then(function() {
      wx.stopPullDownRefresh()
    })
  },

  onReachBottom: function() {
    if (this.data.noMore || this.data.loading) return
    this.setData({ page: this.data.page + 1 })
    this._loadList()
  },

  // ====== Tab 切换 ======
  onSwitchTab: function(e) {
    var tab = e.currentTarget.dataset.tab
    if (tab === this.data.tab) return
    this.setData({ tab: tab, page: 1, noMore: false, list: [], total: 0 })
    this._loadList()
  },

  // ====== 数据加载 ======
  _loadList: function() {
    if (this.data.loading) return Promise.resolve()
    this.setData({ loading: true })

    var self = this
    var isTeam = self.data.tab === 'team'
    var url = isTeam ? '/api/team/my_audios' : '/api/audio/list'

    return requestFn({
      url: url,
      method: 'GET',
      data: {
        page: self.data.page,
        pageSize: self.data.pageSize
      }
    }).then(function(res) {
      var rawList = res.list || []
      var baseUrl = (app && app.globalData && app.globalData.BASE_URL) || 'http://localhost:5000'

      var newItems = rawList.map(function(item) {
        if (isTeam) {
          return {
            _id: item._id,
            audio_id: item.audio_id || '',
            text: item.text || '',
            text_index: item.text_index || 0,
            team_name: item.team_name || '',
            dialect: item.dialect || '',
            audit_status: item.audit_status || 'pending',
            audit_comment: item.audit_comment || '',
            statusLabel: self._auditLabel(item.audit_status),
            duration: item.duration || 0,
            durationText: self._formatMs(item.duration || 0),
            file_size: item.file_size || 0,
            fileSizeText: self._formatSize(item.file_size || 0),
            recordTimeText: self._formatDate(item.record_time),
            fileUrl: baseUrl + '/uploads/' + (item.filename || '')
          }
        } else {
          return {
            _id: item._id,
            originalName: item.originalName || '录音文件',
            status: item.status || 'pending',
            statusLabel: self._statusLabel(item.status),
            duration: item.duration || 0,
            durationText: self._formatMs(item.duration || 0),
            fileSize: item.fileSize || 0,
            fileSizeText: self._formatSize(item.fileSize || 0),
            createdAtText: self._formatDate(item.createdAt),
            fileUrl: baseUrl + '/uploads/' + (item.filename || '')
          }
        }
      })

      var list = self.data.page === 1 ? newItems : self.data.list.concat(newItems)

      self.setData({
        list: list,
        total: res.total || list.length,
        loading: false,
        noMore: newItems.length < self.data.pageSize
      })
    }).catch(function(err) {
      console.error('[History] 加载失败:', err)
      self.setData({ loading: false })
      wx.showToast({ title: '加载失败', icon: 'none' })
    })
  },

  // ====== 播放 ======
  onPlay: function(e) {
    var id = e.currentTarget.dataset.id
    var url = e.currentTarget.dataset.url
    if (!url) {
      wx.showToast({ title: '播放地址无效', icon: 'none' })
      return
    }

    if (this.data.playingId === id) {
      if (this.audioCtx) this.audioCtx.stop()
      this.setData({ playingId: null })
      return
    }

    var self = this
    if (!this.audioCtx) {
      this.audioCtx = wx.createInnerAudioContext()
      this.audioCtx.onEnded(function() {
        self.setData({ playingId: null })
      })
      this.audioCtx.onError(function(err) {
        console.error('[History] 播放错误:', err)
        self.setData({ playingId: null })
        wx.showToast({ title: '播放失败', icon: 'none' })
      })
    }

    this.audioCtx.stop()
    this.audioCtx.src = url
    this.audioCtx.play()
    this.setData({ playingId: id })
  },

  // ====== 删除（仅个人录音） ======
  onDelete: function(e) {
    var id = e.currentTarget.dataset.id
    var self = this
    wx.showModal({
      title: '确认删除',
      content: '删除后无法恢复，确定要删除吗？',
      confirmColor: '#ef4444',
      success: function(res) {
        if (!res.confirm) return
        requestFn({
          url: '/api/audio/' + id,
          method: 'DELETE'
        }).then(function() {
          var list = self.data.list.filter(function(item) { return item._id !== id })
          self.setData({
            list: list,
            total: Math.max(0, self.data.total - 1)
          })
          wx.showToast({ title: '已删除', icon: 'success' })
        }).catch(function(err) {
          console.error('[History] 删除失败:', err)
          wx.showToast({ title: '删除失败', icon: 'none' })
        })
      }
    })
  },

  // ====== 工具函数 ======
  _formatMs: function(ms) {
    var totalSec = Math.floor(ms / 1000)
    if (totalSec < 1) return '0s'
    var m = Math.floor(totalSec / 60)
    var s = totalSec % 60
    if (m > 0) return m + 'm' + (s > 0 ? s + 's' : '')
    return s + 's'
  },

  _formatSize: function(bytes) {
    if (!bytes || bytes <= 0) return ''
    if (bytes < 1024) return bytes + ' B'
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB'
    return (bytes / (1024 * 1024)).toFixed(1) + ' MB'
  },

  _formatDate: function(dateStr) {
    if (!dateStr) return ''
    var d = new Date(dateStr)
    var mm = (d.getMonth() + 1).toString()
    var dd = d.getDate().toString()
    var hh = d.getHours().toString()
    var mi = d.getMinutes().toString()
    if (mm.length < 2) mm = '0' + mm
    if (dd.length < 2) dd = '0' + dd
    if (hh.length < 2) hh = '0' + hh
    if (mi.length < 2) mi = '0' + mi
    return mm + '-' + dd + ' ' + hh + ':' + mi
  },

  _auditLabel: function(s) {
    var m = { pending: '待审核', pass: '已通过', rejected: '已打回', re_record: '需重录' }
    return m[s] || s || '待审核'
  },

  _statusLabel: function(s) {
    var m = { pending: '待审核', approved: '已通过', rejected: '已拒绝' }
    return m[s] || s || '待审核'
  }
})
