<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api } from './api.js'
import { download } from './files.js'

const props = defineProps({
  config: Object,
  bank: { type: Object, required: true },
  session: Object,
  busy: Boolean,
  error: String,
})
const emit = defineEmits(['refresh'])
const tabs = [
  { id: 'a1', label: '数据概览' },
  { id: 'a2', label: '题库管理' },
  { id: 'a3', label: '系统配置' },
  { id: 'a4', label: '运行日志' },
]
const requestedTab = new URLSearchParams(window.location.search).get('tab')
const activeTab = ref(tabs.some(tab => tab.id === requestedTab) ? requestedTab : 'a1')
const phases = {
  idle: '未开始', parse_resume: '简历分析', analyze_jd: '岗位分析', plan: '制定面试计划',
  interview: '面试中', cross_exam: '交叉拷问', evaluate: '聚合评分', report: '生成复盘', done: '已完成',
}
const metrics = computed(() => props.session?.metrics ?? {})
const stats = computed(() => [
  { label: '题库参考题', value: props.bank.questions.length, detail: 'Python 服务加载的题库' },
  { label: '行业标签', value: props.bank.industries.length, detail: '题库覆盖范围' },
  { label: '默认题量', value: props.config?.interview.max_questions ?? '—', detail: '每场面试的主问题数' },
  { label: '确定性工具', value: props.config?.tool_count ?? '—', detail: 'MCP 注册的工具数' },
])
const activity = computed(() => [
  { label: '已答轮次', value: props.session?.turns.length ?? 0, detail: '含追问' },
  { label: '模型调用', value: metrics.value.llm_calls ?? 0, detail: '失败 ' + (metrics.value.llm_errors ?? 0) + ' 次' },
  { label: '工具调用', value: metrics.value.tool_calls ?? 0, detail: (metrics.value.unique_tools ?? 0) + ' 种工具' },
  { label: '工具平均耗时', value: (metrics.value.tool_avg_ms ?? 0) + ' ms', detail: '本次会话' },
])

const filters = reactive({ industry: '', agent: '', keyword: '' })
const page = ref(1)
const pageSize = 10
const filtered = computed(() => {
  const keyword = filters.keyword.trim().toLowerCase()
  return props.bank.questions.filter(item =>
    (!filters.industry || item.industry === filters.industry)
      && (!filters.agent || item.agent === filters.agent)
      && [item.id, item.text, ...item.competencies].some(text => text.toLowerCase().includes(keyword)),
  )
})
const totalPages = computed(() => Math.max(1, Math.ceil(filtered.value.length / pageSize)))
const visibleQuestions = computed(() => filtered.value.slice((page.value - 1) * pageSize, page.value * pageSize))
watch(filters, () => { page.value = 1 })
watch(totalPages, count => { page.value = Math.min(page.value, count) })

const logLevel = ref('')
const selectedPrompt = ref('RESUME_ANALYST')
const adminDetails = ref(null)
const adminDetailsError = ref('')
const visibleLogs = computed(() => (props.session?.logs ?? []).filter(entry => !logLevel.value || entry.level === logLevel.value))
const modelSettings = computed(() => {
  const config = props.config
  if (!config) return []
  return [
    ['供应商', config.provider],
    ['模型', config.model],
    ['Endpoint', config.base_url],
    ['API Key', config.configured ? '已配置' : '未配置'],
    ['温度', config.temperature],
    ['最大 Token', config.max_tokens],
    ['频率惩罚', config.frequency_penalty],
    ['存在惩罚', config.presence_penalty],
  ]
})
const interviewSettings = computed(() => {
  const config = props.config
  if (!config) return []
  return [
    ['默认题量', config.interview.max_questions],
    ['每轮参考题数', config.interview.bank_questions_per_slot],
    ['默认行业', config.interview.industry],
    ['自适应追问', config.interview.allow_followups ? '开启' : '关闭'],
    ['交叉拷问', config.interview.run_cross_exam ? '开启' : '关闭'],
    ['工具调用方式', config.use_mcp ? 'MCP 子进程' : 'Python 进程内'],
    ['作答意图过滤', '开启'],
  ]
})

function exportQuestions() {
  download('面面俱到-题库.json', JSON.stringify(filtered.value, null, 2), 'application/json;charset=utf-8')
}

const history = ref([])
const historyStorage = ref('')
const historyBusy = ref(false)
const historyError = ref('')

async function loadHistory() {
  if (historyBusy.value) return
  historyBusy.value = true
  historyError.value = ''
  try {
    const body = await api.history(8)
    history.value = body.items ?? []
    historyStorage.value = body.storage ?? ''
  } catch (failure) {
    historyError.value = failure.message
  } finally {
    historyBusy.value = false
  }
}

