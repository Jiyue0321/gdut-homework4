<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { api } from './api.js'
import { sampleJd, sampleResume } from './samples.js'
import ReportView from './ReportView.vue'
import TurnDetails from './TurnDetails.vue'
import { useRecorder } from './useRecorder.js'
import { useSpeech } from './useSpeech.js'

const props = defineProps({
  sampleOnLoad: Boolean,
  industries: { type: Array, required: true },
  config: Object,
  session: Object,
  interviewId: String,
  busy: String,
  error: String,
  canRefresh: Boolean,
})
const emit = defineEmits(['start', 'answer', 'retry', 'reset', 'refresh'])
const form = reactive({
  resume: props.sampleOnLoad ? sampleResume : '',
  jd: props.sampleOnLoad ? sampleJd : '',
  role: '',
  industry: '自动',
})
const files = reactive({ resume: '', jd: '' })
const importError = reactive({ resume: '', jd: '' })
const imports = [
  { key: 'resume', title: '个人简历', label: '简历正文', sample: sampleResume, button: '简历' },
  { key: 'jd', title: '目标岗位', label: '岗位 JD 正文', sample: sampleJd, button: 'JD' },
]
const loadingFile = ref('')
const answer = ref('')
const answerInput = ref(null)
const heading = ref(null)
const ready = computed(() => Boolean(form.resume.trim() && form.jd.trim()))
const step = computed(() => props.session?.report ? 3 : props.session ? 2 : 1)
const steps = ['录入简历与 JD', '模拟面试进行', '复盘报告']
const voiceEnabled = computed(() => Boolean(props.config?.voice?.enabled))
const {
  recording, transcribing, seconds, notice: voiceNotice, toggle: toggleRecording,
} = useRecorder({
  onText: text => {
    if (text) answer.value = answer.value ? `${answer.value.trimEnd()} ${text}` : text
  },
})
const { speaking, toggle: toggleReading, stop: stopReading } = useSpeech(props.config?.voice?.language)

async function importFile(key, event) {
  const file = event.target.files[0]
  event.target.value = ''
  if (!file) return
  loadingFile.value = key
  importError[key] = ''
  try {
    if (file.size > 10 * 1024 * 1024) throw new Error('文件不能超过 10 MB。')
    const result = await api.extract(file)
    form[key] = result.text
    files[key] = file.name
  } catch (failure) {
    importError[key] = failure.message
  } finally {
    loadingFile.value = ''
  }
}

function fillSample({ key, sample }) {
  form[key] = sample
  files[key] = ''
  importError[key] = ''
  if (key === 'jd' && !form.role) form.role = '后端开发实习生'
}

watch(() => props.session?.turns.length, (count, before) => {
  if (count === undefined || (before !== undefined && count > before)) answer.value = ''
  if (props.session?.question && !props.session.error && count !== before) {
    answerInput.value?.focus({ preventScroll: true })
  }
}, { flush: 'post' })

watch(step, (current, previous) => {
  if (current === 1 && previous === 3) {
    Object.assign(form, { resume: '', jd: '', role: '', industry: '自动' })
    Object.assign(files, { resume: '', jd: '' })
    Object.assign(importError, { resume: '', jd: '' })
  }
  window.scrollTo(0, 0)
  if (current !== 2) stopReading()
  if (current !== 2) heading.value?.focus({ preventScroll: true })
}, { flush: 'post' })
</script>

