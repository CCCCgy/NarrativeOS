<script setup>
import SceneLab from "./SceneLab.vue";
import SceneFlow from "./SceneFlow.vue";
const lab=ref("");
const flow=ref({}),editing=ref(false);
function advance(row){flow.value=row;editing.value=false;answer.value=null;dialog.value.scrollTop=0}
import {ref,computed,watch} from "vue";
const props=defineProps(["book","chapter","title"]);
const dialog=ref(),data=ref(),space=ref("blank"),cut=ref(1),view=ref("AUTHOR"),actor=ref(""),thinking=ref(false),busy=ref(false),note=ref(""),answer=ref(),saved=ref("");
const card=computed(()=>data.value?.cards.find(c=>c.id===actor.value));
const modes={AUTHOR:"作者 · 剧情体检",CHARACTER:"角色 · 反应",READER:"读者 · 悬念"};
const labels={KNOWN:"知道",BELIEVED:"相信",MISBELIEVED:"误信",SUSPECTED:"怀疑",UNKNOWN:"未知"};
const dirty=computed(()=>JSON.stringify(data.value)!==saved.value);
const rejected=ref([]);
watch([view,cut,actor,thinking,data],()=>{answer.value=null;note.value=""},{deep:true});
async function post(path,body){
  const res=await fetch("/api/room/"+path+"?book="+encodeURIComponent(space.value),{method:"POST",headers:{"Content-Type":"application/json","X-P3":space.value},body:JSON.stringify(body)});
  const r=await res.json();
  if(!res.ok&&String(r.detail).startsWith("INVALID"))throw Error("本次输出没有满足结构约束，未自动重试。"+r.detail);
  if(!res.ok)throw Error(typeof r.detail==="string"?r.detail:"请检查重名、空白记录及章节字段");
  return r
}
async function load(id){
  if(data.value&&dirty.value&&!confirm("放弃本地未保存的修改？"))return;
  const prev=space.value;space.value=id;busy.value=true;
  try{
    const row=await post("load",{}),progress=await post("progress",{});
    flow.value=progress.revision===row.revision?progress:{};editing.value=false;data.value=row;saved.value=JSON.stringify(row);
    cut.value=flow.value.chapter||(["blank","demo"].includes(id)?1:Math.max(1,props.chapter));actor.value=row.cards[0]?.id||"";
    view.value="AUTHOR";answer.value=null;rejected.value=[];
  }catch(e){space.value=prev;note.value=e.message}finally{busy.value=false}
}
async function open(){
  dialog.value.showModal();
  if(!data.value)await load(props.book);
}
async function save(){
  if(flow.value.token&&!confirm("保存新资料会使当前诊断、节拍卡和草稿失效。请先复制要保留的片段。"))return;
  busy.value=true;
  try{const row=await post("save",data.value);flow.value={};data.value=row;saved.value=JSON.stringify(row);
    await Promise.resolve();note.value="已保存至本地 · 版本 "+row.revision
  }catch(e){note.value=e.message}finally{busy.value=false}
}
function add(){
  const id=crypto.randomUUID().replaceAll("-","");
  data.value.cards.push({id,name:"",core_drive:"",boundaries:"",voice_rules:"",chapter:cut.value,approval:"candidate",beliefs:[]});
  actor.value=id
}
function atom(privateRow){
  (privateRow?card.value.beliefs:data.value.scene).push({text:"",approved:false,chapter:cut.value,status:"KNOWN",concealed:false,visible_to:privateRow?[actor.value]:[]});
}
function discard(){
  const id=actor.value;
  data.value.cards=data.value.cards.filter(c=>c.id!==id);
  for(const a of data.value.scene)a.visible_to=a.visible_to.filter(k=>k!==id);
  actor.value=data.value.cards[0]?.id||""
}
function example(){
  if((data.value.outline||data.value.cards.length||data.value.scene.length)&&!confirm("用案例替换当前编辑内容？保存前不会写入本地。"))return;
  data.value={revision:data.value.revision,outline:"岑杉要去旧站找害死兄长的人。守站人知道她哥哥还活着，却答应保密。他只是摇摇头，岑杉就放弃了复仇。",cards:[],scene:[]};
  add();
  Object.assign(card.value,{name:"岑杉",core_drive:"想替兄报仇，却怕追问出自己的过失",boundaries:"不求人，除非家人受牵连",voice_rules:"用反问回避示弱",approval:"confirmed"});
  atom(true);Object.assign(card.value.beliefs[0],{text:"兄长已经遇害",status:"MISBELIEVED",approved:true});
  atom(false);Object.assign(data.value.scene[0],{text:"兄长正藏在站内。",approved:true});
  atom(false);Object.assign(data.value.scene[1],{text:"守站人拦住岑杉，递给她一张返程票。",visible_to:["READER",actor.value],approved:true});
}
async function run(){
  if(!confirm("仅调用一次 DeepSeek-V4.1-Flash。"+(view.value==="AUTHOR"?"发送大纲和截止章内已确认资料。成功后将替换旧诊断和后续工作稿。":"仅发送当前视角允许的结构化资料。")+"无检索工具，预留 ¥0.10。"))return;
  busy.value=true;note.value="";answer.value=null;
  try{
    answer.value=await post("run",{revision:data.value.revision,actor:actor.value,view:view.value,chapter:cut.value,thinking:thinking.value,confirm:true});
    if(answer.value.workflow){flow.value=answer.value.workflow;editing.value=false;dialog.value.scrollTop=0}
    const allowed=view.value==="AUTHOR";
    rejected.value=data.value.scene.filter(a=>!a.approved||a.chapter>cut.value||!allowed&&(a.concealed||!a.visible_to.includes(view.value==="READER"?"READER":actor.value))).map(a=>a.text);
    for(const c of data.value.cards)for(const a of c.beliefs)
      if(!a.approved||a.chapter>cut.value||c.approval!=="confirmed"||c.chapter>cut.value||!allowed&&(view.value!=="CHARACTER"||c.id!==actor.value||a.status==="UNKNOWN"))rejected.value.push(a.text);
  }catch(e){note.value=e.message}finally{busy.value=false}
}
defineExpose({open})
</script>
<template>
<dialog ref="dialog" class="room" aria-label="编剧室" @cancel.prevent="!busy&&dialog.close()">
<header><div><small>WRITERS’ ROOM · DeepSeek-V4.1-Flash</small><h2>编剧室</h2></div>
<button :disabled="busy" @click="dialog.close()">关闭</button></header>
<p v-if="note" role="status">{{note}}</p>
<fieldset :disabled="busy">
<nav v-if="data&&view==='AUTHOR'"><button :aria-pressed="lab==='inspect'" @click="lab=lab==='inspect'?'':'inspect'">一致性演示</button><button v-if="space==='wudu'" :aria-pressed="lab==='vote'" @click="lab=lab==='vote'?'':'vote'">原创盲评演练</button><button v-if="lab" @click="lab=''">返回创作</button></nav>
<SceneLab v-if="lab" :key="lab" :mode="lab" :chapter="cut||1" :post="post"/>
<div v-show="!lab">
<nav><button :aria-pressed="space===book" @click="load(book)">{{title}}</button><button :aria-pressed="space==='blank'" @click="load('blank')">独立大纲</button><button :aria-pressed="space==='demo'" @click="load('demo')">三步演示</button>
<button v-if="data&&view==='AUTHOR'&&(!flow.token||editing)" @click="example">填入原创案例</button>
<button v-if="data" :disabled="!dirty" @click="save">保存到本地</button></nav>
<template v-if="data">
<nav><button v-for="(label,k) in modes" :key="k" :aria-pressed="view===k" @click="view=k">{{label}}</button>
<label>截至第 <input type="number" aria-label="截止章" v-model.number="cut" min="1"> 章</label></nav>
<button v-if="view==='AUTHOR'&&editing&&flow.token&&!dirty" @click="cut=flow.chapter;editing=false">返回已保存流程</button>
<SceneFlow v-if="view==='AUTHOR'&&flow.token&&!editing&&!dirty&&cut===flow.chapter" :key="flow.token" :flow="flow" :outline="data.outline" :post="post" :thinking="thinking" @toggle="thinking=!thinking" @busy="busy=$event" @edit="editing=true;answer=null" @update="advance"/>
<div v-else class="columns">
<section v-if="view==='AUTHOR'">
<h3>大纲与设定</h3><small>① 剧情体检　→　② 选择分支，确认节拍　→　③ 参考旧稿起草</small>
<textarea maxlength="4000" rows="5" v-model="data.outline" placeholder="粘贴大纲即可体检。此处只发给作者视角，可含秘密。"></textarea>
<h3>人物卡 <button @click="add">＋ 人物</button></h3>
<select v-if="data.cards.length" v-model="actor" aria-label="编辑人物"><option v-for="c in data.cards" :key="c.id" :value="c.id">{{c.name||"新人物"}}</option></select>
<template v-if="card">
<input type="text" v-model.trim="card.name" maxlength="20" placeholder="姓名">
<input type="text" v-model="card.core_drive" maxlength="180" placeholder="想要什么，内心又在抗拒什么">
<input type="text" v-model="card.boundaries" maxlength="180" placeholder="底线与破例条件">
<input type="text" v-model="card.voice_rules" maxlength="180" placeholder="说话习惯与禁语">
<label>生效章 <input type="number" v-model.number="card.chapter" min="1"></label>
<label><input type="checkbox" v-model="card.approval" true-value="confirmed" false-value="candidate">确认卡片</label>
<button @click="discard">移除人物</button>
<p><small>卡片字段会发送给该角色，请勿写入其未知的秘密。</small></p>
<h3>一阶认知 <button @click="atom(true)">＋ 信念</button></h3>
<article v-for="(a,i) in card.beliefs" :key="i">
<input type="text" v-model="a.text" maxlength="180" placeholder="一条人物认知">
<select v-model="a.status"><option v-for="(v,k) in labels" :key="k" :value="k">{{v}}</option></select>
第 <input type="number" min="1" v-model.number="a.chapter"> 章
<label><input type="checkbox" v-model="a.concealed">对外隐瞒</label><label><input type="checkbox" v-model="a.approved">确认</label>
<button @click="card.beliefs.splice(i,1)">移除</button>
</article>
</template>
<h3>场景事实 <button @click="atom(false)">＋ 事实</button></h3>
<small>每条只写一个动作或事实。默认仅作者可见，避免混入旁白和内心独白。</small>
<article v-for="(a,i) in data.scene" :key="i">
<input type="text" maxlength="180" v-model="a.text" placeholder="如：她把桌上的杯子推远了">
第 <input type="number" min="1" v-model.number="a.chapter"> 章
<label><input type="checkbox" v-model="a.approved">确认</label>
<button @click="data.scene.splice(i,1)">移除</button>
<div>可见 <label><input type="checkbox" v-model="a.visible_to" value="READER">读者</label>
<label v-for="c in data.cards" :key="c.id"><input type="checkbox" v-model="a.visible_to" :value="c.id">{{c.name}}</label></div>
</article>
</section>
<section v-else>
<h3>{{modes[view]}}</h3>
<select v-if="view==='CHARACTER'" v-model="actor" aria-label="推演人物">
<option v-for="c in data.cards.filter(c=>c.approval==='confirmed'&&c.chapter<=cut)" :key="c.id" :value="c.id">{{c.name}}</option>
</select>
<p>仅使用明确授权、已确认且在截止章内的资料。大纲、原文、摘要、便签、对话和检索工具均关闭。</p>
<p v-if="view==='CHARACTER'">角色按自己的信念回应最后一条可见场景。先在作者视角确认人物和场景。</p>
</section>
<section>
<h3>一次推演</h3>
<label><input type="checkbox" v-model="thinking">开启思考 · 上限 4096 Tokens</label>
<p><button class="go" :disabled="dirty||!cut||view==='AUTHOR'&&!data.outline.trim()||view==='CHARACTER'&&(!card||card.approval!=='confirmed'||card.chapter>cut)" @click="run">{{busy?'处理中…':dirty?'请先保存':view==='AUTHOR'?'体检大纲':view==='READER'?'检查悬念':'推演反应'}}</button></p>
<template v-if="answer">
<article><b>Trace · {{answer.trace.view}}</b>
<p>拦截 {{answer.trace.blocked}} 条记录 · 无工具</p>
<small>{{answer.trace.total}} Tokens · {{answer.trace.elapsed}} ms · 估算 ¥{{answer.trace.low.toFixed(5)}} – {{answer.trace.high.toFixed(5)}} · {{thinking?'思考开启':'温度 '+answer.trace.temperature}}</small>
<button v-if="view!=='AUTHOR'&&rejected.length" @click="view='AUTHOR';editing=true">转作者视角查看拦截</button></article>
<template v-if="view==='AUTHOR'">
<h3>剧情风险</h3><p v-for="r in answer.output.risks" :key="r">{{r}}</p>
<h3>两难问题</h3><p v-for="q in answer.output.questions" :key="q">{{q}}</p>
<article v-for="b in answer.output.branches" :key="b.direction"><b>{{b.direction}}</b><p>代价 · {{b.cost}}</p><p>铺垫 · {{b.setup}}</p></article>
</template>
<p v-else>{{answer.output}}</p>
</template>
<details v-if="view==='AUTHOR'&&rejected.length"><summary>上次推演拦截 · {{rejected.length}} 条</summary><p v-for="(s,i) in rejected" :key="i">{{s}}</p></details>
<small>输出仅供参考，不会写入正式记忆。</small>
</section>
</div></template>
</div></fieldset></dialog>
</template>
<style scoped>
.room{box-sizing:border-box;width:min(960px,94vw);max-height:89vh;background:#f6f8f5;color:#173e39;padding:24px;border:none;border-radius:18px;font:14px/1.65 system-ui}
.room::backdrop{background:#102d30a6}fieldset{border:0;margin:0;padding:0;min-width:0}
header,nav{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:12px}header{justify-content:space-between}
.columns{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:16px}
section{background:white;padding:16px;border-radius:12px;overflow-wrap:anywhere}h2,h3{margin:4px 0 10px}
input,button,textarea,select{border:1px solid #b7cdc4;background:white;font:inherit;color:#184a41;border-radius:7px;padding:6px 9px}
input[type=text],textarea,select{width:100%;box-sizing:border-box;margin-bottom:8px}input[type=number]{width:68px}label{margin-right:6px}
button{cursor:pointer}button:disabled{opacity:.55}button[aria-pressed=true],.go{background:#165e52;color:white}
article{background:#eff5f2;padding:12px;border-radius:10px;margin:10px 0}small{color:#537168;letter-spacing:.03em}
@media(max-width:740px){.columns{grid-template-columns:1fr}}
</style>
