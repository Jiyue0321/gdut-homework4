<script setup>
const stages = [
  { name: '录入简历与 JD', detail: '粘贴文字或导入文件' },
  { name: '模拟面试', detail: '逐题作答、追问与评分' },
  { name: '复盘报告', detail: '能力得分、改进建议与导出' },
  { name: '再面一次', detail: '结束会话并回到录入页' },
]
const rules = [
  ['开始面试', '填写有效的简历与岗位 JD 后，可以开始面试。'],
  ['示例填充', '可一键填入示例简历或岗位 JD。'],
  ['文件导入', 'PDF、TXT、Markdown 文件不超过 10 MB。导入的文字可以编辑。'],
  ['提交回答', '回答至少 8 个字。服务端会过滤典型的系统反馈。'],
  ['自适应追问', 'AI 面试官根据回答决定是否追问，每道主问题最多追问一次。'],
  ['面试进度', '显示当前主问题和总题数，默认 6 题。'],
  ['展开详情', '当前题可展开考察要点，已答题可展开评分依据。'],
  ['报告下载', 'Markdown 和 PDF 共用页面报告中的评分与建议。'],
  ['失败重试', '出题或生成复盘失败时，可以从当前阶段重试。'],
  ['再面一次', '复盘后可以清空本场面试并重新录入。'],
]
</script>

<template>
  <section aria-labelledby="rules-heading">
    <div class="view-head">
      <div><h1 id="rules-heading">交互与规则说明</h1><p>查看面试流程、提交规则和后台数据范围。</p></div>
    </div>
    <section class="card">
      <h2>页面流转</h2>
      <ol class="flow">
        <li v-for="(stage, index) in stages" :key="stage.name" class="node">
          {{ index + 1 }}. {{ stage.name }}<small class="hint">{{ stage.detail }}</small>
        </li>
      </ol>
    </section>
    <div class="grid2">
      <section class="card">
        <h2>交互规则</h2>
        <div class="table-wrap">
          <table>
            <thead><tr><th>交互</th><th>规则与反馈</th></tr></thead>
            <tbody>
              <tr v-for="[label, detail] in rules" :key="label"><th scope="row" class="nowrap">{{ label }}</th><td>{{ detail }}</td></tr>
            </tbody>
          </table>
        </div>
      </section>
      <section class="card">
        <h2>面试数据</h2>
        <ul class="clean">
          <li>Python 面试引擎分析简历与 JD，结合题库让三位 AI 面试官出题、追问并评分。</li>
          <li>复盘雷达图展示岗位要求、简历评估和面试实测得分。</li>
          <li>后台题库可以按行业、面试官角色和关键词筛选，并导出筛选结果。</li>
          <li>刷新本标签页可恢复已提交的进度。未提交的文字会丢失，未启用持久化时服务重启后需重新开始。</li>
          <li>启用持久化后，后台可查询面试历史、逐题作答和调用日志。公开演示请使用示例资料，避免输入个人隐私。</li>
          <li>简历和 JD 由 Python 服务解析。扫描版 PDF 需要先识别文字。</li>
        </ul>
      </section>
    </div>
  </section>
</template>
