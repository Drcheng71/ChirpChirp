// components/audio-clipper/audio-clipper.js — 音频波形裁剪组件

Component({
  properties: {
    // 音频总时长 (毫秒)
    duration: {
      type: Number,
      value: 0
    },
    // 音频文件路径 (用于解码生成波形)
    filePath: {
      type: String,
      value: ''
    },
    // 播放进度 (0~1)
    playProgress: {
      type: Number,
      value: 0
    },
    // 播放状态
    isPlaying: {
      type: Boolean,
      value: false
    },
    // 同步时间戳 (用于触发 WXS)
    playSyncTime: {
      type: Number,
      value: 0
    }
  },

  data: {
    bars: [],              // 波形柱状图高度数组
    barCount: 60,          // 柱状图数量
    canvasReady: false,
    canvasWidth: 0,
    canvasHeight: 0,

    // 滑块位置 (像素)
    leftHandleX: 0,
    rightHandleX: 0,

    // 选中的时间 (毫秒)
    clipStartMs: 0,
    clipEndMs: 0,

    // 显示标签
    clipStartLabel: '00.00.00',
    clipEndLabel: '00.00.00',
    midTimeLabel: '00.00.00',
    endTimeLabel: '00.00.00',

    // 拖拽状态
    _draggingHandle: '',   // 'left' | 'right' | ''
    _startTouchX: 0
  },

  lifetimes: {
    attached: function () {
      var self = this
      // 延迟初始化，确保 DOM 就绪
      setTimeout(function () {
        self._initCanvas()
      }, 200)
    }
  },

  observers: {
    'duration': function (dur) {
      if (dur > 0) {
        this.setData({
          clipEndMs: dur,
          clipEndLabel: this._formatTime(dur),
          midTimeLabel: this._formatTime(dur / 2),
          endTimeLabel: this._formatTime(dur)
        })
        // 更新右滑块到最右
        if (this.data.canvasReady) {
          this.setData({ rightHandleX: this.data.canvasWidth })
          this._draw()
          this._emitChange()
        }
      }
    },
    'filePath': function (path) {
      if (path && this.data.canvasReady) {
        this._generateWaveform()
      }
    }
  },

  methods: {
    _initCanvas: function () {
      var self = this
      var query = this.createSelectorQuery()
      query.select('#clipperCanvas')
        .fields({ node: true, size: true })
        .exec(function (res) {
          if (!res[0]) return
          var canvas = res[0].node
          var ctx = canvas.getContext('2d')
          var dpr = wx.getWindowInfo().pixelRatio
          var width = res[0].width
          var height = res[0].height

          canvas.width = width * dpr
          canvas.height = height * dpr
          ctx.scale(dpr, dpr)

          self.canvas = canvas
          self.ctx = ctx
          self.data.canvasWidth = width
          self.data.canvasHeight = height

          // 初始化波形数据
          var bars = []
          for (var i = 0; i < self.data.barCount; i++) {
            bars.push(4)
          }

          self.setData({
            bars: bars,
            canvasReady: true,
            leftHandleX: 0,
            rightHandleX: width,
            canvasWidth: width,
            canvasHeight: height
          })

          // 若已有 filePath 则生成波形
          if (self.data.filePath) {
            self._generateWaveform()
          } else {
            self._draw()
          }
          self._emitChange()
        })
    },

    _generateWaveform: function () {
      var self = this;
      var filePath = this.data.filePath;
      if (!filePath) return;

      if (wx.createWebAudioContext) {
        var fs = wx.getFileSystemManager();
        fs.readFile({
          filePath: filePath,
          success: function (res) {
            var ctx = wx.createWebAudioContext();
            ctx.decodeAudioData(res.data, function (buffer) {
              var channelData = buffer.getChannelData(0);
              var barCount = self.data.barCount;
              var maxH = self.data.canvasHeight * 0.85;
              var step = Math.ceil(channelData.length / barCount);
              var bars = [];
              var globalMax = 0;
              var chunks = [];

              for (var i = 0; i < barCount; i++) {
                var maxVal = 0;
                for (var j = 0; j < step; j++) {
                  var idx = i * step + j;
                  if (idx < channelData.length) {
                    var val = Math.abs(channelData[idx]);
                    if (val > maxVal) maxVal = val;
                  }
                }
                chunks.push(maxVal);
                if (maxVal > globalMax) globalMax = maxVal;
              }

              if (globalMax === 0) globalMax = 1;
              for (var k = 0; k < barCount; k++) {
                var v = chunks[k] / globalMax;
                v = Math.max(0.05, Math.min(1, v));
                bars.push(v * maxH);
              }

              self.setData({ bars: bars });
              self._draw();
            }, function (err) {
              console.warn('解码音频失败，使用模拟波形', err);
              self._generateMockWaveform();
            });
          },
          fail: function (err) {
            console.warn('读取本地音频失败，使用模拟波形', err);
            self._generateMockWaveform();
          }
        });
      } else {
        self._generateMockWaveform();
      }
    },

    /**
     * 生成模拟波形数据 (回退方案)
     */
    _generateMockWaveform: function () {
      var barCount = this.data.barCount
      var maxH = this.data.canvasHeight * 0.85
      var bars = []

      // 生成自然感波形：使用多个正弦波叠加
      for (var i = 0; i < barCount; i++) {
        var t = i / barCount
        var v = 0.3
          + 0.25 * Math.sin(t * Math.PI * 2.7)
          + 0.15 * Math.sin(t * Math.PI * 5.3 + 1.2)
          + 0.1 * Math.sin(t * Math.PI * 11.1 + 0.7)
          + 0.08 * Math.sin(t * Math.PI * 17 + 2.1)
          + (Math.random() * 0.12)

        v = Math.max(0.05, Math.min(1, v))
        bars.push(v * maxH)
      }

      this.setData({ bars: bars })
      this._draw()
    },

    /**
     * 绘制波形 + 选区高亮
     */
    _draw: function () {
      if (!this.ctx) return
      var ctx = this.ctx
      var w = this.data.canvasWidth
      var h = this.data.canvasHeight
      var bars = this.data.bars
      var barCount = bars.length
      var gap = 3
      var barWidth = (w - gap * (barCount + 1)) / barCount

      var leftX = this.data.leftHandleX
      var rightX = this.data.rightHandleX

      // 清空画布
      ctx.clearRect(0, 0, w, h)

      // 绘制柱状图
      for (var i = 0; i < barCount; i++) {
        var barH = bars[i]
        var x = gap + i * (barWidth + gap)
        var y = (h - barH) / 2
        var barCenterX = x + barWidth / 2

        // 判断是否在选区内
        var inRange = (barCenterX >= leftX && barCenterX <= rightX)

        if (inRange) {
          // 选中区域：渐变紫色
          var gradient = ctx.createLinearGradient(x, y, x, y + barH)
          gradient.addColorStop(0, 'rgba(108, 99, 255, 0.95)')
          gradient.addColorStop(0.5, 'rgba(139, 131, 255, 0.75)')
          gradient.addColorStop(1, 'rgba(108, 99, 255, 0.5)')
          ctx.fillStyle = gradient
        } else {
          // 未选中：灰色
          ctx.fillStyle = 'rgba(200, 200, 210, 0.4)'
        }

        // 绘制圆角矩形
        var radius = Math.min(barWidth / 2, 3)
        ctx.beginPath()
        ctx.moveTo(x + radius, y)
        ctx.lineTo(x + barWidth - radius, y)
        ctx.arcTo(x + barWidth, y, x + barWidth, y + radius, radius)
        ctx.lineTo(x + barWidth, y + barH - radius)
        ctx.arcTo(x + barWidth, y + barH, x + barWidth - radius, y + barH, radius)
        ctx.lineTo(x + radius, y + barH)
        ctx.arcTo(x, y + barH, x, y + barH - radius, radius)
        ctx.lineTo(x, y + radius)
        ctx.arcTo(x, y, x + radius, y, radius)
        ctx.closePath()
        ctx.fill()
      }
    },

    // ====== 触摸事件：点击波形设置较近的滑块 ======
    onTouchStart: function (e) {
      var touch = e.touches[0]
      var x = touch.clientX
      // 获取组件相对位置
      var self = this
      this.createSelectorQuery().select('.waveform-wrap').boundingClientRect(function (rect) {
        if (!rect) return
        var relX = x - rect.left
        relX = Math.max(0, Math.min(relX, self.data.canvasWidth))

        var distLeft = Math.abs(relX - self.data.leftHandleX)
        var distRight = Math.abs(relX - self.data.rightHandleX)

        if (distLeft < distRight) {
          self.setData({ leftHandleX: relX })
          self._updateClipFromHandles()
        } else {
          self.setData({ rightHandleX: relX })
          self._updateClipFromHandles()
        }
        self._draw()
      }).exec()
    },

    onTouchMove: function () { },
    onTouchEnd: function () { },

    // ====== 左滑块拖拽 ======
    onLeftHandleStart: function (e) {
      this._draggingHandle = 'left'
      var touch = e.touches[0]
      this._lastTouchX = touch.clientX
    },

    onLeftHandleMove: function (e) {
      if (this._draggingHandle !== 'left') return
      var touch = e.touches[0]
      var delta = touch.clientX - this._lastTouchX
      this._lastTouchX = touch.clientX

      var newX = Math.max(0, Math.min(this.data.leftHandleX + delta, this.data.rightHandleX - 10))
      this.setData({ leftHandleX: newX })
      this._updateClipFromHandles()
      this._draw()
    },

    // ====== 右滑块拖拽 ======
    onRightHandleStart: function (e) {
      this._draggingHandle = 'right'
      var touch = e.touches[0]
      this._lastTouchX = touch.clientX
    },

    onRightHandleMove: function (e) {
      if (this._draggingHandle !== 'right') return
      var touch = e.touches[0]
      var delta = touch.clientX - this._lastTouchX
      this._lastTouchX = touch.clientX

      var newX = Math.max(this.data.leftHandleX + 10, Math.min(this.data.rightHandleX + delta, this.data.canvasWidth))
      this.setData({ rightHandleX: newX })
      this._updateClipFromHandles()
      this._draw()
    },

    onHandleEnd: function () {
      this._draggingHandle = ''
      this._emitChange()
    },

    // ====== 从滑块位置计算时间 ======
    _updateClipFromHandles: function () {
      var w = this.data.canvasWidth
      var dur = this.data.duration
      if (!w || !dur) return

      var startMs = Math.round((this.data.leftHandleX / w) * dur)
      var endMs = Math.round((this.data.rightHandleX / w) * dur)

      this.setData({
        clipStartMs: startMs,
        clipEndMs: endMs,
        clipStartLabel: this._formatTime(startMs),
        clipEndLabel: this._formatTime(endMs)
      })
    },

    // ====== 触发事件 ======
    _emitChange: function () {
      this.triggerEvent('clipchange', {
        startMs: this.data.clipStartMs,
        endMs: this.data.clipEndMs,
        start: this.data.clipStartLabel,
        end: this.data.clipEndLabel
      })
    },

    /**
     * 格式化毫秒为 XX.XX.XX (分.秒.百分秒)
     */
    _formatTime: function (ms) {
      if (!ms || ms < 0) return '00.00.00'
      var totalSec = ms / 1000
      var minutes = Math.floor(totalSec / 60)
      var seconds = Math.floor(totalSec % 60)
      var centiseconds = Math.floor((ms % 1000) / 10)  // 百分秒

      var pad = function (n) {
        return n < 10 ? '0' + n : '' + n
      }

      return pad(minutes) + '.' + pad(seconds) + '.' + pad(centiseconds)
    }
  }
})
