import { ref, shallowRef } from 'vue'
import { api } from './api.js'

const storageKey = 'mockstar.interview'

// 仅记住本标签页已结束的面试编号，供历史页面显示操作入口。
export function endedHere(id) {
  return sessionStorage.getItem(`mockstar.ended.${id}`) === '1'
}

export function useInterview() {
  const session = shallowRef(null)
  const id = ref(sessionStorage.getItem(storageKey))
  const busy = ref('')
  const error = shallowRef(null)

  function setId(next) {
    id.value = next
    if (next) sessionStorage.setItem(storageKey, next)
    else sessionStorage.removeItem(storageKey)
  }

  async function refresh() {
    if (!id.value || busy.value) return
    await run('正在读取面试进度…', async () => {
      try {
        session.value = await api.session(id.value)
      } catch (failure) {
        if (failure.status === 404) {
          session.value = null
          setId(null)
        }
        throw failure
      }
    })
  }

  async function run(message, action) {
    if (busy.value) return
    busy.value = message
    error.value = null
    try {
      await action()
    } catch (failure) {
      error.value = failure
    } finally {
      busy.value = ''
    }
  }

  function start(input) {
    return run('AI 面试官正在分析简历与岗位要求…', async () => {
      if (!id.value) setId(crypto.randomUUID())
      session.value = await api.start(id.value, input)
    })
  }

  function answer(text) {
    return run('AI 面试官正在评分并准备下一步…', async () => {
      session.value = await api.answer(id.value, text, session.value.revision)
    })
  }

  function retry() {
    return run('正在重试当前步骤…', async () => {
      session.value = await api.retry(id.value, session.value.revision)
    })
  }

  function end() {
    return run('正在结束当前面试…', async () => {
      try {
        await api.end(id.value)
      } catch (failure) {
        if (failure.status !== 404) throw failure
      }
      if (session.value) sessionStorage.setItem(`mockstar.ended.${id.value}`, '1')
      session.value = null
      setId(null)
    })
  }

  return { session, id, busy, error, refresh, start, answer, retry, end }
}
