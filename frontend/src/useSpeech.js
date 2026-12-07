import { ref } from 'vue'

/**
 * 面试官提问用浏览器自带 TTS 朗读，服务端不产生音频，部署为零成本。
 */
export function useSpeech(language = 'zh_cn') {
  const supported = typeof window !== 'undefined' && 'speechSynthesis' in window
  const speaking = ref(false)

  function stop() {
    if (supported) window.speechSynthesis.cancel()
    speaking.value = false
  }

  function speak(text) {
    if (!supported || !text) return
    stop()
    const utterance = new SpeechSynthesisUtterance(text)
    utterance.lang = language === 'en_us' ? 'en-US' : 'zh-CN'
    utterance.rate = 1.02
    utterance.onend = () => { speaking.value = false }
    utterance.onerror = () => { speaking.value = false }
    speaking.value = true
    window.speechSynthesis.speak(utterance)
  }

  function toggle(text) {
    if (speaking.value) stop()
    else speak(text)
  }

  return { supported, speaking, speak, stop, toggle }
}
