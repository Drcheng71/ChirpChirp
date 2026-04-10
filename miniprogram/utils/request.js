// utils/request.js — 统一网络请求封装

const { silentLogin } = require('./auth')

/**
 * 获取基础 URL 和 Token（延迟获取 App 实例）
 */
function _getAppInfo() {
  const app = getApp()
  const baseUrl = (app && app.globalData && app.globalData.BASE_URL) || 'http://localhost:5000'
  const token = (app && app.getToken) ? app.getToken() : wx.getStorageSync('token')
  return { app, baseUrl, token }
}

/**
 * 封装 wx.request，自动携带 Token，401 时自动重试
 * @param {Object} options
 * @param {string} options.url   - 相对路径，如 '/api/audio/list'
 * @param {string} options.method - 'GET' | 'POST' | 'DELETE' 等
 * @param {Object} options.data   - 请求体
 * @returns {Promise<Object>}
 */
function request(options, _isRetry = false) {
  return new Promise((resolve, reject) => {
    const { baseUrl, token } = _getAppInfo()
    const header = {
      'Content-Type': 'application/json',
      ...(options.header || {})
    }
    if (token) {
      header['Authorization'] = `Bearer ${token}`
    }

    wx.request({
      url: `${baseUrl}${options.url}`,
      method: options.method || 'GET',
      data: options.data || {},
      header,
      success(res) {
        if (res.statusCode === 401) {
          console.warn('[Request] 401 - Token 失效，需要重新登录')
          // 清除缓存并重置状态
          wx.removeStorageSync('token')
          const app = getApp()
          if (app) {
            app.globalData.token = null
            app.globalData.isLoggedIn = false
          }
          
          // 如果还没有重试过，则尝试静默登录后重试
          if (!_isRetry) {
            console.log('[Request] 尝试自动重新静默登录...')
            silentLogin()
              .then(() => {
                console.log('[Request] 自动登录成功，重试原请求')
                // 递归调用自身，传入 _isRetry = true 避免死循环
                resolve(request(options, true))
              })
              .catch(err => {
                reject(new Error('自动重登失败，请退出重试'))
              })
            return
          }

          reject(new Error('未登录或登录已失效，请重新登录'))
          return
        }

        if (res.statusCode >= 200 && res.statusCode < 300) {
          resolve(res.data)
        } else {
          reject(new Error(res.data.message || `请求失败 ${res.statusCode}`))
        }
      },
      fail(err) {
        reject(err)
      }
    })
  })
}

/**
 * 上传文件，自动携带 Token
 * @param {string} filePath  - 小程序临时文件路径
 * @param {Object} formData  - 额外表单字段
 * @param {Function} onProgress - 上传进度回调 (percent)
 * @returns {Promise<Object>}
 */
function uploadFile(filePath, formData = {}, onProgress, _isRetry = false) {
  return new Promise((resolve, reject) => {
    const { baseUrl, token } = _getAppInfo()
    const uploadTask = wx.uploadFile({
      url: `${baseUrl}/api/audio/upload`,
      filePath,
      name: 'file',
      formData,
      header: {
        'Authorization': `Bearer ${token}`
      },
      success(res) {
        if (res.statusCode === 401) {
          console.warn('[Request:Upload] 401 - Token 失效，需要重新登录')
          wx.removeStorageSync('token')
          const app = getApp()
          if (app) {
            app.globalData.token = null
            app.globalData.isLoggedIn = false
          }
          if (!_isRetry) {
            console.log('[Request:Upload] 尝试自动重新静默登录...')
            silentLogin()
              .then(() => {
                console.log('[Request:Upload] 自动登录成功，重试原请求')
                resolve(uploadFile(filePath, formData, onProgress, true))
              })
              .catch(err => {
                reject(new Error('自动重登失败，请退出重试'))
              })
            return
          }
          reject(new Error('未登录或登录已失效，请重新登录'))
          return
        }

        if (res.statusCode === 200 || res.statusCode === 201) {
          try {
            const data = JSON.parse(res.data)
            resolve(data)
          } catch (e) {
            resolve(res.data)
          }
        } else {
          reject(new Error(`上传失败 ${res.statusCode}`))
        }
      },
      fail(err) {
        reject(err)
      }
    })

    if (onProgress && uploadTask) {
      uploadTask.onProgressUpdate((res) => {
        onProgress(res.progress)
      })
    }
  })
}

module.exports = {
  request,
  uploadFile
}
