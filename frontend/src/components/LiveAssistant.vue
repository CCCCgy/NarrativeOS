<script setup>
import WritersRoom from "./WritersRoom.vue";
const room=ref();
import StoryKnowledge from "./StoryKnowledge.vue";
const knowledge=ref(),facts=ref([]),analysis=ref({}),drafts=ref([]),extraction=ref(null);
import {ref,nextTick,onMounted,computed} from "vue";
const props=defineProps({bookId:{type:String,default:"wudu"},title:{type:String,default:"雾渡"},chapter:{type:Number,default:1}});
const approvedChapter=ref(1);
const emit=defineEmits(["locate"]);
const turns=ref([]),notes=ref([]),draft=ref(""),note=ref(""),panel=ref(false),busy=ref(false);
const question=ref(""),issue=ref(""),ready=ref(false),log=ref(),working=ref(null),stopped=ref(false);
let revision=0,key="";
const review=ref([]),completed=ref(0),status=ref(""),bounded=ref(false);
const pause=ref(false);
async function batch(steps){
  if(busy.value||!ready.value){issue.value="请检查模型和用量状态";return}
  busy.value=true;pause.value=false;issue.value="";question.value="";
  let done=0;
  try{
    for(const part of steps){
      if(pause.value)break;
      status.value="第 "+part.chapter+" 章 · "+done+"/"+steps.length;
      approvedChapter.value=part.chapter;
      key=crypto.randomUUID().replaceAll("-","");
      const r=await request("/stream",{key,text:"分片提取",unit:part.unit,revision,confirm:true});
      const events=(await r.text()).split("\n").filter(x=>x.startsWith("data: ")).map(x=>JSON.parse(x.slice(6)));
      const final=events.find(e=>e.event==="done");
      if(!final)throw Error(events.find(e=>e.reason)?.reason||"连接中断");
      revision=final.revision;done++;completed.value++;
    }
    status.value=(pause.value?"已暂停":"已完成")+" "+done+"/"+steps.length;
  }catch(e){issue.value=e.message+"，请核对用量后续跑";status.value="已中止"}
  finally{
    try{
      const s=await (await request("")).json();restore(s);ready.value=s.ready&&!s.pending;
    }catch(e){issue.value=e.message}
    busy.value=false;
  }
}
function verifyPair(pair){
  bounded.value=false;
  question.value="";
  draft.value="请用 read_passage 分别回查 "+pair.map(f=>f.block+" 的「"+f.subject+"·"+f.predicate+"·"+f.value+"」").join(" 与 ")+"，结合原文判断是否矛盾、时序变化或条件不同。分开引用，证据不足请说明。";
  draft.value=draft.value.slice(0,320);
}

const labels={"run.started":"任务启动","context.compiled":"上下文","model.started":"请求 DeepSeek",
  "model.completed":"收到模型回执","tool.started":"调用工具","tool.completed":"工具返回",
  "citation.verified":"检查引用编号","run.answered":"回答完成","run.failed":"任务停止"};
