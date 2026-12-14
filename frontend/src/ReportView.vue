<script setup>
import { computed, ref, watch } from 'vue'
import { api } from './api.js'
import { download } from './files.js'
import TurnDetails from './TurnDetails.vue'

const props = defineProps({
  session: { type: Object, required: true },
  interviewId: { type: String, required: true },
  agents: { type: Object, required: true },
  busy: Boolean,
})
const emit = defineEmits(['retry', 'reset'])
const exportBusy = ref('')
const exportError = ref('')
const preview = ref('')
const report = computed(() => props.session.report)
const advice = computed(() => [
  { title: '你的优势', items: report.value.strengths },
  { title: '待改进', items: report.value.improvements },
  { title: '行动清单', items: report.value.action_plan },
].filter(section => section.items?.length))
const axes = computed(() => props.session.radar.map((axis, index, all) => ({
  ...axis,
  measured: report.value.dimensions[axis.competency],
  angle: index * 2 * Math.PI / all.length - Math.PI / 2,
})))

const series = [
  { name: '岗位要求', key: 'required', color: '#D9A441' },
  { name: '简历评估', key: 'resume', color: '#2E5EAA' },
  { name: '面试实测', key: 'measured', color: '#3B8C6E' },
]

function point(angle, radius) {
  return [180 + Math.cos(angle) * radius, 135 + Math.sin(angle) * radius]
}

function polygon(radiusFor) {
  return axes.value.map(axis => point(axis.angle, radiusFor(axis)).join(',')).join(' ')
}

watch(report, () => { preview.value = '' })

async function fetchReport(format, showPreview = false) {
  exportBusy.value = showPreview ? 'preview' : format
  exportError.value = ''
  try {
    const file = await api.report(props.interviewId, format)
    if (showPreview) preview.value = await file.text()
    else download('面试复盘报告.' + format, file)
  } catch (failure) {
    exportError.value = failure.message
  } finally {
    exportBusy.value = ''
  }
}
</script>

<template>
  <div aria-label="面试复盘报告">
    <div class="grid3" aria-label="报告摘要">
      <div class="metric"><strong>{{ report.overall_score }}</strong><div>加权总分 / 5</div></div>
      <div class="metric"><strong>{{ session.turns.length }}</strong><div>作答轮次（含追问）</div></div>
      <div class="metric"><strong class="verdict">{{ report.verdict }}</strong><div>面试结论</div></div>
    </div>
    <div class="grid2 section-gap">
      <section class="card">
        <h2>能力缺口雷达</h2>
        <svg v-if="axes.length >= 3" class="radar" viewBox="0 0 360 270" role="img"
          aria-label="岗位要求、简历评估与面试实测雷达图">
          <polygon v-for="level in [1, 2, 3, 4, 5]" :key="level" :points="polygon(() => level * 18)"
            fill="none" stroke="#D5DDE8" />
          <g v-for="axis in axes" :key="axis.competency">
            <line x1="180" y1="135" :x2="point(axis.angle, 90)[0]" :y2="point(axis.angle, 90)[1]" stroke="#D5DDE8" />
            <text :x="point(axis.angle, 111)[0]" :y="point(axis.angle, 111)[1] + 4">{{ axis.competency }}</text>
          </g>
          <polygon v-for="line in series" :key="line.key" :points="polygon(axis => (axis[line.key] ?? 0) * 18)"
            :stroke="line.color" :fill="line.color" fill-opacity=".12" stroke-width="2"
            :stroke-dasharray="line.key === 'required' ? '5 3' : undefined" />
        </svg>
        <div v-if="axes.length >= 3" class="legend">
          <span v-for="line in series" :key="line.key"><i :style="{ background: line.color }"></i>{{ line.name }}</span>
        </div>
        <details v-if="axes.length" :open="axes.length < 3">
          <summary>查看各项能力得分</summary>
          <ul class="clean">
            <li v-for="axis in axes" :key="axis.competency">
              {{ axis.competency }} · 岗位 {{ axis.required }}，简历 {{ axis.resume }}，实测 {{ axis.measured ?? '未考察' }}
            </li>
          </ul>
        </details>
        <p v-else class="hint">暂无能力雷达数据。</p>
      </section>

      <section class="card">
        <h2>{{ report.cross_exam ? '交叉拷问' : '面试概况' }}</h2>
        <p class="hint">{{ session.role }} · {{ session.industry }} · {{ session.total_questions }} 道主问题</p>
        <template v-if="report.cross_exam">
          <p>{{ report.cross_exam.question }}</p>
          <div class="table-wrap">
            <table>
              <thead><tr><th>视角</th><th>得分</th><th>评语</th></tr></thead>
              <tbody>
                <tr v-for="(score, agent) in report.cross_exam.scores" :key="agent">
                  <td class="nowrap">{{ agents[agent] }}</td><td>{{ score.overall }}</td><td>{{ score.comment }}</td>
                </tr>
                <tr><td><strong>综合中位数</strong></td><td><strong>{{ report.cross_exam.merged.overall }}</strong></td><td>合并三个视角的评分</td></tr>
              </tbody>
            </table>
          </div>
        </template>
        <div v-if="report.warnings?.length" class="alert">
          <strong>需要优先补强的能力</strong>
          <ul class="clean"><li v-for="warning in report.warnings" :key="warning">{{ warning }}</li></ul>
        </div>
      </section>
    </div>

    <div v-if="advice.length" class="grid3">
      <section v-for="section in advice" :key="section.title" class="card">
        <h2>{{ section.title }}</h2>
        <ul class="clean"><li v-for="item in section.items" :key="item">{{ item }}</li></ul>
      </section>
    </div>
    <section v-if="report.sample_answer" class="card">
      <h2>参考答案示范</h2>
      <p class="multiline">{{ report.sample_answer }}</p>
    </section>
    <section v-if="!session.has_narrative" class="card">
      <h2>复盘结论待生成</h2>
      <p>{{ session.error || '评分已经完成，可以重试生成文字结论。' }}</p>
      <button class="btn primary section-gap" :disabled="busy || Boolean(exportBusy)" @click="emit('retry')">重新生成复盘结论</button>
    </section>

    <section class="card">
      <h2>逐题复盘</h2>
      <TurnDetails v-for="(turn, index) in session.turns" :key="index" :turn="turn" :agent="agents[turn.agent]" />
    </section>
    <div class="card">
      <div class="row">
        <button class="btn ghost" :disabled="busy || Boolean(exportBusy)" @click="fetchReport('md')">
          {{ exportBusy === 'md' ? '正在生成 Markdown…' : '下载复盘报告（Markdown）' }}
        </button>
        <button class="btn ghost" :disabled="busy || Boolean(exportBusy)" @click="fetchReport('pdf')">
          {{ exportBusy === 'pdf' ? '正在生成 PDF…' : '下载复盘报告（PDF）' }}
        </button>
        <button class="btn line" :disabled="busy || Boolean(exportBusy)" @click="preview ? preview = '' : fetchReport('md', true)">
          {{ preview ? '收起完整报告' : '查看完整报告' }}
        </button>
        <span class="spacer"></span>
        <button class="btn line" :disabled="busy || Boolean(exportBusy)" @click="emit('reset')">再面一次</button>
      </div>
      <p class="hint">「再面一次」会结束当前会话并清除报告数据，需要保留报告请先下载。</p>
      <p v-if="exportError" class="alert" role="alert">{{ exportError }}</p>
      <pre v-if="preview" class="multiline markdown-preview">{{ preview }}</pre>
    </div>
  </div>
</template>
