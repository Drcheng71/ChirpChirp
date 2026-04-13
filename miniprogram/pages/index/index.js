// pages/index/index.js — 录音主页
const { ensureLogin } = require('../../utils/auth')
const { uploadFile } = require('../../utils/request')

const app = getApp()

Page({
  data: {
    isLoggedIn: false,
    policyChecked: false,
    showPermGuide: false,
    isRecording: false,
    isPaused: false,
    isUploading: false,
    uploadProgress: 0,
    uploadSuccess: false,
    isPlaying: false,
    duration: 0,          // 录音时长 (秒)
    formatDuration: '00:00',
    statusText: '准备就绪',
    lastRecordPath: '',
    lastRecordDuration: 0,
    lastRecordDurationText: ''
  },

  // ====== 页面生命周期 ======

  onLoad() {
    this._initRecorder()
    this._checkLoginState()
  },

  onUnload() {
    this._clearTimer()
    if (this.innerAudioCtx) {
      this.innerAudioCtx.destroy()
    }
  },

  onHide() {
    // 切后台时，如果正在录音则停止
    if (this.data.isRecording) {
      console.log('[Index] 页面隐藏，自动停止录音')
      this.recorderManager.stop()
    }
  },

  // ====== 隐私授权 ======

  _checkLoginState() {
    const app = getApp()
    if (app && app.globalData.isLoggedIn) {
      this.setData({ isLoggedIn: true })
    } else {
      const token = wx.getStorageSync('token')
      if (token) {
        this.setData({ isLoggedIn: true })
        if (app) app.globalData.isLoggedIn = true
      }
    }
  },

  onTogglePolicy() {
    this.setData({ policyChecked: !this.data.policyChecked })
  },

  onShowPolicy() {
    wx.showModal({
      title: '隐私及使用协议',
      content: '在此说明您的应用将如何处理录音数据、保护用户隐私。比如：1.您的录音将仅用于模型训练和识别优化。2.绝不收集设备内其他无关信息。',
      showCancel: false,
      confirmText: '已阅读'
    })
  },

  async onManualLogin() {
    if (!this.data.policyChecked) {
      wx.showToast({ title: '请先阅读并勾选隐私协议', icon: 'none' })
      return
    }

    wx.showLoading({ title: '登录中...' })
    try {
      const { silentLogin } = require('../../utils/auth')
      await silentLogin()
      this.setData({ isLoggedIn: true })
      getApp().globalData.isLoggedIn = true
      wx.hideLoading()
      wx.showToast({ title: '登录成功', icon: 'success' })
      
      // 如果微信支持最新的隐私弹窗策略，在登录后触发授权提示
      if (wx.requirePrivacyAuthorize) {
        wx.requirePrivacyAuthorize({
          success: () => {
            console.log('[Index] 用户已同意微信内置隐私协议')
          }
        })
      }
    } catch (err) {
      wx.hideLoading()
      console.error('[Index] 手动登录失败', err)
      wx.showToast({ title: '登录失败: ' + err.message, icon: 'none' })
    }
  },

  // ====== 录音管理 ======

  _initRecorder() {
    const recorderManager = wx.getRecorderManager()

    recorderManager.onStart(() => {
      console.log('[Recorder] 录音开始')
      this.setData({
        isRecording: true,
        statusText: '正在录音',
        duration: 0,
        formatDuration: '00:00',
        uploadSuccess: false
      })
      this._startTimer()
      this._startWaveformSimulation()
    })

    recorderManager.onPause(() => {
      console.log('[Recorder] 录音暂停')
      this.setData({ isPaused: true, statusText: '已暂停' })
      this._clearTimer()
    })

    recorderManager.onResume(() => {
      console.log('[Recorder] 录音恢复')
      this.setData({ isPaused: false, statusText: '正在录音' })
      this._startTimer()
    })

    recorderManager.onStop((res) => {
      console.log('[Recorder] 录音停止:', res)
      this._clearTimer()
      this._stopWaveformSimulation()
      this.setData({
        isRecording: false,
        isPaused: false,
        statusText: '录音完成',
        lastRecordPath: res.tempFilePath,
        lastRecordDuration: res.duration || this.data.duration * 1000,
        lastRecordDurationText: this._formatMs(res.duration || this.data.duration * 1000)
      })

      // 录音完成后自动上传
      this._doUpload(res.tempFilePath, res.duration || this.data.duration * 1000)
    })

    recorderManager.onError((err) => {
      console.error('[Recorder] 录音错误:', err)
      this._clearTimer()
      this._stopWaveformSimulation()
      this.setData({
        isRecording: false,
        isPaused: false,
        statusText: '录音出错'
      })
      wx.showToast({ title: '录音出错: ' + (err.errMsg || ''), icon: 'none' })
    })

    // 录音被系统中断（来电等）
    recorderManager.onInterruptionBegin(() => {
      console.warn('[Recorder] 录音被中断（来电/其他应用占用麦克风）')
      this.setData({ statusText: '录音被中断' })
      this._clearTimer()
    })

    recorderManager.onInterruptionEnd(() => {
      console.log('[Recorder] 中断结束')
      // 中断结束后不自动恢复，等用户决定
      this.setData({ statusText: '中断已恢复，点击继续' })
    })

    // 帧数据（用于波形）
    recorderManager.onFrameRecorded((res) => {
      if (res.frameBuffer) {
        const waveComp = this.selectComponent('#waveformComp')
        if (waveComp) {
          waveComp.pushFrame(res.frameBuffer)
        }
      }
    })

    this.recorderManager = recorderManager
  },

  onToggleRecord() {
    if (this.data.isRecording) {
      this._stopRecording()
    } else {
      this._startRecording()
    }
  },

  _startRecording() {
    // 这里因为页面必须先手动登录，且确保了 isLoggedIn，所以不再静默确保了
    if (!this.data.isLoggedIn) {
       wx.showToast({ title: '请先登录', icon: 'none' })
       return
    }
    
    // 强制手机号登录
    const app = getApp()
    const phone = wx.getStorageSync('phone') || (app && app.globalData && app.globalData.phone)
    if (!phone) {
       wx.showToast({ title: '请先去"我的"页面授权手机号', icon: 'none' })
       setTimeout(() => { wx.switchTab({ url: '/pages/profile/profile' }) }, 1500)
       return
    }

    // 先检查权限状态
    wx.getSetting({
      success: (res) => {
        const recordAuth = res.authSetting['scope.record']
        if (recordAuth === false) {
          // 用户之前明确拒绝过 → 显示页面内权限引导
          console.warn('[Index] 麦克风权限之前被拒绝，显示权限引导')
          this.setData({ showPermGuide: true })
        } else {
          // 未决定(undefined) 或 已授权(true) → 直接开始录音
          // recorderManager.start() 会自动触发系统权限弹窗
          this._doStartRecord()
        }
      },
      fail: () => {
        // getSetting 失败时直接尝试录音
        this._doStartRecord()
      }
    })
  },

  // 用户点击页面上的"去设置"按钮后，权限设置页关闭时触发
  onOpenSettingBack(e) {
    const authSetting = e.detail.authSetting || {}
    if (authSetting['scope.record']) {
      console.log('[Index] 麦克风权限已开启')
      this.setData({ showPermGuide: false })
      this._doStartRecord()
    } else {
      wx.showToast({ title: '未开启麦克风权限', icon: 'none' })
    }
  },

  onDismissPermGuide() {
    this.setData({ showPermGuide: false })
  },

  _doStartRecord() {
    this.recorderManager.start({
      duration: 600000,       // 最长 10 分钟
      sampleRate: 44100,
      numberOfChannels: 1,
      encodeBitRate: 128000,
      format: 'aac',
      frameSize: 5            // 每 5KB 触发一次 onFrameRecorded
    })
  },

  _stopRecording() {
    this.recorderManager.stop()
  },

  // ====== 计时器 ======

  _startTimer() {
    this._clearTimer()
    this.timer = setInterval(() => {
      const d = this.data.duration + 1
      this.setData({
        duration: d,
        formatDuration: this._formatSec(d)
      })
    }, 1000)
  },

  _clearTimer() {
    if (this.timer) {
      clearInterval(this.timer)
      this.timer = null
    }
  },

  _formatSec(sec) {
    const m = Math.floor(sec / 60).toString().padStart(2, '0')
    const s = (sec % 60).toString().padStart(2, '0')
    return `${m}:${s}`
  },

  _formatMs(ms) {
    const totalSec = Math.floor(ms / 1000)
    return this._formatSec(totalSec)
  },

  // ====== 波形模拟（无 frameBuffer 时的备用） ======

  _startWaveformSimulation() {
    this._stopWaveformSimulation()
    this.waveSimTimer = setInterval(() => {
      const waveComp = this.selectComponent('#waveformComp')
      if (waveComp) {
        waveComp.pushRandomFrame()
      }
    }, 120)
  },

  _stopWaveformSimulation() {
    if (this.waveSimTimer) {
      clearInterval(this.waveSimTimer)
      this.waveSimTimer = null
    }
  },

  // ====== 上传 ======

  async _doUpload(filePath, durationMs) {
    this.setData({
      isUploading: true,
      uploadProgress: 0,
      uploadSuccess: false,
      statusText: '正在上传...'
    })

    try {
      const result = await uploadFile(
        filePath,
        {
          duration: String(durationMs),
          format: 'mp3',
          sampleRate: '16000'
        },
        (progress) => {
          this.setData({ uploadProgress: progress })
        }
      )

      console.log('[Index] 上传成功:', result)
      this.setData({
        isUploading: false,
        uploadProgress: 100,
        uploadSuccess: true,
        statusText: '上传完成'
      })
      wx.showToast({ title: '上传成功', icon: 'success' })

      // 3秒后隐藏上传成功提示
      setTimeout(() => {
        this.setData({ uploadSuccess: false, statusText: '准备就绪' })
      }, 3000)
    } catch (err) {
      console.error('[Index] 上传失败:', err)
      this.setData({
        isUploading: false,
        statusText: '上传失败'
      })
      wx.showToast({ title: '上传失败，请重试', icon: 'none' })
    }
  },

  onUploadLastRecord() {
    if (!this.data.lastRecordPath) return
    this._doUpload(this.data.lastRecordPath, this.data.lastRecordDuration)
  },

  // ====== 播放 ======

  onPlayLastRecord() {
    if (!this.data.lastRecordPath) return

    if (!this.innerAudioCtx) {
      this.innerAudioCtx = wx.createInnerAudioContext()
      this.innerAudioCtx.onEnded(() => {
        this.setData({ isPlaying: false })
      })
      this.innerAudioCtx.onError((err) => {
        console.error('[Player] 播放错误:', err)
        this.setData({ isPlaying: false })
      })
    }

    if (this.data.isPlaying) {
      this.innerAudioCtx.stop()
      this.setData({ isPlaying: false })
    } else {
      this.innerAudioCtx.src = this.data.lastRecordPath
      this.innerAudioCtx.play()
      this.setData({ isPlaying: true })
    }
  },

  // ====== 跳转团队任务 ======
  onGoTeamTask() {
    const app = getApp()
    const phone = wx.getStorageSync('phone') || (app && app.globalData && app.globalData.phone)
    if (!phone) {
       wx.showToast({ title: '请先去"我的"页面授权手机号', icon: 'none' })
       setTimeout(() => { wx.switchTab({ url: '/pages/profile/profile' }) }, 1500)
       return
    }
    wx.navigateTo({ url: '/pages/team-task/team-task' })
  }
})
