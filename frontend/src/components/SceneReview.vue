<script setup>
defineProps(["review"]);
</script>
<template>
<section v-if="review" class="review">
  <h3>连续性检查 · {{review.alerts.length}} 处待复核</h3>
  <small>本地规则核对 {{review.states.length}} 条动作状态与重复长句。可能漏报或误报，正文不会被改写。</small>
  <div v-for="(hit,i) in review.alerts" :key="i" class="hit">
    <b>{{hit.reason}}</b>
    <p>草稿 · 第 {{hit.start+1}} 字起</p><blockquote>{{hit.sentence}}</blockquote>
    <p v-if="hit.evidence.kind==='book'">原文 · 第 {{hit.evidence.chapter}} 章 · {{hit.evidence.block}} · 全书第 {{hit.evidence.offset+1}} 字起</p>
    <p v-else>粘贴素材 · 第 {{hit.evidence.start+1}} 字起</p>
    <blockquote>{{hit.evidence.quote}}</blockquote>
  </div>
  <details v-if="review.states.length"><summary>查看状态与出处</summary>
  <p v-for="s in review.states" :key="s.id"><b>{{s.entity}} · {{s.label}}</b> {{s.holder||s.location}}　{{s.evidence.block||'粘贴素材'}}<br>{{s.evidence.quote}}</p></details>
  <p v-if="!review.alerts.length">本次未命中规则。请另行核对人物所知、隐含动作与因果关系。</p>
</section>
</template>
<style scoped>
.review{background:white;padding:16px;border-radius:12px;margin:10px 0;color:#22443d}
.hit{margin-top:12px;background:#fff5e3;padding:14px;border-left:3px solid #c07b32}
.hit p,small{font-size:13px;color:#576961;margin:8px 0 2px}
blockquote{margin:0;line-height:1.8;white-space:pre-wrap}
summary{cursor:pointer;margin-top:10px}h3{margin:0}
</style>