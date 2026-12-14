<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { api } from './api.js'
import { download } from './files.js'
import { endedHere } from './useInterview.js'

const props = defineProps({
  industries: Array,
  phases: Object,
  agents: Object,
  interviewId: String,
  revision: Number,
  storage: String,
  unlocked: Boolean,
})

const limit = 8
const industry = ref('')
const phase = ref('')
const offset = ref(0)
const rows = ref([])
const total = ref(0)
const busy = ref(false)
const failure = ref('')
const stats = ref(null)
const statsError = ref('')
const peak = computed(() => Math.max(1, ...stats.value.by_day.map(day => day.count)))
const statsCards = computed(() => [
  ['累计面试', stats.value.total],
  ['已完成', stats.value.completed],
  ['完成率', (stats.value.completion_rate * 100).toFixed(1) + '%'],
  ['平均总分', stats.value.average_score == null ? '—' : stats.value.average_score + ' / 5'],
])

function formatTime(value) {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString('zh-CN', { hour12: false })
}

async function loadRows(next) {
  failure.value = ''
  try {
    const result = await api.history({ limit, offset: next, industry: industry.value, phase: phase.value })
    if (next > 0 && next >= result.total) {
      return loadRows(Math.max(0, Math.floor((result.total - 1) / limit) * limit))
    }
    rows.value = result.items
    total.value = result.total
    offset.value = next
  } catch (error) {
    failure.value = error.message
  }
}

async function loadStats() {
  statsError.value = ''
  try {
    stats.value = await api.stats()
  } catch (error) {
    stats.value = null
    statsError.value = error.message
  }
}

async function refresh(next = offset.value, includeStats = true) {
  if (busy.value || props.storage === 'none') return
  busy.value = true
  try {
    await Promise.all([loadRows(next), includeStats && loadStats()])
  } finally {
    busy.value = false
  }
}
onMounted(() => refresh())
watch(() => props.revision, (value, previous) => {
  if (previous != null && value !== previous) refresh()
})

// 公开演示只展示本标签页的操作入口。跨会话授权仍须由后端执行。
function canInspect(id) {
  return props.unlocked || props.interviewId === id || endedHere(id)
}

const dialog = ref(null)
const detail = ref(null)
const action = ref('')
const actionError = ref('')
const selected = ref(null)

async function run(name, task) {
  if (action.value) return
  action.value = name
  actionError.value = ''
  try {
    await task()
  } catch (error) {
    actionError.value = error.message
  } finally {
    action.value = ''
  }
}

function inspect(item) {
  selected.value = item
  detail.value = null
  dialog.value.showModal()
  run('正在读取详情…', async () => {
    detail.value = await api.historyDetail(item.id)
  })
}

function exportReport(format) {
  const id = selected.value.id
  run('正在生成报告…', async () => {
    const file = await api.historyReport(id, format)
    download(`面试复盘-${id.slice(0, 8)}.${format}`, file)
  })
}

function removeRecord() {
  const { id, role, created_at } = selected.value
  if (id === props.interviewId || !canInspect(id)) return
  if (!window.confirm(`永久删除 ${formatTime(created_at)} 的「${role || '未填写岗位'}」面试？问答、报告和日志也将删除，无法恢复。`)) return
  run('正在删除…', async () => {
    await api.deleteHistory(id)
    dialog.value.close()
    await refresh()
  })
}
</script>

