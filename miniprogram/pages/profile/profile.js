/* pages/profile/profile.js */
var requestFn = require('../../utils/request').request
var app = getApp()

Page({
  data: {
    isLoggedIn: false,
    avatarUrl: '',
    nickName: '',
    phone: '',
    gender: '',
    genderArray: ['男', '女'],
    area: '',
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
        nickName: wx.getStorageSync('nickName') || '',
        phone: wx.getStorageSync('phone') || '',
        gender: wx.getStorageSync('gender') || '',
        area: wx.getStorageSync('area') || ''
      })
    } else {
      var token = wx.getStorageSync('token')
      if (token) {
        this.setData({
          isLoggedIn: true,
          avatarUrl: wx.getStorageSync('avatarUrl') || '',
          nickName: wx.getStorageSync('nickName') || '',
          phone: wx.getStorageSync('phone') || '',
          gender: wx.getStorageSync('gender') || '',
          area: wx.getStorageSync('area') || ''
        })
        if (appInst) {
          appInst.globalData.isLoggedIn = true
          appInst.globalData.phone = wx.getStorageSync('phone') || ''
        }
      } else {
        this.setData({ isLoggedIn: false, phone: '', gender: '', area: '' })
      }
    }
  },

  onGenderChange: function(e) {
    if (!this.data.isLoggedIn) {
      wx.showToast({ title: '请先登录', icon: 'none' })
      return
    }
    const idx = e.detail.value
    const selectedGender = this.data.genderArray[idx]
    this.setData({ gender: selectedGender })
    this._requestUpdateInfo({ gender: selectedGender })
  },

  onRegionChange: function(e) {
    if (!this.data.isLoggedIn) {
      wx.showToast({ title: '请先登录', icon: 'none' })
      return
    }
    const regionStr = e.detail.value.join('')
    this.setData({ area: regionStr })
    this._requestUpdateInfo({ area: regionStr })
  },

  _requestUpdateInfo: function(params) {
    requestFn({
      url: '/api/auth/update_info',
      method: 'POST',
      data: params,
      success: function(res) {
        if (res.code === 200) {
          wx.showToast({ title: '已保存', icon: 'success' })
          if (res.user.gender) wx.setStorageSync('gender', res.user.gender)
          if (res.user.area) wx.setStorageSync('area', res.user.area)
        } else {
          wx.showToast({ title: res.message || '保存失败', icon: 'none' })
        }
      },
      fail: function() {
        wx.showToast({ title: '网络错误', icon: 'none' })
      }
    })
  },

  onGetPhoneNumber: function(e) {
    var self = this
    if (e.detail.errMsg === "getPhoneNumber:ok") {
      this._requestUpdatePhone(e.detail.code)
    } else if (e.detail.errMsg && e.detail.errMsg.indexOf('no permission') > -1) {
      wx.showModal({
        title: '开发环境提示',
        content: '当前环境无获取手机号权限，是否使用测试账号(13800000000)模拟登录？',
        success: function(res) {
          if (res.confirm) {
            self._requestUpdatePhone('MOCK_DEV_CODE')
          }
        }
      })
    } else {
      console.error('[Profile] onGetPhoneNumber fail:', e.detail.errMsg)
      wx.showToast({ title: '您取消了授权', icon: 'none' })
    }
  },

  _requestUpdatePhone: function(code) {
    var self = this
    wx.showLoading({ title: '加载中...' })
    requestFn({
      url: '/api/auth/update_phone',
      method: 'POST',
      data: { phoneCode: code }
    }).then(function(res) {
      wx.hideLoading()
      if (res.code === 200 && res.phone) {
        self.setData({ phone: res.phone })
        wx.setStorageSync('phone', res.phone)
        var appInst = getApp()
        if (appInst && appInst.globalData) appInst.globalData.phone = res.phone
        wx.showToast({ title: '授权成功', icon: 'success' })
      } else {
        wx.showToast({ title: res.message || '获取失败', icon: 'none' })
      }
    }).catch(function(err) {
      wx.hideLoading()
      wx.showToast({ title: '授权请求失败', icon: 'none' })
    })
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
