/* pages/profile/profile.js */
var requestFn = require('../../utils/request').request
var app = getApp()

Page({
  data: {
    isLoggedIn: false,
    avatarUrl: '',
    nickName: '',
    totalRecordings: 0,
    passedCount: 0,
    pendingCount: 0
  },

  onShow: function() {
    this._checkLoginState()
    this._loadStats()
  },

  _checkLoginState: function() {
    var appInst = getApp()
    if (appInst && appInst.globalData.isLoggedIn) {
      this.setData({
        isLoggedIn: true,
        avatarUrl: wx.getStorageSync('avatarUrl') || '',
        nickName: wx.getStorageSync('nickName') || ''
      })
    } else {
      var token = wx.getStorageSync('token')
      if (token) {
        this.setData({
          isLoggedIn: true,
          avatarUrl: wx.getStorageSync('avatarUrl') || '',
          nickName: wx.getStorageSync('nickName') || ''
        })
        if (appInst) appInst.globalData.isLoggedIn = true
      } else {
        this.setData({ isLoggedIn: false })
      }
    }
  },

  _loadStats: function() {
    var self = this
    // 加载团队录音统计
    requestFn({
      url: '/api/team/my_audios',
      method: 'GET',
      data: { page: 1, pageSize: 1 }
    }).then(function(res) {
      var total = res.total || 0
      self.setData({ totalRecordings: total })

      // 如果有数据，加载全部获取分组统计
      if (total > 0) {
        return requestFn({
          url: '/api/team/my_audios',
          method: 'GET',
          data: { page: 1, pageSize: 999 }
        })
      }
    }).then(function(res) {
      if (!res) return
      var list = res.list || []
      var passed = 0
      var pending = 0
      for (var i = 0; i < list.length; i++) {
        if (list[i].audit_status === 'pass') passed++
        else if (list[i].audit_status === 'pending') pending++
      }
      self.setData({
        totalRecordings: list.length,
        passedCount: passed,
        pendingCount: pending
      })
    }).catch(function(err) {
      console.warn('[Profile] 加载统计失败', err)
    })
  },

  // ====== 导航 ======
  onGoMyRecordings: function() {
    wx.switchTab({ url: '/pages/history/history' })
  },

  // ====== 头像和昵称 ======
  onChooseAvatar: function(e) {
    var avatarUrl = e.detail.avatarUrl
    console.log('[Profile] 获取头像:', avatarUrl)
    this.setData({ avatarUrl: avatarUrl })
  },

  onNicknameBlur: function(e) {
    var value = e.detail.value
    console.log('[Profile] 获取昵称:', value)
    this.setData({ nickName: value })
  },

  onSaveProfile: function() {
    if (!this.data.avatarUrl) {
      wx.showToast({ title: '请选择头像', icon: 'none' })
      return
    }
    if (!this.data.nickName) {
      wx.showToast({ title: '请输入昵称', icon: 'none' })
      return
    }

    var self = this
    wx.showLoading({ title: '保存中...' })

    requestFn({
      url: '/api/auth/update_profile',
      method: 'POST',
      data: {
        nickname: self.data.nickName,
        avatarUrl: self.data.avatarUrl
      }
    }).then(function() {
      wx.setStorageSync('avatarUrl', self.data.avatarUrl)
      wx.setStorageSync('nickName', self.data.nickName)
      wx.hideLoading()
      wx.showToast({ title: '保存成功', icon: 'success' })
    }).catch(function(err) {
      wx.hideLoading()
      console.error('[Profile] 保存失败', err)
      wx.showToast({ title: '保存记录失败', icon: 'none' })
    })
  }
})
