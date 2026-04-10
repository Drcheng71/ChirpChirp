// components/waveform/waveform.js — 动态录音波形组件

Component({
  properties: {
    // 是否处于活跃状态（录音中）
    isActive: {
      type: Boolean,
      value: false
    }
  },

  data: {
    bars: [],           // 当前柱状图高度数组
    barCount: 40,       // 柱状图数量
    canvasReady: false,
    animFrameId: null
  },

  lifetimes: {
    attached() {
      this._initCanvas()
    },
    detached() {
      if (this.data.animFrameId) {
        this.canvas && this.canvas.cancelAnimationFrame(this.data.animFrameId)
      }
    }
  },

  observers: {
    'isActive': function (active) {
      if (!active && this.data.canvasReady) {
        // 录音停止 → 冻结波形，逐渐衰减
        this._fadeOut()
      }
    }
  },

  methods: {
    _initCanvas() {
      const query = this.createSelectorQuery()
      query.select('#waveformCanvas')
        .fields({ node: true, size: true })
        .exec((res) => {
          if (!res[0]) return
          const canvas = res[0].node
          const ctx = canvas.getContext('2d')
          const dpr = wx.getWindowInfo().pixelRatio
          canvas.width = res[0].width * dpr
          canvas.height = res[0].height * dpr
          ctx.scale(dpr, dpr)

          this.canvas = canvas
          this.ctx = ctx
          this.canvasWidth = res[0].width
          this.canvasHeight = res[0].height

          // 初始化柱状数组
          const bars = new Array(this.data.barCount).fill(2)
          this.setData({ bars, canvasReady: true })
          this._draw()
        })
    },

    /**
     * 外部调用：推送帧音量数据
     * @param {ArrayBuffer} frameBuffer - PCM 帧数据
     */
    pushFrame(frameBuffer) {
      if (!this.data.canvasReady || !this.data.isActive) return

      // 从 frameBuffer 计算 RMS 音量
      let volume = 0
      if (frameBuffer && frameBuffer.byteLength > 0) {
        const dataView = new Int16Array(frameBuffer)
        let sum = 0
        for (let i = 0; i < dataView.length; i++) {
          sum += Math.abs(dataView[i])
        }
        volume = sum / dataView.length / 32768
      } else {
        volume = Math.random() * 0.3
      }

      // 将音量映射到柱状图
      const bars = [...this.data.bars]
      bars.shift()
      const maxH = this.canvasHeight * 0.85
      const minH = 4
      const h = Math.max(minH, volume * maxH * 3)
      bars.push(h)

      this.setData({ bars })
      this._draw()
    },

    /**
     * 外部调用：推送随机模拟帧（无 frameBuffer 时使用）
     */
    pushRandomFrame() {
      if (!this.data.canvasReady || !this.data.isActive) return
      const bars = [...this.data.bars]
      bars.shift()
      const maxH = this.canvasHeight * 0.85
      const h = Math.max(4, (Math.random() * 0.6 + 0.1) * maxH)
      bars.push(h)
      this.setData({ bars })
      this._draw()
    },

    _draw() {
      if (!this.ctx) return
      const ctx = this.ctx
      const w = this.canvasWidth
      const h = this.canvasHeight
      const bars = this.data.bars
      const barCount = bars.length
      const gap = 4
      const barWidth = (w - gap * (barCount + 1)) / barCount

      // 清空画布
      ctx.clearRect(0, 0, w, h)

      // 绘制柱状图
      bars.forEach((barH, i) => {
        const x = gap + i * (barWidth + gap)
        const y = (h - barH) / 2

        // 创建渐变色
        const gradient = ctx.createLinearGradient(x, y, x, y + barH)
        gradient.addColorStop(0, 'rgba(108, 99, 255, 0.9)')
        gradient.addColorStop(0.5, 'rgba(139, 131, 255, 0.7)')
        gradient.addColorStop(1, 'rgba(108, 99, 255, 0.4)')

        ctx.fillStyle = gradient
        ctx.beginPath()
        const radius = Math.min(barWidth / 2, 3)
        // 圆角矩形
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
      })
    },

    _fadeOut() {
      let step = 0
      const maxStep = 15
      const fade = () => {
        if (step >= maxStep) return
        step++
        const bars = this.data.bars.map(b => Math.max(2, b * 0.85))
        this.setData({ bars })
        this._draw()
        if (this.canvas) {
          this.data.animFrameId = this.canvas.requestAnimationFrame(fade)
        }
      }
      if (this.canvas) {
        this.data.animFrameId = this.canvas.requestAnimationFrame(fade)
      }
    }
  }
})
