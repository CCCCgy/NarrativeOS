<script setup>
import {ref,onMounted,computed,watch} from "vue";
const props=defineProps(["book","chapter","review","busy","completed","facts","status"]);
const emit=defineEmits(["batch","pause","decide","locate","ask"]);
watch(()=>props.chapter,n=>{first.value=last.value=at.value=Math.max(1,n);snapshot.value=plan.value=null});
const first=ref(Math.max(1,props.chapter)),last=ref(first.value),plan=ref(),error=ref("");
const reports=ref([]),at=ref(first.value),snapshot=ref(),filter=ref(""),mode=ref("增量构建");
const queue=computed(()=>props.review.filter(f=>!filter.value||[f.subject,f.predicate,f.value].some(x=>x.includes(filter.value))));
const editing=ref(null);
function change(f){
  const {subject,predicate,value,kind,scope,block}=f;
  editing.value={subject,predicate,value,kind,scope,block};
  editingID.value=f.id
}
const editingID=ref("");
watch(()=>props.facts,()=>{snapshot.value=null;editingID.value=""});
watch(()=>props.completed,()=>{plan.value=null});
const label=f=>[f.subject,f.predicate,f.value].join(" · ");
async function get(path){
  const r=await fetch("/api/p3/"+path);
  if(!r.ok)throw Error("加载失败，请核对章节范围");
  return r.json();
}
async function estimate(){
  error.value="";plan.value=null;
  try{plan.value=await get("plan?book="+props.book+"&first="+first.value+"&last="+last.value)}
  catch(e){error.value=e.message}
}
async function run(){
  await estimate();
  if(!plan.value?.steps.length)return;
  if(plan.value.remaining<0.10){error.value="今日预算不足单次预留，请改日续跑";return}
  if(confirm("向 DeepSeek-V4.1-Flash 分批发送 "+plan.value.characters+" 字符，最多 "+plan.value.steps.length+" 次请求。预计 ¥"+plan.value.estimate+"，按实际回执结算。仅生成待审候选。")){
    emit("batch",plan.value.steps);plan.value=null;
  }
}
async function asof(){
  error.value="";snapshot.value=null;
  try{snapshot.value=await get("asof?book="+props.book+"&limit="+at.value)}
  catch(e){error.value=e.message}
}
onMounted(async()=>{try{reports.value=await get("benchmark")}catch(e){error.value=e.message}});
</script>
<template>
<div class="scale">
<nav><button v-for="m in ['增量构建','候选审核','按章回溯','评测']" :key="m" :aria-pressed="mode===m" @click="mode=m;error=''">{{m}}{{m==='候选审核'?' '+review.length:''}}</button></nav>
<div v-if="mode==='增量构建'">
<p>本版本已完成 {{completed}} 个分片 · 每片至多 1,800 字符</p>
<label>从 <input aria-label="起始章节" type="number" min="1" v-model.number="first" @input="plan=null"></label>
<label> 到 <input aria-label="结束章节" type="number" min="1" v-model.number="last" @input="plan=null"> 章 </label>
<button :disabled="busy" @click="estimate">估算</button>
<p v-if="plan">跳过 {{plan.done}} 片，待处理 {{plan.steps.length}} 片 · 约 {{plan.tokens}} Tokens · 约 ¥{{plan.estimate}} · 今日预算剩余约 ¥{{plan.remaining}}。不足单次预留 ¥0.10 时停止。</p>
<button :disabled="busy" @click="run">开始 / 续跑</button>
<button v-if="busy&&status" @click="emit('pause')">当前片完成后暂停</button>
<small> {{status}} 关闭页面后可重新选择相同范围，跳过已完成分片。</small>
</div>
<div v-else-if="mode==='候选审核'">
<input v-model="filter" placeholder="筛选候选">
<p v-if="!queue.length">没有匹配候选</p>
<article v-for="f in queue.slice(0,50)" :key="f.id">
<b>{{f.kind}}</b> {{label(f)}} <button @click="emit('locate',f)">{{f.block}} ↗</button>
<button :disabled="busy" @click="change(f)">修订</button>
<button v-if="editingID!==f.id" :disabled="busy" @click="emit('decide','approve',f.id)">确认</button>
<form v-else @submit.prevent="emit('decide','approve',f.id,{...editing})">
<select v-model="editing.kind" aria-label="候选类型"><option v-for="k in ['人物','关系','事件','设定']" :key="k">{{k}}</option></select>
<input v-model.trim="editing.subject" maxlength="28" required aria-label="候选主体">
<input v-model.trim="editing.predicate" maxlength="24" required aria-label="候选属性">
<input v-model.trim="editing.value" maxlength="100" required aria-label="候选内容">
<select v-model="editing.scope" aria-label="候选范围"><option>当章</option><option>变化</option><option>全书</option></select>
<button :disabled="busy">修订后确认</button><button type="button" @click="editingID=''">取消</button>
</form>
<button :disabled="busy" @click="emit('decide','reject',f.id)">忽略</button>
</article><small v-if="queue.length>50">显示前 50 条，处理后继续补入。</small>
</div>
<div v-else-if="mode==='按章回溯'">
截至第 <input type="number" min="1" aria-label="回溯章节" v-model.number="at" @input="snapshot=null"> 章
<button @click="asof">查看已知状态</button>
<div v-if="snapshot">
<p>{{snapshot.rows.length}} 条已确认记录 · {{snapshot.analysis.changes.length}} 次变化 · {{snapshot.analysis.alerts.length}} 对差异。以下为各属性最后一次记录。</p>
<article v-for="f in snapshot.latest" :key="f.id">{{label(f)}} <button @click="emit('locate',f)">{{f.block}} ↗</button></article>
</div></div>
<div v-else>
<p v-if="!reports.length">公开版不附私人百题数据。可在终端运行 python run.py test 复验原创样例。</p>
<div v-for="r in reports" :key="r.run">
<b>{{new Date(r.created*1000).toLocaleString()}} · 冻结百题 · {{r.live?'真实问答':'本地检索'}} </b>
<p v-if="r.live">严格通过 {{r.passed}} / {{r.live}} · 引用通过 {{r.cited}} · {{r.requests}} 次请求 · {{r.total}} Tokens · 估算 ¥{{r.low.toFixed(4)}} – {{r.high.toFixed(4)}}</p>
<p v-if="r.live">当前书 {{r.version[book]?.passed??'—'}} / {{r.version[book]?.n??'—'}} <span v-for="(g,k) in r.kind" :key="k"> · {{k}} {{g.passed}}/{{g.n}}</span></p>
<small>混合检索前五命中 {{r.hybrid.hits}} / {{r.hybrid.n}} · MRR@5 {{r.hybrid.mrr5}}</small>
</div></div>
<p v-if="error">{{error}}</p>
</div>
</template>
<style scoped>
.scale{border:1px solid #ceded8;border-radius:12px;margin:12px 0;padding:12px;background:#fff}
nav{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px}
button,input{font:inherit;border:1px solid #ccdad5;background:white;border-radius:7px;padding:5px 9px;color:#245952}
input[type=number]{width:72px}button{cursor:pointer}button:disabled{opacity:.5}
button[aria-pressed=true]{background:#14675b;color:white}small{color:#536e69}
article{border-bottom:1px solid #eee;padding:6px}.scale>div{max-height:240px;overflow:auto}
</style>
