<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import InterviewView from './InterviewView.vue'
import AdminView from './AdminView.vue'
import RulesView from './RulesView.vue'
import { api } from './api.js'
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
const connectionError = ref('')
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
  if (item.id === 'admin') refresh()
  window.scrollTo(0, 0)
}

function restoreView() {
  view.value = getView()
}

async function connect() {
  if (loading.value) return
  loading.value = true
  connectionError.value = ''
  try {
    const [settings, questions] = await Promise.all([api.config(), api.bank()])
    config.value = settings
    bank.value = questions
    await refresh()
  } catch (failure) {
    connectionError.value = failure.message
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
    <div v-if="connectionError && view !== 'rules'" class="card row" role="alert">
      <span>{{ connectionError }}</span>
      <button class="btn line sm" :disabled="loading" @click="connect">重新连接</button>
    </div>
    <InterviewView v-show="view === 'front'" :sample-on-load="sampleOnLoad" :industries="bank.industries"
      :config="config" :session="session" :interview-id="id" :busy="busy || (loading ? '正在连接 Python 服务…' : '')"
      :error="error?.message" :can-refresh="Boolean(id && [0, 404, 409].includes(error?.status))"
      @start="start" @answer="answer" @retry="retry" @reset="end" @refresh="refresh" />
    <AdminView v-show="view === 'admin'" :config="config" :bank="bank" :session="session"
      :busy="Boolean(busy || loading)" :error="error?.message" @refresh="refresh" />
    <RulesView v-if="view === 'rules'" />
    <footer class="foot">有备而来队 · 面面俱到</footer>
  </main>
</template>