<template>
  <section aria-labelledby="interview-heading">
    <div class="view-head">
      <div>
        <h1 id="interview-heading" ref="heading" tabindex="-1">模拟面试</h1>
        <p>录入简历与 JD，完成三位 AI 面试官的提问，查看你的复盘报告。</p>
      </div>
    </div>

    <ol class="steps" aria-label="面试步骤">
      <li v-for="(label, index) in steps" :key="label" class="step"
        :class="{ active: step === index + 1, done: step > index + 1 }"
        :aria-current="step === index + 1 ? 'step' : undefined">
        <span class="n">{{ index + 1 }}</span>{{ label }}
      </li>
    </ol>

    <p v-if="busy" class="card status-message" role="status">{{ busy }}</p>
    <div v-if="error" class="card row alert" role="alert">
      <span>{{ error }}</span>
      <button v-if="canRefresh" type="button" class="btn line sm" :disabled="Boolean(busy)" @click="emit('refresh')">刷新会话</button>
    </div>

    <form v-if="step === 1" @submit.prevent="emit('start', { ...form })">
      <div class="grid2">
        <section v-for="input in imports" :key="input.key" class="card">
          <h2>{{ input.title }}</h2>
          <label class="fld" :for="input.key">{{ input.label }}</label>
          <textarea :id="input.key" v-model="form[input.key]" :disabled="Boolean(busy || loadingFile === input.key)"
            :placeholder="'粘贴' + input.label + '，或上传 PDF / TXT / Markdown'"></textarea>
          <div class="row field-actions">
            <button type="button" class="btn ghost sm" :disabled="Boolean(busy || loadingFile === input.key)" @click="fillSample(input)">
              填入示例{{ input.key === 'jd' ? ' JD' : '简历' }}
            </button>
            <label class="btn line sm file-upload" :class="{ disabled: busy || loadingFile }">
              {{ loadingFile === input.key ? '正在解析…' : '导入 ' + input.button + ' 文件' }}
              <input type="file" accept=".pdf,.txt,.md,.markdown" :disabled="Boolean(busy || loadingFile)"
                @change="importFile(input.key, $event)" />
            </label>
            <span class="spacer"></span><span class="hint">{{ form[input.key].length }} 字</span>
          </div>
          <p v-if="files[input.key]" class="hint">已导入 {{ files[input.key] }}</p>
          <p v-if="importError[input.key]" class="alert" role="alert">{{ importError[input.key] }}</p>
          <div v-if="input.key === 'jd'" class="grid2 compact-grid">
            <div>
              <label class="fld" for="role-title">岗位名称</label>
              <input id="role-title" v-model="form.role" type="text" placeholder="例如：后端开发实习生" maxlength="100" :disabled="Boolean(busy)" />
            </div>
            <div>
              <label class="fld" for="industry">目标行业</label>
              <select id="industry" v-model="form.industry" :disabled="Boolean(busy)">
                <option>自动</option>
                <option v-for="industry in industries" :key="industry">{{ industry }}</option>
              </select>
            </div>
          </div>
        </section>
      </div>
      <div class="card row">
        <div>
          <strong v-if="config && !config.configured" class="text-muted">请在项目根目录的 .env 配置 OPENAI_API_KEY 并重启 Python 服务。</strong>
          <strong v-else :class="ready ? 'text-green' : 'text-muted'">
            {{ ready ? '信息已就绪，可以开始面试' : '填写简历和 JD 后即可开始面试' }}
          </strong>
          <div class="hint">单个文件最多 10 MB。开始后，简历、JD 和作答会用于模型分析。</div>
          <div v-if="config?.storage === 'turso'" class="hint">面试记录和作答会保存到共享后台。公开演示请使用示例资料，勿填写敏感信息。</div>
        </div>
        <span class="spacer"></span>
        <button class="btn primary" :disabled="!ready || !config?.configured || Boolean(busy || loadingFile)" type="submit">开始面试</button>
      </div>
    </form>

    <template v-else-if="step === 2">
      <form class="card" @submit.prevent="emit('answer', answer)">
        <div class="row">
          <strong>面试进度</strong><span class="spacer"></span>
          <span class="hint">{{ session.industry }} · {{ session.question ? '第 ' + (session.question_index + 1) : '已答 ' + session.question_index }} / {{ session.total_questions }} 题</span>
        </div>
        <div class="progress" role="progressbar" aria-label="面试进度" :aria-valuenow="session.question_index"
          :aria-valuemin="0" :aria-valuemax="session.total_questions">
          <span :style="{ width: session.question_index / Math.max(1, session.total_questions) * 100 + '%' }"></span>
        </div>
        <template v-if="session.question">
          <div :key="session.question.text" class="qcard">
            <div class="row hint">
              <span class="pill" :class="session.current_agent">{{ config?.agents[session.current_agent] }}</span>
              <span v-if="session.is_followup" class="pill warn">追问</span>
              <span>考察能力 · {{ session.question.competency }}</span>
            </div>
            <p class="question">{{ session.question.text }}</p>
            <details>
              <summary>本题考察什么</summary>
              <ul class="clean"><li v-for="item in session.question.rubric.criteria" :key="item">{{ item }}</li></ul>
              <p><strong>优秀回答</strong> {{ session.question.rubric.good_looks_like }}</p>
            </details>
          </div>
          <label class="fld" for="answer">你的回答</label>
          <div v-if="voiceEnabled" class="row field-actions">
            <button class="btn line sm" type="button" @click="toggleReading(session.question.text)">
              {{ speaking ? '停止朗读' : '朗读题目' }}
            </button>
            <button class="btn line sm" type="button" :disabled="Boolean(busy) || transcribing"
              @click="toggleRecording">
              {{ recording ? `停止录音 ${seconds}s` : transcribing ? '正在识别…' : '语音作答' }}
            </button>
            <span v-if="voiceNotice" class="hint">{{ voiceNotice }}</span>
            <span v-else class="hint">语音会被转成文字，可继续编辑后再提交。</span>
          </div>
          <textarea id="answer" ref="answerInput" v-model="answer" class="answer" :disabled="Boolean(busy)"
            placeholder="结合具体项目，说明你采取的行动和取得的结果"></textarea>
        </template>
        <p v-if="session.error" class="alert" role="alert">{{ session.error }}</p>
        <div class="row field-actions">
          <button v-if="session.question" class="btn primary" type="submit" :disabled="Boolean(busy)">提交回答</button>
          <button v-else-if="session.error" class="btn primary" type="button" :disabled="Boolean(busy)" @click="emit('retry')">重试当前步骤</button>
          <span v-if="session.question" class="hint">至少 8 个字。追问沿用当前题号。</span>
          <span class="spacer"></span>
          <button class="btn line sm" type="button" :disabled="Boolean(busy)" @click="emit('reset')">返回录入</button>
        </div>
      </form>

      <section v-if="session.profile || session.gaps.length" class="card">
        <h2>简历与岗位分析</h2>
        <details v-if="session.profile">
          <summary>查看简历摘要与改进线索</summary>
          <p>{{ session.profile.summary }}</p>
          <ul class="clean"><li v-for="item in [...session.profile.highlights, ...session.profile.concerns]" :key="item">{{ item }}</li></ul>
        </details>
        <details v-if="session.gaps.length">
          <summary>查看岗位能力缺口</summary>
          <ul class="clean"><li v-for="item in session.gaps" :key="item.competency">{{ item.competency }} · 差距 {{ item.gap }} 分 · 优先级 {{ item.priority }}</li></ul>
        </details>
      </section>

      <section class="card">
        <h2>已答轮次</h2>
        <p v-if="!session.turns.length" class="hint">暂无作答记录。</p>
        <TurnDetails v-for="(turn, index) in session.turns" :key="index" :turn="turn" :agent="config?.agents[turn.agent]" />
      </section>
    </template>

    <ReportView v-else :session="session" :interview-id="interviewId" :agents="config?.agents ?? {}"
      :busy="Boolean(busy)" @retry="emit('retry')" @reset="emit('reset')" />
  </section>
</template>
