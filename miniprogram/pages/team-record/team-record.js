// pages/team-record/team-record.js — 团队录制页（逐条模式）
const { uploadFile } = require('../../utils/request')
const { request } = require('../../utils/request')

Page({
  data: {
    packetId: '',
    teamName: '',
    packetSize: 10,
    packetStatus: 'recording',
    audioCount: 0,
    textList: [],           // 全部文本任务
    currentTextItem: null,  // 当前文本 { order, text }
    currentText: '',
    progressPercent: 0,

    // 录制状态机: idle → recording → done
    recordState: 'idle',
    isRecording: false,
    duration: 0,

    // 试听
    lastFilePath: '',       // 本次录制的临时文件
    lastDurationMs: 0,      // 本次录制时长
    isPlaying: false,
    playProgress: 0,        // 播放进度 (0~1)
    playSyncTime: 0,        // 同步进度的时间戳，供 WXS 使用

    // 裁剪时间
    clipStart: '00.00.00',
    clipEnd: '00.00.00',

    // 上传
    isUploading: false,
    uploadProgress: 0,
    submitting: false
  },

  onLoad(options) {
    this.setData({
      packetId: options.packet_id || '',
      teamName: decodeURIComponent(options.team_name || '团队录制'),
      packetSize: parseInt(options.packet_size) || 10
    })
    this._initRecorder()
    this._initAudioPlayer()
    this._loadProgress()
  },

  onUnload() {
    this._clearTimer()
    if (this.innerAudioCtx) {
      this.innerAudioCtx.stop()
      this.innerAudioCtx.destroy()
    }
  },

  onBack() {
    wx.navigateBack()
  },

  // ====== 加载进度 & 找到下一条未录文本 ======
  async _loadProgress() {
    if (!this.data.packetId) return
    try {
      const res = await request({
        url: '/api/team/current',
        method: 'GET',
        data: { packet_id: this.data.packetId }
      })
      const packet = res.packet || {}
      const audios = res.audios || []
      const texts = res.texts || []
      const count = audios.length
      const size = this.data.packetSize

      // 找到第一个未录制的文本
      const recordedIndexes = audios.map(function(a) { return a.text_index })
      var remainingTexts = texts.filter(function(t) {
        return recordedIndexes.indexOf(t.order) === -1
      })
      remainingTexts.sort(function(a, b) { return a.order - b.order })

      var currentTextItem = remainingTexts.length > 0 ? remainingTexts[0] : null

      this.setData({
        audioCount: count,
        textList: texts,
        currentTextItem: currentTextItem,
        currentText: currentTextItem ? currentTextItem.text : '',
        packetStatus: packet.status || 'recording',
        progressPercent: Math.min((count / size) * 100, 100),
        // 重置录制状态
        recordState: 'idle',
        lastFilePath: '',
        lastDurationMs: 0,
        isPlaying: false,
        playProgress: 0,
        playSyncTime: 0
      })
    } catch (err) {
      console.error('[TeamRecord] 加载进度失败', err)
    }
  },

  // ====== 录音管理 ======
  _initRecorder() {
    var self = this
    var recorderManager = wx.getRecorderManager()

    recorderManager.onStart(function() {
      console.log('[TeamRecord] 录音开始')
      self.setData({ isRecording: true, duration: 0, recordState: 'recording' })
      self._startTimer()
    })

    recorderManager.onStop(function(res) {
      console.log('[TeamRecord] 录音停止', res)
      self._clearTimer()
      self.setData({
        isRecording: false,
        recordState: 'done',
        lastFilePath: res.tempFilePath,
        lastDurationMs: res.duration || self.data.duration * 1000
      })
    })

    recorderManager.onError(function(err) {
      console.error('[TeamRecord] 录音错误', err)
      self._clearTimer()
      self.setData({ isRecording: false, recordState: 'idle' })
      wx.showToast({ title: '录音出错', icon: 'none' })
    })

    this.recorderManager = recorderManager
  },

  onStartRecord: function() {
    if (this.data.packetStatus !== 'recording') {
      return wx.showToast({ title: '该包已禁止录音', icon: 'none' })
    }
    if (!this.data.currentTextItem) {
      return wx.showToast({ title: '未匹配到录制文本', icon: 'none' })
    }
    // 停止正在播放的音频
    if (this.innerAudioCtx) {
      this.innerAudioCtx.stop()
    }
    this.recorderManager.start({
      duration: 600000,
      sampleRate: 44100,
      numberOfChannels: 1,
      encodeBitRate: 128000,
      format: 'aac',
      frameSize: 5
    })
  },

  onStopRecord: function() {
    this.recorderManager.stop()
  },

  // ====== 试听 ======
  _initAudioPlayer: function() {
    var self = this
    var ctx = wx.createInnerAudioContext()
    ctx.onTimeUpdate(function() {
      if (self.data.lastDurationMs && self.data.isPlaying) {
        var progress = (ctx.currentTime * 1000) / self.data.lastDurationMs
        var now = Date.now()
        // 校准频率：每 1 秒偶尔同步一次，避免频繁 setData 导致卡顿
        if (!self._lastSyncTime || now - self._lastSyncTime > 1000) {
          self._lastSyncTime = now
          self.setData({ playProgress: progress, playSyncTime: now })
        }
      }
    })
    ctx.onEnded(function() {
      self.setData({ isPlaying: false, playProgress: 0, playSyncTime: Date.now() })
    })
    ctx.onError(function(err) {
      console.error('[TeamRecord] 播放错误', err)
      self.setData({ isPlaying: false, playProgress: 0, playSyncTime: Date.now() })
    })
    ctx.onStop(function() {
      self.setData({ isPlaying: false, playProgress: 0, playSyncTime: Date.now() })
    })
    this.innerAudioCtx = ctx
  },

  onTogglePlay: function() {
    if (!this.data.lastFilePath) return

    if (this.data.isPlaying) {
      this.innerAudioCtx.stop()
      this.setData({ isPlaying: false, playProgress: 0, playSyncTime: Date.now() })
    } else {
      this.innerAudioCtx.src = this.data.lastFilePath
      this.innerAudioCtx.play()
      this.setData({ isPlaying: true, playProgress: 0, playSyncTime: Date.now() })
    }
  },

  // ====== 波形裁剪回调 ======
  onClipChange: function(e) {
    this.setData({
      clipStart: e.detail.start || '00.00.00',
      clipEnd: e.detail.end || '00.00.00'
    })
  },

  onRedo: function() {
    // 停止播放
    if (this.innerAudioCtx) {
      this.innerAudioCtx.stop()
    }
    this.setData({
      recordState: 'idle',
      lastFilePath: '',
      lastDurationMs: 0,
      isPlaying: false,
      playProgress: 0,
      playSyncTime: 0,
      clipStart: '00.00.00',
      clipEnd: '00.00.00'
    })
  },

  // ====== 完成 & 上传 → 自动下一条 ======
  onConfirmAndNext: function() {
    if (!this.data.lastFilePath || !this.data.currentTextItem) return
    // 停止播放
    if (this.innerAudioCtx) {
      this.innerAudioCtx.stop()
    }
    this._uploadAudio(this.data.lastFilePath, this.data.lastDurationMs)
  },

  async _uploadAudio(filePath, durationMs) {
    if (!this.data.currentTextItem) return

    var audioId = this._generateUUID()
    var textIndex = this.data.currentTextItem.order
    var textContent = this.data.currentTextItem.text
    var self = this

    this.setData({ isUploading: true, uploadProgress: 0 })

    try {
      var app = getApp()
      var baseUrl = (app && app.globalData && app.globalData.BASE_URL) || 'http://localhost:5000'
      var token = app.getToken()

      await new Promise(function(resolve, reject) {
        var uploadTask = wx.uploadFile({
          url: baseUrl + '/api/team/upload_audio',
          filePath: filePath,
          name: 'file',
          formData: {
            packet_id: self.data.packetId,
            audio_id: audioId,
            duration: String(durationMs),
            text_index: String(textIndex),
            text: textContent,
            clip_start: self.data.clipStart,
            clip_end: self.data.clipEnd
          },
          header: { 'Authorization': 'Bearer ' + token },
          success: function(res) {
            if (res.statusCode === 200) {
              try { resolve(JSON.parse(res.data)) } catch (e) { resolve(res.data) }
            } else {
              reject(new Error('上传失败 ' + res.statusCode))
            }
          },
          fail: reject
        })
        if (uploadTask) {
          uploadTask.onProgressUpdate(function(res) {
            self.setData({ uploadProgress: res.progress })
          })
        }
      })

      self.setData({ isUploading: false })
      wx.showToast({ title: '上传成功', icon: 'success' })
      // 刷新进度，自动跳到下一条
      self._loadProgress()
    } catch (err) {
      self.setData({ isUploading: false })
      console.error('[TeamRecord] 上传失败', err)
      wx.showToast({ title: '上传失败，请重试', icon: 'none' })
    }
  },

  // ====== 提交整包 ======
  async onSubmitPacket() {
    this.setData({ submitting: true })
    try {
      await request({
        url: '/api/team/submit_packet',
        method: 'POST',
        data: { packet_id: this.data.packetId }
      })
      wx.showToast({ title: '提交成功', icon: 'success' })
      this.setData({ packetStatus: 'submitted' })
      // 提交成功后延迟返回主页面
      setTimeout(function() {
        wx.navigateBack({ delta: 10, fail: function() {
          wx.switchTab({ url: '/pages/index/index' })
        }})
      }, 1200)
    } catch (err) {
      console.error('[TeamRecord] 提交失败', err)
      wx.showToast({ title: err.message || '提交失败', icon: 'none' })
    } finally {
      this.setData({ submitting: false })
    }
  },

  // ====== Timer ======
  _startTimer: function() {
    this._clearTimer()
    var self = this
    this.timer = setInterval(function() {
      self.setData({ duration: self.data.duration + 1 })
    }, 1000)
  },
  _clearTimer: function() {
    if (this.timer) { clearInterval(this.timer); this.timer = null }
  },

  // ====== Helpers ======
  _generateUUID: function() {
    return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function(c) {
      var r = Math.random() * 16 | 0
      return (c === 'x' ? r : (r & 0x3 | 0x8)).toString(16)
    })
  },

  formatMs: function(ms) {
    if (!ms) return '0s'
    var sec = Math.floor(ms / 1000)
    return sec < 60 ? sec + 's' : Math.floor(sec / 60) + 'm' + (sec % 60) + 's'
  },

  formatSec: function(sec) {
    var m = Math.floor(sec / 60).toString().padStart(2, '0')
    var s = (sec % 60).toString().padStart(2, '0')
    return m + ':' + s
  }
})
