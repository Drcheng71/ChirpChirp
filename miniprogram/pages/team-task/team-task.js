// pages/team-task/team-task.js — 团队任务入口（多步流程）
var request = require('../../utils/request').request

Page({
  data: {
    // 步骤: 'dialect' → 'verify' → 'ready'
    step: 'dialect',

    // Step 1: 方言选择
    dialectList: [],
    loadingDialects: false,
    selectedDialect: '',

    // Step 2: 验证信息
    inputTeamName: '',
    inputInviteCode: '',
    joining: false,

    // Step 3: 已验证
    savedTeamName: '',
    savedInviteCode: '',
    savedTeamId: '',
    savedPacketSize: 10,
    currentRecordingPacket: null
  },

  onShow: function() {
    // 每次显示页面时，重新检查本地缓存和状态
    this._checkSavedCredentials()
  },

  // ====== 检查本地缓存的团队信息 ======
  _checkSavedCredentials: function() {
    var savedTeam = wx.getStorageSync('team_credentials')
    if (savedTeam && savedTeam.team_name && savedTeam.invite_code) {
      this.setData({
        savedTeamName: savedTeam.team_name,
        savedInviteCode: savedTeam.invite_code,
        savedTeamId: savedTeam.team_id || '',
        savedPacketSize: savedTeam.packet_size || 10,
        selectedDialect: savedTeam.dialect || ''
      })
      // 直接加载方言列表，进入方言选择步骤
      this._loadDialects()
    } else {
      // 没有缓存，从方言选择开始
      this._loadDialects()
    }
  },

  // ====== Step 1: 加载方言列表 ======
  _loadDialects: function() {
    var self = this
    self.setData({ loadingDialects: true })
    request({
      url: '/api/team/dialects',
      method: 'GET'
    }).then(function(res) {
      self.setData({
        dialectList: res.list || [],
        loadingDialects: false,
        step: 'dialect'
      })
    }).catch(function(err) {
      console.error('[TeamTask] 加载方言失败', err)
      self.setData({ loadingDialects: false })
      wx.showToast({ title: '加载失败', icon: 'none' })
    })
  },

  onSelectDialect: function(e) {
    var dialect = e.currentTarget.dataset.dialect
    var savedTeam = wx.getStorageSync('team_credentials')

    this.setData({ selectedDialect: dialect })

    if (savedTeam && savedTeam.team_name && savedTeam.invite_code && savedTeam.dialect === dialect) {
      // 已验证过此方言的团队，直接进入 ready
      this.setData({
        step: 'ready',
        savedTeamName: savedTeam.team_name,
        savedInviteCode: savedTeam.invite_code,
        savedTeamId: savedTeam.team_id || '',
        savedPacketSize: savedTeam.packet_size || 10
      })
      this._checkCurrentPacket()
    } else {
      // 需要验证
      this.setData({
        step: 'verify',
        inputTeamName: '',
        inputInviteCode: ''
      })
    }
  },

  // ====== Step 2: 输入验证 ======
  onInputTeamName: function(e) {
    this.setData({ inputTeamName: e.detail.value })
  },

  onInputInviteCode: function(e) {
    this.setData({ inputInviteCode: e.detail.value })
  },

  onBackToDialect: function() {
    this.setData({ step: 'dialect' })
  },

  onVerifyAndJoin: function() {
    var teamName = this.data.inputTeamName.trim()
    var inviteCode = this.data.inputInviteCode.trim().toUpperCase()

    if (!teamName) {
      return wx.showToast({ title: '请输入团队名称', icon: 'none' })
    }
    if (!inviteCode) {
      return wx.showToast({ title: '请输入邀请码', icon: 'none' })
    }

    var self = this
    self.setData({ joining: true })

    request({
      url: '/api/team/join',
      method: 'POST',
      data: {
        invite_code: inviteCode,
        team_name: teamName
      }
    }).then(function(res) {
      // 验证成功，保存到本地
      var teamInfo = res.team || {}
      var credentials = {
        team_name: teamName,
        invite_code: inviteCode,
        team_id: teamInfo._id || '',
        dialect: self.data.selectedDialect,
        packet_size: teamInfo.packet_size || 10
      }
      wx.setStorageSync('team_credentials', credentials)

      self.setData({
        joining: false,
        savedTeamName: teamName,
        savedInviteCode: inviteCode,
        savedTeamId: teamInfo._id || '',
        savedPacketSize: teamInfo.packet_size || 10
      })

      // 直接跳转到录制页
      var packet = res.packet || {}
      wx.navigateTo({
        url: '/pages/team-record/team-record?packet_id=' + packet._id
          + '&team_name=' + encodeURIComponent(teamName)
          + '&packet_size=' + (teamInfo.packet_size || 10)
      })
    }).catch(function(err) {
      self.setData({ joining: false })
      console.error('[TeamTask] 验证失败', err)
      wx.showToast({ title: err.message || '验证失败', icon: 'none' })
    })
  },

  // ====== Step 3: 领取任务包 ======
  _checkCurrentPacket: function() {
    var self = this
    request({
      url: '/api/team/my_packets',
      method: 'GET'
    }).then(function(res) {
      var list = res.list || []
      // 找到该团队的进行中 packet
      var recording = null
      for (var i = 0; i < list.length; i++) {
        if (list[i].team && list[i].team._id === self.data.savedTeamId && list[i].status === 'recording') {
          recording = list[i]
          break
        }
      }
      self.setData({ currentRecordingPacket: recording })
    }).catch(function(err) {
      console.warn('[TeamTask] 加载记录失败', err)
    })
  },

  onClaimPacket: function() {
    var self = this
    self.setData({ joining: true })

    request({
      url: '/api/team/join',
      method: 'POST',
      data: {
        invite_code: self.data.savedInviteCode,
        team_name: self.data.savedTeamName
      }
    }).then(function(res) {
      self.setData({ joining: false })

      var packet = res.packet || {}
      wx.navigateTo({
        url: '/pages/team-record/team-record?packet_id=' + packet._id
          + '&team_name=' + encodeURIComponent(self.data.savedTeamName)
          + '&packet_size=' + (self.data.savedPacketSize || 10)
      })
    }).catch(function(err) {
      self.setData({ joining: false })
      console.error('[TeamTask] 领取失败', err)
      wx.showToast({ title: err.message || '领取失败', icon: 'none' })
    })
  },

  onResumeRecording: function() {
    var pkt = this.data.currentRecordingPacket
    if (!pkt) return

    wx.navigateTo({
      url: '/pages/team-record/team-record?packet_id=' + pkt._id
        + '&team_name=' + encodeURIComponent(this.data.savedTeamName)
        + '&packet_size=' + (this.data.savedPacketSize || 10)
    })
  },

  onChangeTeam: function() {
    wx.removeStorageSync('team_credentials')
    this.setData({
      step: 'dialect',
      savedTeamName: '',
      savedInviteCode: '',
      savedTeamId: '',
      selectedDialect: '',
      currentRecordingPacket: null
    })
  }
})
