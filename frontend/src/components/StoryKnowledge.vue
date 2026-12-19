<script setup>
import KnowledgeTasks from "./KnowledgeTasks.vue";
import {ref,computed,watch,nextTick} from "vue";
const props=defineProps(["title","chapter","book","facts","analysis","busy","issue","drafts","usage","review","completed","status"]);
const emit=defineEmits(["save","retire","extract","locate","clear","batch","pause","decide","verify"]);
const editor=ref(),box=ref(),tab=ref("全部"),query=ref(""),start=ref(1),rows=ref([]),error=ref("");
const kinds=["人物","关系","事件","设定"];
const blank=()=>({kind:"人物",subject:"",predicate:"身份",value:"",scope:"当章",block:"ch"+props.chapter+"-1"});
const form=ref(blank());
const idx=computed(()=>Object.fromEntries(props.facts.map(f=>[f.id,f])));
const order=f=>f.block.slice(2).split("-").map(Number);
const sort=(a,b)=>order(a)[0]-order(b)[0]||order(a)[1]-order(b)[1];
const matches=f=>!query.value||[f.subject,f.predicate,f.value].some(x=>x.includes(query.value))||
  props.analysis.entities?.[query.value]?.includes(f.id);
const filtered=computed(()=>props.facts.filter(f=>(tab.value==="全部"||f.kind===tab.value)&&matches(f)).sort(sort));
const pairs=computed(()=>(props.analysis[tab.value==="待核对"?"alerts":"changes"]||[]).map(pair=>pair.map(id=>idx.value[id])).filter(pair=>pair.some(matches)));
const label=f=>f.subject+" · "+f.predicate+" · "+f.value;
const pos=f=>"第 "+order(f)[0]+" 章 · "+order(f)[1]+" 段";
async function load(){
  error.value="";rows.value=[];form.value=blank();start.value=1;
  try{
    const r=await fetch("/api/library/"+props.book+"/chapter/"+props.chapter);
    if(!r.ok)throw Error("读取章节失败");
    rows.value=(await r.json()).blocks;
    await nextTick();start.value=1;
  }catch(e){error.value=e.message}
}
function open(){box.value.showModal();load()}
async function openCandidate(d){
  form.value={...d};start.value=order(d)[1];
  await nextTick();editor.value.scrollIntoView({block:"nearest"})
}
async function locate(f){
  try{
    const r=await fetch("/api/library/"+props.book+"/chapter/"+order(f)[0]);
    const data=await r.json(),b=data.blocks.find(x=>x.id===f.block);
    if(!b||props.book!==data.book||f.book!==props.book)throw Error("原文版本不匹配");
    box.value.close();
    emit("locate",{book:props.book,block:b.id,version:b.version,start:0,end:b.text.length,quote:b.text})
  }catch(e){error.value=e.message}
}
function extract(){
  if(confirm("将从所选段落起发送本章最多 20 段、1,800 字符给 DeepSeek-V4.1-Flash。一次请求，预留 ¥0.10。候选需确认后入库。"))
    emit("extract",rows.value[start.value-1].id)
}
function retire(f){if(confirm("将此条目移出活跃记忆？历史记录会保留。"))emit("retire",f.id)}
watch(()=>props.chapter,()=>{emit("clear");if(box.value?.open)load()});
defineExpose({open});
</script>
<template>
<dialog ref="box" class="knowledge" aria-label="作品知识库">
<header><div><small>《{{title}}》 · 第 {{chapter}} 章</small><h2>作品知识库</h2></div>
<button @click="box.close()">关闭</button></header>
<p v-if="error||issue" role="alert">{{error||issue}}</p>
<KnowledgeTasks :book="book" :chapter="chapter" :facts="facts" :review="review" :completed="completed" :busy="busy" :status="status" @locate="locate" @batch="emit('batch',$event)" @pause="emit('pause')" @decide="(op,id,fact)=>emit('decide',op,id,fact)"/>
<div class="layout">
<section>
<h3>从原文建档</h3>
<select aria-label="选择证据段" :value="start" @change="start=Number($event.target.value);form.block=rows[start-1].id">
<option v-for="(b,i) in rows" :key="b.id" :value="i+1">{{i+1}} · {{b.text.slice(0,40)}}</option>
</select>
<p class="source">{{rows[start-1]?.text}}</p>
<button class="primary" :disabled="busy||!rows[start-1]" @click="extract">{{busy?"处理中…":"从此段提取候选"}}</button>
<small v-if="usage"> {{usage.total}} Tokens · {{Math.round(usage.elapsed)}} ms · ¥{{usage.high.toFixed(5)}} 以内（估算）</small>
<p v-if="usage&&!drafts.length">没有可确认的候选，可手动建档。</p>
<div v-for="d in drafts" :key="JSON.stringify(d)" class="card">
<small>{{d.kind}} · {{pos(d)}}</small><p>{{label(d)}}</p>
<button @click="openCandidate(d)">核对并编辑</button>
</div>
<form ref="editor" @submit.prevent="emit('save',{...form})">
<h3>确认条目 · {{form.block}}</h3>
<p class="source">{{rows[start-1]?.text}}</p>
<select v-model="form.kind" aria-label="条目类型"><option v-for="k in kinds" :key="k">{{k}}</option></select>
<input v-model.trim="form.subject" maxlength="28" required placeholder="人物或事物">
<input v-model.trim="form.predicate" maxlength="24" required :placeholder="form.kind==='关系'?'关系类型，如师父':'属性或动作，如别名、前往'">
<input v-model.trim="form.value" maxlength="100" required :placeholder="form.kind==='关系'?'另一人物':'属性值或事件简述'">
<select v-model="form.scope" aria-label="有效范围"><option>当章</option><option>全书</option><option>变化</option></select>
<button class="primary" :disabled="busy||!rows[start-1]">确认入库</button>
</form>
</section>
<section>
<h3>{{facts.length}} 条记忆 · {{Object.keys(analysis.entities||{}).length}} 个人物</h3>
<div class="people"><button v-for="(ids,name) in analysis.entities" :key="name" @click="query=query===name?'':name;tab='全部'">{{name}} · {{ids.length}}</button></div>
<input v-model.trim="query" placeholder="筛选人物、关系或关键词">
<nav><button v-for="k in ['全部',...kinds,'变化','待核对']" :key="k" :aria-pressed="tab===k" @click="tab=k">{{k==='事件'?'事件时间线':k}}{{k==='待核对'?' '+(analysis.alerts?.length||0):''}}</button></nav>
<template v-if="['待核对','变化'].includes(tab)">
<p>{{tab==='待核对'?'同章差异、全书约束冲突或别名歧义，需人工判断。':'按正文出现顺序比较相邻记录。'}}</p>
<div class="card" v-for="pair in pairs" :key="pair.map(f=>f.id).join()">
<button @click="box.close();emit('verify',pair)">带入助手复核</button>
<p v-for="f in pair" :key="f.id">{{label(f)}} <button @click="locate(f)">{{pos(f)}} ↗</button></p></div>
<p v-if="!pairs.length">当前没有匹配的记录对。</p>
</template>
<template v-else>
<small>按章节与段落排序 · 点击出处回到原文</small>
<div v-for="f in filtered" :key="f.id" class="card">
<small>{{f.kind}} · {{f.scope}}</small><p>{{label(f)}}</p>
<button @click="locate(f)">{{pos(f)}} ↗</button> <button :disabled="busy" @click="retire(f)">撤下</button>
</div>
<p v-if="!filtered.length">暂无匹配条目。选择原文段落，提取或手动录入。</p>
</template>
</section>
</div>
</dialog>
</template>
<style scoped>
.knowledge{width:min(920px,92vw);max-height:86vh;box-sizing:border-box;border:none;border-radius:16px;color:#203936;background:#f7f8f4;padding:24px;font:14px/1.55 system-ui;overflow:auto}
.knowledge::backdrop{background:#122e2d70}
.people{display:flex;flex-wrap:wrap;gap:5px;max-height:95px;overflow:auto;margin:8px 0}
.layout{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.2fr);gap:26px}
header,nav{display:flex;align-items:center;gap:5px;flex-wrap:wrap}header{justify-content:space-between}
h2,h3,p{margin:6px 0 10px}small{color:#536e69}
button,input,select{font:inherit;border:1px solid #ccdad5;background:white;border-radius:7px;padding:6px 9px;color:#245952}
input,select{width:100%;box-sizing:border-box;margin-bottom:8px}
button{cursor:pointer}button:disabled{opacity:.55}button.primary,button[aria-pressed=true]{background:#14675b;color:white}
.card,.source{background:white;border:1px solid #dde6df;border-radius:10px;margin:10px 0;padding:12px;overflow-wrap:anywhere}
.source{max-height:110px;overflow:auto}form{margin-top:22px}
[role=alert]{color:#943b2d}
@media(max-width:700px){.layout{grid-template-columns:1fr}}
</style>
