// app.js
const { silentLogin } = require('./utils/auth')

App({
  globalData: {
    userInfo: null,
    token: null,
    isLoggedIn: false,
    // 后端服务器地址 — 部署时替换为实际地址 (真机调试请保持使用电脑本地IPv4)
    BASE_URL: 'http://192.168.0.9:5000'
  },

  onLaunch() {
    this.doLogin()
  },

  async doLogin() {
    try {
      const token = wx.getStorageSync('token')
      if (token) {
        this.globalData.token = token
        this.globalData.isLoggedIn = true
        console.log('[App] 使用缓存 Token 登录')
        return
      }
      console.log('[App] 未找到本地缓存的 Token，等待用户手动登录')
    } catch (err) {
      console.error('[App] 读取本地缓存失败:', err)
    }
  },

  /**
   * 获取当前有效 Token
   * @returns {string|null}
   */
  getToken() {
    return this.globalData.token || wx.getStorageSync('token') || null
  }
})
