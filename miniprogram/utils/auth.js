// utils/auth.js — 登录鉴权工具

/**
 * 静默登录：wx.login → 后端换 Token
 * @returns {Promise<string>} token
 */
function silentLogin() {
  return new Promise((resolve, reject) => {
    wx.login({
      success(loginRes) {
        if (!loginRes.code) {
          reject(new Error('wx.login 获取 code 失败'))
          return
        }
        console.log('[Auth] 获取 code:', loginRes.code)

        const app = getApp()
        const baseUrl = (app && app.globalData && app.globalData.BASE_URL) || 'http://localhost:5000'

        wx.request({
          url: `${baseUrl}/api/auth/login`,
          method: 'POST',
          data: { code: loginRes.code },
          header: { 'Content-Type': 'application/json' },
          success(res) {
            if (res.statusCode === 200 && res.data && res.data.token) {
              const token = res.data.token
              wx.setStorageSync('token', token)
              if (res.data.phone) wx.setStorageSync('phone', res.data.phone)
              if (res.data.nickname) wx.setStorageSync('nickName', res.data.nickname)
              
              if (app && app.globalData) {
                app.globalData.token = token
                app.globalData.isLoggedIn = true
                app.globalData.phone = res.data.phone || ''
              }
              console.log('[Auth] 登录成功，Token 已缓存')
              resolve(token)
            } else {
              reject(new Error(res.data.message || '登录接口返回异常'))
            }
          },
          fail(err) {
            reject(err)
          }
        })
      },
      fail(err) {
        reject(err)
      }
    })
  })
}

/**
 * 确保已登录（如没有 Token 则重新静默登录）
 * @returns {Promise<string>} token
 */
async function ensureLogin() {
  const app = getApp()
  const token = app && app.getToken ? app.getToken() : wx.getStorageSync('token')
  if (token) return token
  return await silentLogin()
}

module.exports = {
  silentLogin,
  ensureLogin
}
