<script setup>
import {ref} from "vue";
import SceneReview from "./SceneReview.vue";
const props=defineProps(["post","mode","chapter"]);
const sample="广播室里只剩下许禾。她将钥匙还给了林叔。林叔转身离开了广播室。";
const source=ref(sample),draft=ref("许禾把钥匙递回去。林叔还站在窗边等着她。");
const result=ref(),error=ref(""),pending=ref(false),choice=ref(-1);
const names=["第一稿","第二稿","第三稿","都不满意"];
const arms={A:"手写甲",B:"手写乙",C:"手写丙",none:"都不满意"};
async function run(path){
  if(pending.value)return;
  pending.value=true;error.value="";
  try{
    const data=path==="inspect"?{text:source.value,draft:draft.value,chapter:props.chapter}:
      path==="vote"?{token:result.value.token,choice:choice.value}:{};
    result.value=await props.post(path,data);
    choice.value=-1
  }catch(e){error.value=e.message}finally{pending.value=false}
}
</script>
<template>
<div class="lab">
<section v-if="mode==='inspect'">
<h3>连续性检查 · 本地演示</h3>
<p>已填入原创例子。也可粘贴当前作品第 {{chapter}} 章的前文和待查草稿。仅在本地核对，关闭后不保存。</p>
<label>截点之前<textarea v-model="source" @input="result=null" maxlength="4000" rows="4"/></label>
<label>待查草稿<textarea v-model="draft" @input="result=null" maxlength="5000" rows="4"/></label>
<button :disabled="pending||!source.trim()||!draft.trim()" @click="run('inspect')">本地检查</button>
<SceneReview :review="result"/>
</section>
<section v-else>
<h3>界面演练 · 12 组独立原创短例</h3>
<template v-if="!result"><p>三稿均为手写备选，与历史模型评分无关。先读三份乱序稿件，再选最想保留的一份。共用一份本地记录，不采集姓名。提交后不可修改，全部完成再揭晓组别。关闭后可继续。</p>
<button :disabled="pending" @click="run('ballot')">开始或继续盲评</button></template>
<template v-else-if="result.count<12">
<p>已完成 {{result.count}} / 12　·　第 {{result.chapter}} 章</p>
<details><summary>展开两段旧稿</summary><p v-for="s in result.samples" :key="s" class="prose">{{s}}</p></details>
<p class="prose">{{result.text}}</p>
<div class="grid"><article v-for="(s,i) in result.drafts" :key="s"><b>{{names[i]}}</b><p class="prose">{{s}}</p></article></div>
<div class="vote"><button v-for="(name,i) in names" :key="name" :aria-pressed="choice===i" @click="choice=i">{{name}}</button>
<button :disabled="pending||choice<0" @click="run('vote')">确认提交</button></div>
</template>
<template v-else>
<h3>12 / 12 · 你的选择</h3>
<p v-for="(name,key) in arms" :key="key">{{key}}　{{name}}　{{result.tally[key]||0}} 票</p>
<p v-for="(v,i) in result.votes" :key="i">第 {{v.chapter}} 章　展示顺序 {{result.orders[i]}}　选择 {{arms[v.answer]}}</p>
</template>
</section>
<p role="status">{{error}}</p>
</div>
</template>
<style scoped>
.lab{padding:18px;background:white;border-radius:12px;color:#173e39}
textarea{box-sizing:border-box;display:block;width:100%;border:1px solid #bcd0c6;border-radius:8px;padding:12px;font:inherit;margin:6px 0 14px}
button{font:inherit;padding:8px 14px;border-radius:8px;color:white;background:#165e52;border:none;cursor:pointer}
button:disabled{opacity:.5}button[aria-pressed=true]{background:#ad541a}
.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
article{border-radius:9px;background:#eff5f2;padding:12px}
.prose{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.95}
.vote{display:flex;gap:8px;flex-wrap:wrap;margin-top:16px}summary{cursor:pointer}
@media(max-width:750px){.grid{grid-template-columns:1fr}}
</style>