<template>
  <section class="card section-gap" aria-labelledby="history-heading">
    <div class="row">
      <h2 id="history-heading">最近面试记录</h2>
      <span class="hint">{{ storage === 'turso' ? 'Turso 持久化存储' : storage === 'memory' ? '临时存储，重启后清空' : '' }}</span>
      <span class="spacer"></span>
      <button v-if="storage !== 'none'" class="btn line sm" :disabled="busy" @click="refresh()">
        {{ busy ? '读取中…' : '刷新历史' }}
      </button>
    </div>
    <p v-if="storage === 'none'" class="hint">当前未配置持久化存储，历史记录不会保存。</p>
    <template v-else>
      <p v-if="statsError" class="alert" role="alert">{{ statsError }}</p>
      <template v-if="stats">
        <div class="grid4 section-gap">
          <div v-for="[label, value] in statsCards" :key="label" class="stat">
            <strong>{{ value }}</strong><div>{{ label }}</div>
          </div>
        </div>
        <figure>
          <figcaption>近 7 天新增面试 <span class="hint">按 UTC 日期统计，含所有行业和阶段</span></figcaption>
          <ol class="trend">
            <li v-for="day in stats.by_day" :key="day.date">
              <b>{{ day.count }}</b>
              <span :style="{ height: (day.count / peak * 45) + 'px' }"></span>
              <time :datetime="day.date">{{ day.date.slice(5).replace('-', '/') }}</time>
            </li>
          </ol>
        </figure>
      </template>
      <div class="row filters section-gap">
        <select v-model="industry" aria-label="历史行业" :disabled="busy" @change="refresh(0, false)">
          <option value="">全部行业</option>
          <option v-for="name in industries" :key="name">{{ name }}</option>
        </select>
        <select v-model="phase" aria-label="历史阶段" :disabled="busy" @change="refresh(0, false)">
          <option value="">全部阶段</option>
          <option v-for="(name, key) in phases" :key="key" :value="key">{{ name }}</option>
        </select>
        <span v-if="!unlocked" class="hint">公开模式下，仅显示本标签页发起的面试详情。</span>
      </div>
      <p v-if="failure" class="alert" role="alert">{{ failure }}</p>
      <p v-else-if="!rows.length" class="hint">{{ busy ? '正在读取记录…' : '暂无符合条件的面试记录。' }}</p>
      <template v-else>
        <div class="table-wrap section-gap">
          <table>
            <thead>
              <tr><th>开始时间</th><th>岗位</th><th>行业</th><th>进度</th><th>总分</th><th>结论</th><th>状态</th><th>操作</th></tr>
            </thead>
            <tbody>
              <tr v-for="item in rows" :key="item.id">
                <td>{{ formatTime(item.created_at) }}</td>
                <td>{{ item.role || '未填写' }}</td>
                <td>{{ item.industry || '通用' }}</td>
                <td class="nowrap">{{ item.answered }} / {{ item.total_questions }}</td>
                <td class="nowrap">{{ item.overall_score != null ? item.overall_score + ' / 5' : '—' }}</td>
                <td>{{ item.verdict || '—' }}</td>
                <td>{{ phases[item.phase] || item.phase }}</td>
                <td><button v-if="canInspect(item.id)" class="btn line sm nowrap" :disabled="busy || !!action" @click="inspect(item)">详情</button>
                  <span v-else class="hint">—</span></td>
              </tr>
            </tbody>
          </table>
        </div>
        <div class="row field-actions">
          <span class="hint" aria-live="polite">共 {{ total }} 场 · 第 {{ offset / limit + 1 }} / {{ Math.ceil(total / limit) }} 页</span>
          <span class="spacer"></span>
          <button class="btn line sm" :disabled="busy || offset === 0" @click="refresh(offset - limit, false)">上一页</button>
          <button class="btn line sm" :disabled="busy || offset + limit >= total" @click="refresh(offset + limit, false)">下一页</button>
        </div>
      </template>
    </template>

    <dialog ref="dialog" class="card" aria-labelledby="detail-heading">
      <div class="row">
        <h2 id="detail-heading">{{ selected?.role || '未填写岗位' }} · 面试详情</h2>
        <span class="spacer"></span>
        <button class="btn line sm" @click="dialog.close()">关闭</button>
      </div>
      <p class="hint">{{ formatTime(selected?.created_at) }} · {{ phases[selected?.phase] }}</p>
      <p v-if="action" role="status">{{ action }}</p>
      <p v-if="actionError" class="alert" role="alert">{{ actionError }}</p>
      <template v-if="detail">
        <div class="row section-gap">
          <template v-if="detail.item.overall_score != null && !endedHere(detail.item.id)">
            <button class="btn ghost sm" :disabled="!!action" @click="exportReport('md')">下载 Markdown</button>
            <button class="btn ghost sm" :disabled="!!action" @click="exportReport('pdf')">下载 PDF</button>
          </template>
          <span class="spacer"></span>
          <button v-if="detail.item.id !== interviewId" class="btn line sm danger" :disabled="!!action" @click="removeRecord">删除记录</button>
          <span v-else class="hint">当前面试结束后才能删除。</span>
        </div>
        <p v-if="!detail.answers.length" class="hint">尚无作答。</p>
        <section v-for="(turn, index) in detail.answers" :key="index" class="turn">
          <div class="hint">第 {{ index + 1 }} 轮{{ turn.is_followup ? ' · 追问' : '' }} · {{ agents[turn.agent] || turn.agent }} · {{ turn.score }} / 5</div>
          <strong>{{ turn.question }}</strong>
          <p class="multiline">{{ turn.answer }}</p>
        </section>
        <details class="section-gap">
          <summary>调用日志（{{ detail.logs.length }}）</summary>
          <p v-if="detail.metrics">模型调用 {{ detail.metrics.llm_calls }} 次，失败 {{ detail.metrics.llm_errors }} 次 · 工具调用 {{ detail.metrics.tool_calls }} 次</p>
          <div v-if="detail.logs.length" class="log section-gap">
            <div v-for="(entry, index) in detail.logs" :key="index">
              <time>{{ entry.time }}</time> {{ entry.level }} {{ entry.message }}
            </div>
          </div>
        </details>
      </template>
    </dialog>
  </section>
</template>

<style scoped>
figure { margin: 16px 0; }
figcaption { font-weight: 600; }
figcaption span { margin-left: 8px; font-weight: normal; }
.trend { display: flex; list-style: none; margin: 8px 0; padding: 0; font-size: 12px; }
.trend li { flex: 1; display: grid; justify-items: center; align-content: end; color: var(--blue-dark); }
.trend span { width: min(60%, 44px); background: var(--blue); border-radius: 4px 4px 0 0; }
.trend time { width: 100%; text-align: center; border-top: 1px solid var(--line); color: var(--muted); }
dialog { width: min(680px, 95vw); max-height: 85vh; margin: auto; overflow-wrap: anywhere; color: var(--ink); }
dialog::backdrop { background: rgb(15 28 51 / 38%); }
.btn.danger { color: var(--red); }
</style>