const names={follow_evidence:"跨章追踪",search_prose:"混合检索",read_passage:"阅读指定段落",read_window:"回查相邻段落",propose_memory:"提议作者记忆"};
const prompts=computed(()=>props.bookId!=="wudu"?[
  "请查阅第"+props.chapter+"章开头三段，简述场景并附上编号。",
  "第"+props.chapter+"章出现了哪些人物？请用具体段落说明，区分亲历和转述。",
  "请记住：查证时先说明证据，再给出推断。"
]:["请检索墨羽，再查相邻段落。暗号得到回应了吗？","店主亲眼看到陆清过桥了吗？","请记住：不要揭晓点灯人的身份。"]);
const money=n=>"¥"+Number(n).toFixed(6);
const post=body=>({method:"POST",headers:{"Content-Type":"application/json","X-P3":props.bookId},body:JSON.stringify(body)});
async function request(url,body){
  const res=await fetch("/api/p3"+url+"?book="+encodeURIComponent(props.bookId)+"&chapter="+approvedChapter.value,body?post(body):{});
  if(!res.ok){const r=await res.json();throw Error(typeof r.detail==="string"?r.detail:"请求失败，请刷新后检查。")}
  return res;
}
async function bottom(){await nextTick();if(log.value)log.value.scrollTop=log.value.scrollHeight}
function restore(s){
  review.value=s.review||[];completed.value=s.completed||0;
  facts.value=s.facts||[];analysis.value=s.analysis||{};
  revision=s.revision;turns.value=s.turns;notes.value=s.notes;
}
onMounted(async()=>{
  try{
    const s=await (await request("")).json();
    restore(s);ready.value=s.ready&&!s.pending;
    if(s.active){
      issue.value="工作台有请求进行中，请稍后刷新。";
      return;
    }
    if(!ready.value)issue.value=s.pending?"存在未结算请求，已暂停发送。":"离线模式 · 可检索、回查，或打开编剧室 → 一致性演示。";
    await bottom();
  }catch(e){issue.value=e.message}
});
async function edit(op,value="",fact=null){
  if(busy.value)return;
  if(op==="new"&&!confirm("清空当前对话？已确认的作者记忆会保留。"))return;
  busy.value=true;
  try{
    restore(await (await request("/edit",op==="fact"?{revision,op,fact:value}:{revision,op,value,fact})).json());
    note.value="";panel.value=["drop","add"].includes(op);issue.value="";
    await bottom();
  }catch(e){issue.value=e.message}finally{busy.value=false}
}
function prepare(text){
  if(!busy.value&&ready.value&&text.trim()){approvedChapter.value=props.chapter;question.value=text.trim()}
}
function clearDrafts(){drafts.value=[];extraction.value=null}
async function extract(block){
  if(busy.value||!ready.value){issue.value="模型暂不可用";return}
  approvedChapter.value=props.chapter;clearDrafts();issue.value="";busy.value=true;
  try{
    const res=await request("/stream",{key:crypto.randomUUID().replaceAll("-",""),text:"提取本章资料",revision,confirm:true,extract:block});
    const events=(await res.text()).split("\n").filter(x=>x.startsWith("data: ")).map(x=>JSON.parse(x.slice(6)));
    const turn=events.find(e=>e.event==="done")?.turn;
    if(!turn)throw Error(events.find(e=>e.reason)?.reason||"提取失败");
    if(approvedChapter.value===props.chapter){drafts.value=turn.drafts;extraction.value=turn.usage}
  }catch(e){issue.value=e.message}finally{busy.value=false}
}
async function send(){
  if(!question.value||busy.value)return;
  const text=question.value;
  question.value="";issue.value="";busy.value=true;stopped.value=false;panel.value=false;
  key=crypto.randomUUID().replaceAll("-","");
  draft.value="";
  working.value={text,reply:"",events:[]};
  await bottom();
  try{
    const res=await request("/stream",{key,text,revision,confirm:true,bounded:bounded.value});
    const reader=res.body.pipeThrough(new TextDecoderStream()).getReader();
    let data="",done=false;
    for(;;){
      const chunk=await reader.read();
      if(chunk.done)break;
      data+=chunk.value;
      const parts=data.split("\n\n");data=parts.pop();
      for(const frame of parts){
        if(!frame.startsWith("data: "))continue;
        const row=JSON.parse(frame.slice(6));
        if(row.event==="done"){
          turns.value=[...turns.value,row.turn].slice(-20);
          revision=row.revision;working.value=null;done=true;
        }else if(row.event==="delta")working.value.reply+=row.text;
        else if(row.event==="draft.clear")working.value.reply="";
        else{
          working.value.events.push(row);
          if(row.event==="run.failed")throw Error("请求停止 · "+row.reason+"。请先核对用量，未自动重发。")
        }
      }
      await bottom();
    }
    if(!done)throw Error("流中断，请刷新核对会话。");
  }catch(e){
    issue.value=e.message.includes("HTTP_401")?"DeepSeek 认证失败。请核对后端环境变量并重启。":e.message;draft.value=text;
    try{if((await (await request("")).json()).pending){ready.value=false;issue.value+=" 费用未确认，暂停发送。"}}catch{}
  }finally{busy.value=false;await bottom()}
}
async function stop(){
  if(status.value&&busy.value&&!working.value){pause.value=true;return}
  stopped.value=true;
  try{await request("/cancel/"+key,{})}catch(e){issue.value=e.message}
}
function tokens(text){
  return text.split(/(\*\*[^*\n]+\*\*|\[ch\d+-\d+\])/g).filter(Boolean)
}
function describe(e){
  if(e.tool)return names[e.tool]+(e.lookup?"「"+e.lookup+"」":"")+" · "+e.tool+(e.sources!=null?" · "+e.sources+" 条"+(e.blocks?.length?" · "+e.blocks.join(" → "):""):"");
  if(e.history!=null)return e.history+" 轮对话 · "+e.notes+" 条记忆 · "+(e.records||0)+" 条知识"+(e.limit?" · ≤"+e.limit+"章":"")+(e.evidence?.length?" · "+e.evidence.join(", "):"")+(e.book?" · 本书 "+e.book.slice(0,8):"");
  if(e.total!=null)return e.prompt+" 入 / "+e.output+" 出 · 命中 "+e.hit+" · "+e.duration+" ms · "+money(e.low)+"–"+money(e.high);
  if(e.links?.length)return e.refs+" 条引用 · "+e.links.map(pair=>pair.join(" → ")).join("，");
  return e.reason||e.model||(e.refs!=null?e.refs+" 条":"");
}
defineExpose({busy,setText:t=>{question.value="";draft.value=t}});
</script>
<template>
  <StoryKnowledge ref="knowledge" :book="bookId" :chapter="chapter" :title="title" :facts="facts" :analysis="analysis" :busy="busy" :issue="issue" :review="review" :completed="completed" :status="status" @decide="edit" @batch="batch" @pause="pause=true" @verify="verifyPair" :drafts="drafts" :usage="extraction" @clear="clearDrafts" @extract="extract" @save="edit('fact',$event)" @retire="edit('retire',$event)" @locate="emit('locate',$event)"/>
    <WritersRoom ref="room" :book="bookId" :chapter="chapter" :title="title"/>
  <div class="chathead"><button class="studio" :disabled="busy" @click="room.open()">编剧室</button> <button :disabled="busy" @click="knowledge.open()">知识库</button> <button class="remember" @click="panel=!panel">记忆 {{notes.length}}</button><button aria-label="新对话" title="新对话" :disabled="busy" @click="edit('new')">＋</button></div>
  <div class="notes" v-if="panel">
    <strong>《{{title}}》作者记忆</strong>
    <p v-for="n in notes" :key="n">{{n}} <button :disabled="busy" @click="edit('drop',n)">撤下</button></p>
    <form @submit.prevent="edit('add',note.trim())"><input v-model="note" maxlength="180" placeholder="写下决定或偏好"><button :disabled="busy||!note.trim()">确认保存</button></form>
  </div>
  <section class="conversation" ref="log" aria-live="polite">
    <div class="welcome" v-if="!turns.length&&!working">
      <b>和助手一起读《{{title}}》</b><p>查证剧情、构思下一段，或告诉我你希望保留的创作决定。</p>
      <button v-for="p in prompts" :key="p" :disabled="!ready" @click="prepare(p)">{{p}}<span>↗</span></button>
    </div>
    <div class="pair" v-for="(m,i) in working?[...turns,working]:turns" :key="i">
      <div class="question">{{m.text}}</div>
      <div class="agent">DeepSeek-V4.1-Flash <small v-if="!m.usage">{{busy?'生成中 · 内容待核对':'未完成 · 未保存'}}</small></div>
      <p class="reply"><template v-for="(t,n) in tokens(m.reply)" :key="n"><strong v-if="t.startsWith('**')&&t.endsWith('**')">{{t.slice(2,-2)}}</strong><button class="inline-ref" v-else-if="t.startsWith('[ch')&&m.refs?.[t.slice(1,-1)]" @click="emit('locate',m.refs[t.slice(1,-1)])">{{t.slice(3,-1).replace('-', '·')}}</button><span v-else>{{t}}</span></template></p>
      <button class="cite" v-for="(c,id) in m.refs" :key="id" @click="emit('locate',c)">{{id.replace(/ch(\d+)-(\d+)/,'第 $1 章 · 第 $2 段')}} ↗</button>
      <div v-if="m.proposal&&!notes.includes(m.proposal)" class="proposal">提议记住「{{m.proposal}}」<button :disabled="busy" @click="edit('add',m.proposal)">确认记住</button></div>
      <details class="trace" v-if="m.events.length" @toggle="e=>{if(e.target.open)e.target.scrollIntoView({block:'start'})}">
        <summary>Agent Trace <span v-if="m.usage">{{m.usage.tools}} 次工具 · {{m.usage.rounds}} 次模型</span></summary>
        <div class="metric" v-if="m.usage">
          {{m.usage.family || m.usage.model}} · {{m.usage.total}} Tokens<br>输入 {{m.usage.prompt}}（命中 {{m.usage.hit}} / 未命中 {{m.usage.miss}}） · 输出 {{m.usage.output}}<br>
          首字 {{m.usage.ttft}} ms · 全程 {{m.usage.elapsed}} ms<br>
          估算 {{money(m.usage.low)}} – {{money(m.usage.high)}}<br>按闲时至高峰公开单价，实际扣费以账单为准
        </div>
        <div v-for="e in m.events" :key="e.seq" class="step"><small>{{e.seq}}</small><div>{{labels[e.event]}}<code>{{describe(e)}}</code></div><small>{{(e.elapsed_us/1000).toFixed(1)}} ms</small></div>
      </details>
    </div>
  </section>
  <div class="composer">
    <p v-if="issue" role="alert">{{issue}}</p>
    <section v-if="question" class="consent">
      <b>确认发送给 DeepSeek-V4.1-Flash？</b><p>{{question}}</p>
      <small v-if="bounded">截至第 {{approvedChapter}} 章，排除旧对话及作者便签，最多 6 条范围内知识和 1,800 字符原文，最多 4 次请求，每次预留 ¥0.10。</small>
      <small v-else>包含最近 {{Math.min(6,turns.length)}} 轮对话、{{notes.length}} 条已确认记忆、至多 6 条本书知识、作品名、第 {{approvedChapter}} 章的位置信息及按需检索的全书原文片段（本轮工具最多 1,800 字符）。最多 4 次请求，每次预留 ¥0.10。请勿发送隐私信息。</small>
      <div><button @click="question=''">返回</button><button class="send" @click="send">确认发送</button></div>
    </section>
    <form v-else @submit.prevent="prepare(draft)">
      <textarea v-model="draft" maxlength="320" rows="2" placeholder="讨论、查证，或提出创作要求…" aria-label="小说助手输入" @keydown="e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();prepare(draft)}}"></textarea>
      <div><label><input type="checkbox" v-model="bounded" :disabled="busy">只查至第 {{chapter}} 章</label>
        <button v-if="busy" type="button" :disabled="stopped" @click="stop">停止</button>
        <button v-else class="send" :disabled="!ready||!draft.trim()">发送 ↑</button>
      </div>
    </form>
    <small>本地保留最近 20 轮 · 按次确认付费</small>
  </div>
</template>
<style scoped>
.chathead .studio{background:#165e52;color:white;border-radius:8px;font-size:14px;padding:6px 11px}
.chathead .remember{font-size:13px;background:#e1eee8;padding:6px 10px}
.chathead button:last-child{margin-left:0}
.inline-ref{font:12px Consolas,monospace;vertical-align:super;padding:1px 4px;background:#e1eee8;color:#145f55}
.reply,.consent p{white-space:pre-wrap;overflow-wrap:anywhere}
.notes,.consent,.proposal{padding:12px 16px;background:#edf4ef;line-height:1.7;text-align:left;overflow:auto;max-height:32vh}
.notes form{display:flex}.notes input{min-width:0;flex:1;border:1px solid #a2bcb2;border-radius:6px;padding:6px}
.notes button,.proposal button{font-size:12px;color:#145f55;background:white}
.cite{margin:0 6px 6px 0}
.consent div{text-align:right;margin-top:10px}
[role=alert]{font-size:12px;color:#914725}
</style>
