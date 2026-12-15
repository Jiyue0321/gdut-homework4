<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import deployment from '../vercel.json'
import InterviewView from './InterviewView.vue'
import AdminView from './AdminView.vue'
import RulesView from './RulesView.vue'
import { api, hasGate, setGate } from './api.js'
import { useInterview } from './useInterview.js'

const navigation = [
  { id: 'front', label: '前台应用' },
  { id: 'admin', label: '后台管理' },
  { id: 'rules', label: '交互与规则说明' },
]

function search() {
  return new URLSearchParams(window.location.search)
}

function getView() {
  const id = search().get('view')
  return navigation.some(item => item.id === id) ? id : 'front'
}

const view = ref(getView())
const sampleOnLoad = search().get('demo') === '1'
const config = ref(null)
const bank = ref({ questions: [], industries: [] })
const connectionError = ref(null)
const needsGate = ref(false)
const passcode = ref('')
// 构建期注入口令时首请求即成功，needsGate 不会置真，因此还要看当前是否已持有口令。
const unlocked = computed(() => needsGate.value || hasGate())
const backend = deployment.rewrites.find(rule => rule.source === '/api/:path*')?.destination
const wakeUrl = import.meta.env.PROD && backend?.startsWith('https://') ? new URL(backend).origin : ''
const loading = ref(false)
const { session, id, busy, error, refresh, start, answer, retry, end } = useInterview()

const navLinks = computed(() => navigation.map(item => {
  const params = search()
  if (item.id === 'front') params.delete('view')
  else params.set('view', item.id)
  if (item.id !== 'admin' || view.value !== 'admin') params.delete('tab')
  return { ...item, href: params.size ? `?${params}` : window.location.pathname }
}))

function navigate(item) {
  if (view.value === item.id) return
  history.pushState(null, '', item.href)
  view.value = item.id
  if (item.id === 'admin' && config.value) refresh()
  window.scrollTo(0, 0)
}

function restoreView() {
  view.value = getView()
}

async function connect() {
  if (loading.value) return
  loading.value = true
  connectionError.value = null
  if (needsGate.value) setGate(passcode.value)
  try {
    const [settings, questions] = await Promise.all([api.config(), api.bank()])
    config.value = settings
    bank.value = questions
    passcode.value = ''
    await refresh()
  } catch (failure) {
    if (failure.status === 401) needsGate.value = true
    connectionError.value = failure
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  window.addEventListener('popstate', restoreView)
  connect()
})
onUnmounted(() => window.removeEventListener('popstate', restoreView))
</script>

<template>
  <header class="topbar">
    <a class="logo" :href="navLinks[0].href" @click.prevent="navigate(navLinks[0])">
      <span class="mark" aria-hidden="true">面</span>
      <span>面面俱到<small>MockStar · 模拟面试</small></span>
    </a>
    <nav class="nav" aria-label="主导航">
      <a v-for="item in navLinks" :key="item.id" :href="item.href"
        :class="{ active: view === item.id }" :aria-current="view === item.id ? 'page' : undefined"
        @click.exact.prevent="navigate(item)">{{ item.label }}</a>
    </nav>
  </header>
  <main class="wrap">
    <form v-if="connectionError && view !== 'rules'" class="card row" @submit.prevent="connect">
      <template v-if="needsGate">
        <label for="passcode" role="alert">{{ connectionError.message }}</label>
        <input id="passcode" v-model="passcode" type="password" autocomplete="off" required />
      </template>
      <template v-else-if="wakeUrl && [400, 502, 503, 504].includes(connectionError.status)">
        <span role="alert">面试服务暂时不可用，可能正在休眠。请打开后端页面，按提示唤醒后回来重连。</span>
        <a class="btn ghost sm" :href="wakeUrl" target="_blank" rel="noopener noreferrer">打开后端页面</a>
      </template>
      <span v-else role="alert">{{ connectionError.message }}</span>
      <button class="btn line sm" :disabled="loading">重新连接</button>
    </form>
    <p v-if="session?.storage_warning && view !== 'rules'" class="alert" role="status">{{ session.storage_warning }}</p>
    <InterviewView v-show="view === 'front'" :sample-on-load="sampleOnLoad" :industries="bank.industries"
      :config="config" :session="session" :interview-id="id" :busy="busy || (loading ? '正在连接 Python 服务…' : '')"
      :error="error?.message" :can-refresh="Boolean(id && [0, 404, 409].includes(error?.status))"
      @start="start" @answer="answer" @retry="retry" @reset="end" @refresh="refresh" />
    <AdminView v-if="view === 'admin' && config" :config="config" :bank="bank" :session="session"
      :interview-id="id" :unlocked="unlocked"
      :busy="Boolean(busy || loading)" :error="error?.message" @refresh="refresh" />
    <p v-if="view === 'admin' && loading && !config" class="card status-message" role="status">正在连接面试服务…</p>
    <RulesView v-if="view === 'rules'" />
    <footer class="foot">有备而来队 · 面面俱到</footer>
  </main>
</template>

<style scoped>
#passcode { width: min(100%, 240px); padding: 7px 10px; border: 1px solid var(--line); border-radius: 8px; }
</style>
