import { onUnmounted, ref } from 'vue'
import { api } from './api.js'

const TARGET_RATE = 16000
// 页面允许录 3 分钟；讯飞单次会话最多 60 秒，长录音由服务端分段识别。
const MAX_SECONDS = 180

function pickMimeType() {
  const candidates = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg']
  return candidates.find(type => window.MediaRecorder?.isTypeSupported?.(type)) || ''
}

async function toPcm16(blob) {
  const AudioContext = window.AudioContext || window.webkitAudioContext
  const context = new AudioContext()
  try {
    const buffer = await context.decodeAudioData(await blob.arrayBuffer())
    const frames = Math.max(1, Math.ceil((buffer.duration || 0) * TARGET_RATE))
    const offline = new OfflineAudioContext(1, frames, TARGET_RATE)
    const source = offline.createBufferSource()
    source.buffer = buffer
    source.connect(offline.destination)
    source.start()
    const rendered = await offline.startRendering()
    const channel = rendered.getChannelData(0)
    const pcm = new Int16Array(channel.length)
    for (let i = 0; i < channel.length; i += 1) {
      const value = Math.max(-1, Math.min(1, channel[i]))
      pcm[i] = value < 0 ? value * 0x8000 : value * 0x7fff
    }
    return new Uint8Array(pcm.buffer)
  } finally {
    await context.close?.()
  }
}

/**
 * 浏览器录音 → 16 kHz / 16 bit 单声道 PCM → POST /api/asr。
 * 重采样放在浏览器，服务端就不需要 ffmpeg。
 */
export function useRecorder({ onText } = {}) {
  const supported = Boolean(window.MediaRecorder && navigator.mediaDevices?.getUserMedia)
  const recording = ref(false)
  const transcribing = ref(false)
  const seconds = ref(0)
  const notice = ref('')

  let recorder = null
  let stream = null
  let timer = 0
  let chunks = []

  function cleanup() {
    window.clearInterval(timer)
    timer = 0
    stream?.getTracks().forEach(track => track.stop())
    stream = null
    recorder = null
    recording.value = false
    seconds.value = 0
  }

  async function start() {
    if (!supported || recording.value) return
    notice.value = ''
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    } catch {
      notice.value = '无法访问麦克风，请检查浏览器权限设置。'
      return
    }
    const mimeType = pickMimeType()
    recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined)
    chunks = []
    recorder.ondataavailable = event => {
      if (event.data && event.data.size > 0) chunks.push(event.data)
    }
    recorder.start()
    recording.value = true
    seconds.value = 0
    timer = window.setInterval(() => {
      seconds.value += 1
      if (seconds.value >= MAX_SECONDS) stop()
    }, 1000)
  }

  async function stop() {
    if (!recorder || recorder.state === 'inactive') return
    const blob = await new Promise(resolve => {
      recorder.onstop = () => resolve(new Blob(chunks, { type: recorder.mimeType || 'audio/webm' }))
      recorder.stop()
    })
    cleanup()
    if (!blob.size) {
      notice.value = '没有录到声音，请重试。'
      return
    }
    transcribing.value = true
    try {
      const result = await api.asr(await toPcm16(blob))
      notice.value = ''
      onText?.(result.text || '')
      if (!result.text) notice.value = '没有识别到有效语音，请靠近麦克风重试。'
    } catch (failure) {
      notice.value = failure.message
    } finally {
      transcribing.value = false
    }
  }

  function toggle() {
    if (transcribing.value) return
    if (recording.value) stop()
    else start()
  }

  onUnmounted(() => {
    if (recorder && recorder.state !== 'inactive') recorder.stop()
    cleanup()
  })

  return { supported, recording, transcribing, seconds, notice, toggle, start, stop }
}
