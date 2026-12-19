<script setup>
import SceneReview from "./SceneReview.vue";
import {computed,ref} from "vue";
const props=defineProps(["flow","post","thinking","outline"]);
const emit=defineEmits(["busy","update","edit","toggle"]);
const f=props.flow;
const titles=["剧情体检","一页节拍卡","片段起草"];
const labels={viewpoint:"视角与信息边界",goal:"目标与私心",obstacle:"阻碍",turn:"转折与代价",subtext:"潜台词",anchor:"物象与动作",aftermath:"余波",hook:"下一场钩子"};
const current=ref(f.approved?2:f.beat?1:0),branch=ref(f.branch??-1),opinion=ref(f.opinion||"");
const beat=ref({...f.approved||f.beat?.output}),samples=ref([...(f.samples||["",""])]),scope=ref(f.scope||"");
const ids=ref((f.confirmed_events||[]).map(e=>e.id));
const selected=computed(()=>(f.events||[]).filter(e=>ids.value.includes(e.id)).map(e=>e.id));
const sameEvents=computed(()=>JSON.stringify(selected.value)===JSON.stringify((f.confirmed_events||[]).map(e=>e.id)));
const enhanced=ref(f.beat?!!f.situation:true);
const scene=ref({...f.confirmed_scene||f.situation});
const sceneLabels={present:"地点与在场者",departed:"已离场",objects:"物件与持有人",completed:"已完成动作",unresolved:"未决事项",perceptions:"同一件事，各人怎样理解",reader_gap:"读者与人物的信息差"};
const sceneValid=computed(()=>!f.situation||Object.keys(sceneLabels).every(k=>scene.value[k]===f.confirmed_scene?.[k]));
const pending=ref(false),msg=ref(""),top=ref();
const sameChoice=computed(()=>enhanced.value===!!f.situation&&f.branch===branch.value&&f.opinion===opinion.value.trim());
const valid=computed(()=>sameChoice.value&&sameEvents.value&&sceneValid.value&&f.approved&&Object.keys(labels).every(k=>beat.value[k]===f.approved[k]));
const ready=computed(()=>valid.value&&scope.value.trim()&&samples.value.every(s=>s.trim().length>=20)&&new Set(samples.value.map(s=>s.replace(/\s+/g,""))).size===2);
const step=t=>{current.value=t;msg.value="";top.value.scrollIntoView({block:"nearest"})};
async function act(action){
  if(f.example){msg.value="教学稿仅供回放。请返回大纲，修改并保存后重新体检。";return}
  const notice=action==="beat"?"发送大纲、已确认资料、所选分支及意见，成功后替换后续节拍卡与草稿。":"发送勾选的结构化状态（不含出处原句）、确认的节拍卡、两段旧稿及指定范围。增强模式另含确认的场景快照、认知差与旧稿统计。成功后在本地保留样本与最新片段。";
  if(action!=="approve"&&!confirm(notice+"本次调用一次 DeepSeek-V4.1-Flash，预留 ¥0.10。"))return;
  if(action==="approve"&&f.draft&&!confirm("修改确认后旧片段将从当前流程移除，是否继续？"))return;
  const body={action,revision:f.revision,chapter:f.chapter,token:f.token,branch:branch.value,opinion:opinion.value.trim(),confirm:true,thinking:props.thinking};
  if(action==="beat")body.enhanced=enhanced.value;
  else {body.event_ids=selected.value;body.beat=beat.value;if(f.situation)body.situation=scene.value}
  if(action==="draft"){body.scope=scope.value;body.samples=samples.value}
  emit("busy",true);pending.value=true;msg.value="";
  try{
    const updated=await props.post("advance",body);
    top.value.scrollIntoView({block:"start"});
    emit("update",updated)
  }catch(e){msg.value=e.message}finally{pending.value=false;emit("busy",false)}
}
async function copy(){
  try{await navigator.clipboard.writeText(f.draft.output);msg.value="已复制片段"}
  catch{msg.value="请选中正文手动复制"}
}
</script>
<template>
<div ref="top" class="scene">
<p v-if="f.example">原创教学回放 · 全部为手写示例，未调用模型。可切换三步查看。实际创作请返回大纲并保存。</p>
<nav><button v-for="(t,i) in titles" :key="t" :aria-pressed="current===i" :disabled="i===1&&!sameChoice||i===2&&!valid" @click="step(i)">{{i+1}}　{{t}}</button>
<button @click="emit('edit')">返回大纲</button></nav>
<div class="bar"><small>本地工作稿 · 第 {{f.chapter}} 章 · 仅保留当前流程</small>
<label><input type="checkbox" :checked="thinking" @change="emit('toggle')">开启思考</label></div>
<template v-if="current===0">
<div class="grid"><article><h3>剧情风险</h3><p v-for="r in f.doctor.output.risks" :key="r">{{r}}</p></article>
<article><h3>两难问题</h3><p v-for="q in f.doctor.output.questions" :key="q">{{q}}</p></article></div>
<h3>选择一条走向</h3>
<div class="choices">
<button v-for="(b,i) in f.doctor.output.branches" :key="i" :aria-pressed="branch===i" @click="branch=i">
<strong>{{String.fromCharCode(65+i)}}　{{b.direction}}</strong><p>代价 · {{b.cost}}</p>铺垫 · {{b.setup}}</button>
</div>
<label>作者补充意见<textarea rows="2" v-model="opinion" maxlength="500" placeholder="要保留什么？绝不能发生什么？"></textarea></label>
<article><label><input type="checkbox" v-model="enhanced"> 场景连续性与声线</label>
<p v-if="enhanced">从体检资料提取当前状态与人物认知差，下一步由你核对。起草时统计两段旧稿的节奏。不会自动读取全书。</p></article>
<button class="go" :disabled="branch<0" @click="act('beat')">生成一页节拍卡</button>
</template>
<template v-if="current===1">
<p><b>已选 {{String.fromCharCode(65+branch)}}</b> · {{f.doctor.output.branches[branch].direction}}</p>
<p v-if="f.opinion">作者意见 · {{f.opinion}}</p>
<div class="grid"><label v-for="(v,k) in labels" :key="k">{{v}}<textarea :aria-label="v" v-model="beat[k]" maxlength="300" rows="3"></textarea></label></div>
<article v-if="f.situation"><h3>场景快照与认知差</h3>
<small>以下是根据前文生成的候选。核对离场者、持物与误读，缺少依据可填“不明”。只供作者起草，不写入人物记忆。</small>
<details v-if="outline"><summary>核对体检素材 · 注意区分推测与事实</summary><div class="prose">{{outline}}</div></details>
<div class="grid"><label v-for="(v,k) in sceneLabels" :key="k">{{v}}<textarea :aria-label="v" rows="3" maxlength="300" v-model="scene[k]"></textarea></label></div></article>
<article v-if="f.events?.length"><h3>有据可查的动作 · {{selected.length}} 条选中</h3>
<small>请核对主体、物件和时序。只把勾选项送入起草和动作检查，未匹配书库的句子仅定位到粘贴素材。</small>
<p v-for="s in f.events" :key="s.id"><label><input type="checkbox" v-model="ids" :value="s.id"> <b>{{s.entity}} · {{s.label}}</b> {{s.holder||s.location}}</label><br>
<small>{{s.evidence.block?'第 '+s.evidence.chapter+' 章 · '+s.evidence.block+' · 全书第 '+(s.evidence.offset+1)+' 字':'素材第 '+(s.evidence.start+1)+' 字'}}</small><br>{{s.evidence.quote}}</p></article>
<button v-if="valid" class="go" @click="step(2)">继续起草</button>
<button v-else class="go" :disabled="[...Object.values(beat),...Object.values(scene)].some(t=>!t.trim())" @click="act('approve')">确认节拍卡{{f.situation?'与场景快照':''}}</button>
<small> 确认只保存在本地，不调用模型。改动后须重新确认。</small>
</template>
<template v-if="current===2">
<details><summary>已确认节拍卡 · {{f.approved.goal}}</summary>
<p v-for="(label,k) in labels" :key="k"><b>{{label}}</b>　{{f.approved[k]}}</p></details>
<details v-if="f.confirmed_scene"><summary>已确认的场景快照与认知差</summary><p v-for="(v,k) in sceneLabels" :key="k"><b>{{v}}</b>　{{f.confirmed_scene[k]}}</p></details>
<p>选两段自己满意的旧稿，每段 20～1200 字。这里只参考声线，不沿用旧情节。</p>
<div class="grid"><label v-for="i in [1,2]" :key="i">旧稿 {{i}}<textarea :aria-label="'旧稿 '+i" v-model="samples[i-1]" maxlength="1200" rows="4"></textarea></label></div>
<label>指定片段<textarea aria-label="指定片段" rows="2" v-model="scope" maxlength="400" placeholder="从哪里开始，在哪个动作停笔，约多少字？"></textarea></label>
<button class="go" :disabled="!ready" @click="act('draft')">{{f.draft?"重新起草":"起草指定片段"}}</button>
<article v-if="f.draft"><button style="float:right" @click="copy">复制片段</button><h3>上次草稿 · {{f.draft.output.length}} 字符</h3><small>{{f.scope}}</small>
<p v-if="f.voice"><b>上次起草的声线指纹</b><br>段均 {{f.voice.段均字数}} 字 · 短段 {{Math.round(f.voice.短段占比*100)}}% · 对话 {{Math.round(f.voice.对话占比*100)}}% · 每百字问叹 {{f.voice.百字问叹}} 次，省略 {{f.voice.百字省略}} 次</p>
<div class="prose">{{f.draft.output}}</div></article>
<SceneReview v-if="f.review" :review="f.review"/>
</template>
<p role="status" v-if="msg||pending">{{pending?"正在处理…":msg}}</p>
<details v-if="!f.example" class="tracebox"><summary>Agent Trace · 已完成 {{[f.doctor,f.beat,f.draft].filter(Boolean).length}} 步</summary>
<template v-for="(item,i) in [f.doctor,f.beat,f.draft]" :key="i"><p v-if="item">{{titles[i]}} · {{item.trace.model}} · {{item.trace.total}} Tokens · {{item.trace.elapsed}} ms · 估算 ¥{{item.trace.low.toFixed(5)}} – {{item.trace.high.toFixed(5)}} · {{item.trace.thinking?'思考开启':'温度 '+item.trace.temperature}}</p></template>
</details>
</div>
</template>
<style scoped>
.scene{color:#21443c;overflow-wrap:anywhere}
nav,.bar{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:10px 0}
nav button:last-child{margin-left:auto}.bar{justify-content:space-between}
.grid,.choices{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin:12px 0}
.choices{grid-template-columns:repeat(auto-fit,minmax(215px,1fr))}
article,details{padding:14px;background:white;border-radius:10px;margin:10px 0}
h3{margin:0 0 8px}small,details{color:#47665d}
button,textarea{font:inherit;color:inherit;background:white;box-sizing:border-box;border:1px solid #c6d8cf;border-radius:9px;padding:8px 12px}
button,summary{cursor:pointer}button:disabled{opacity:.5;cursor:default}
.choices button{text-align:left;align-self:stretch}
.go,nav button[aria-pressed=true]{background:#165e52;color:white}
.choices button[aria-pressed=true]{background:#e3f2e9;border:2px solid #165e52}
textarea{display:block;width:100%;margin:4px 0 8px;resize:vertical}
.prose{white-space:pre-wrap;line-height:2;font:17px/2 serif;margin-top:14px}
@media(max-width:660px){.grid{grid-template-columns:1fr}}
</style>
