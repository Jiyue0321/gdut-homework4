<script setup>
defineProps({ turn: { type: Object, required: true }, agent: String })
</script>

<template>
  <article class="turn">
    <div class="row">
      <span class="pill" :class="turn.agent">{{ agent }}</span>
      <span>第 {{ turn.slot_index + 1 }} 题<span v-if="turn.is_followup"> · 追问</span></span>
      <span class="spacer"></span><strong>{{ turn.score.overall }} / 5</strong>
    </div>
    <p>{{ turn.question }}</p>
    <details>
      <summary>查看作答、评分依据与评语</summary>
      <p class="multiline"><strong>回答</strong> {{ turn.answer }}</p>
      <p><strong>考察能力</strong> {{ turn.competency }}</p>
      <ul class="clean">
        <li v-for="(value, name) in turn.score.dimensions" :key="name">{{ name }} · {{ value }} / 5</li>
      </ul>
      <p><strong>评分依据</strong> {{ turn.score.evidence || '未摘录' }}</p>
      <p><strong>评语</strong> {{ turn.score.comment }}</p>
    </details>
  </article>
</template>