async function loadAdminDetails() {
  if (adminDetails.value) return
  adminDetailsError.value = ''
  try {
    adminDetails.value = await api.adminConfig()
  } catch (failure) {
    adminDetailsError.value = failure.message
  }
}

function formatTime(value) {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString('zh-CN', { hour12: false })
}

onMounted(() => {
  loadHistory()
  loadAdminDetails()
})
watch(activeTab, tab => {
  if (tab === 'a1') loadHistory()
  if (tab === 'a3') loadAdminDetails()
})
watch(() => props.session?.revision, () => {
  if (activeTab.value === 'a1') loadHistory()
})
</script>

<template>
  <section aria-labelledby="admin-heading">
    <div class="view-head">
      <div><h1 id="admin-heading">后台管理</h1><p>查看本场真实数据、项目题库、模型配置与调用日志。</p></div>
      <button v-if="session" class="btn line sm" :disabled="busy" @click="emit('refresh')">刷新会话</button>
    </div>

    <div v-if="error" class="alert" role="alert">{{ error }}</div>
    <div class="admin-wrap">
      <nav class="side" aria-label="后台管理">
        <button v-for="tab in tabs" :key="tab.id" type="button" :class="{ active: activeTab === tab.id }"
          :aria-current="activeTab === tab.id ? 'page' : undefined" @click="activeTab = tab.id">{{ tab.label }}</button>
      </nav>
      <div class="admin-main">
        <template v-if="activeTab === 'a1'">
          <div class="grid4">
            <div v-for="stat in stats" :key="stat.label" class="stat">
              <strong>{{ stat.value }}</strong><div>{{ stat.label }}</div><small>{{ stat.detail }}</small>
            </div>
          </div>
          <section class="card section-gap">
            <h2>本次会话</h2>
            <p v-if="!session" class="hint">开始一场面试后，这里会显示本场的模型和工具调用。</p>
            <template v-else>
              <div class="grid4">
                <div v-for="stat in activity" :key="stat.label" class="stat">
                  <strong>{{ stat.value }}</strong><div>{{ stat.label }}</div><small>{{ stat.detail }}</small>
                </div>
              </div>
              <p>{{ session.role }} · {{ session.industry }} · {{ session.total_questions }} 道主问题 · {{ phases[session.phase] }}</p>
              <p v-if="session.partial_score != null">当前加权总分 {{ session.partial_score }} / 5</p>
              <p v-if="session.report">最终得分 {{ session.report.overall_score }} / 5 · {{ session.report.verdict }}</p>
              <details v-if="session.report">
                <summary>查看能力维度实测</summary>
                <ul class="clean">
                  <li v-for="(score, name) in session.report.dimensions" :key="name">{{ name }} · {{ score }} / 5</li>
                </ul>
              </details>
              <div v-if="session.turns.length" class="table-wrap section-gap">
                <table>
                  <thead><tr><th>题号</th><th>面试官</th><th>考察能力</th><th>得分</th></tr></thead>
                  <tbody>
                    <tr v-for="(turn, index) in session.turns" :key="index">
                      <td>{{ turn.slot_index + 1 }}{{ turn.is_followup ? ' · 追问' : '' }}</td>
                      <td>{{ config?.agents[turn.agent] }}</td><td>{{ turn.competency }}</td><td>{{ turn.score.overall }} / 5</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </template>
          </section>
          <section class="card section-gap">
            <div class="row">
              <h2>最近面试记录</h2>
              <span class="spacer"></span>
              <button class="btn line sm" :disabled="historyBusy" @click="loadHistory">
                {{ historyBusy ? '读取中…' : '刷新历史' }}
              </button>
            </div>
            <p v-if="historyError" class="hint">{{ historyError }}</p>
            <p v-else-if="!history.length" class="hint">
              {{ historyStorage === 'none'
                ? '当前未配置持久化存储，历史记录不会保存。'
                : '完成或开始一场面试后，这里会显示最近记录。' }}
            </p>
            <div v-else class="table-wrap">
              <table>
                <thead>
                  <tr><th>开始时间</th><th>岗位</th><th>行业</th><th>进度</th><th>总分</th><th>结论</th><th>状态</th></tr>
                </thead>
                <tbody>
                  <tr v-for="item in history" :key="item.id">
                    <td class="nowrap">{{ formatTime(item.created_at) }}</td>
                    <td>{{ item.role || '未填写' }}</td>
                    <td>{{ item.industry || '通用' }}</td>
                    <td>{{ item.answered }} / {{ item.total_questions }}</td>
                    <td>{{ item.overall_score != null ? item.overall_score + ' / 5' : '—' }}</td>
                    <td>{{ item.verdict || '—' }}</td>
                    <td>{{ phases[item.phase] || item.phase }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <p class="hint">数据来自 Python 服务的持久化存储；在 Streamlit 或 Vercel 端的面试都会写进同一份历史。</p>
          </section>
        </template>

        <section v-else-if="activeTab === 'a2'" class="card">
          <h2>题库管理</h2>
          <div class="row filters">
            <select v-model="filters.industry" aria-label="按行业筛选">
              <option value="">全部行业</option>
              <option v-for="industry in bank.industries" :key="industry">{{ industry }}</option>
            </select>
            <select v-model="filters.agent" aria-label="按角色筛选">
              <option value="">全部角色</option>
              <option v-for="(agent, id) in config?.agents" :key="id" :value="id">{{ agent }}</option>
            </select>
            <input v-model="filters.keyword" type="text" aria-label="搜索题目关键词" placeholder="搜索题目关键词" />
            <span class="spacer"></span>
            <button class="btn ghost sm" :disabled="!filtered.length" @click="exportQuestions">导出筛选结果</button>
          </div>
          <div class="table-wrap section-gap">
            <table>
              <thead><tr><th>题号</th><th>行业</th><th>角色</th><th>题面</th><th>能力标签</th></tr></thead>
              <tbody>
                <tr v-for="item in visibleQuestions" :key="item.id">
                  <td class="nowrap">{{ item.id }}</td><td>{{ item.industry }}</td>
                  <td><span class="pill" :class="item.agent">{{ config?.agents[item.agent] }}</span></td>
                  <td>{{ item.text }}</td><td>{{ item.competencies.join(' / ') }}</td>
                </tr>
                <tr v-if="!filtered.length"><td colspan="5" class="hint">没有匹配的题目。</td></tr>
              </tbody>
            </table>
          </div>
          <div class="row field-actions">
            <span class="hint" aria-live="polite">匹配 {{ filtered.length }} / {{ bank.questions.length }} 题 · {{ page }} / {{ totalPages }} 页</span>
            <span class="spacer"></span>
            <button class="btn line sm" :disabled="page === 1" @click="page--">上一页</button>
            <button class="btn line sm" :disabled="page === totalPages" @click="page++">下一页</button>
          </div>
        </section>

        <section v-else-if="activeTab === 'a3'" class="card">
          <h2>系统配置</h2>
          <p v-if="!config" class="hint">正在等待 Python 服务返回配置。</p>
          <template v-else>
            <p class="hint">显示 Python 服务的当前配置。模型设置通过项目根目录的 .env 修改。</p>
            <div class="grid2 section-gap">
              <dl class="settings-list">
                <div v-for="[label, value] in modelSettings" :key="label"><dt>{{ label }}</dt><dd>{{ value }}</dd></div>
              </dl>
              <dl class="settings-list">
                <div v-for="[label, value] in interviewSettings" :key="label"><dt>{{ label }}</dt><dd>{{ value }}</dd></div>
              </dl>
            </div>
            <p v-if="adminDetailsError" class="hint" role="alert">{{ adminDetailsError }}</p>
            <details>
              <summary>查看 Prompt 模板</summary>
              <label for="prompt-template" class="fld">选择模板</label>
              <select id="prompt-template" v-model="selectedPrompt">
                <option v-for="name in Object.keys(adminDetails?.prompts ?? {})" :key="name">{{ name }}</option>
              </select>
              <pre class="multiline">{{ adminDetails?.prompts?.[selectedPrompt] }}</pre>
            </details>
            <details>
              <summary>查看行业自动识别关键词</summary>
              <ul class="clean">
                <li v-for="(keywords, name) in (adminDetails?.industry_keywords ?? {})" :key="name">{{ name }} · {{ keywords.join('、') }}</li>
              </ul>
            </details>
          </template>
        </section>

        <section v-else class="card">
          <div class="row">
            <h2>运行日志</h2><span class="spacer"></span>
            <select v-model="logLevel" class="log-filter" aria-label="日志级别">
              <option value="">全部级别</option><option>INFO</option><option>WARN</option><option>ERROR</option>
            </select>
          </div>
          <p v-if="session" class="hint">{{ session.logs.length }} 条记录 · 模型调用 {{ metrics.llm_calls }} 次 · 工具调用 {{ metrics.tool_calls }} 次</p>
          <div class="log section-gap">
            <p v-if="!visibleLogs.length">暂无符合条件的日志。</p>
            <div v-for="(entry, index) in visibleLogs" :key="index">
              <time>{{ entry.time }}</time> <span :class="entry.level.toLowerCase()">{{ entry.level }}</span>
              {{ entry.message }} <span v-if="entry.duration_ms != null">· {{ entry.duration_ms }} ms</span>
            </div>
          </div>
          <p class="hint">日志只记录本场面试的模型和工具调用。</p>
        </section>
      </div>
    </div>
  </section>
</template>
