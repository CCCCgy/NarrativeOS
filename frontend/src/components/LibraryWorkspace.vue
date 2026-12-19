<script setup>
import {computed,ref,onMounted,nextTick} from "vue";
import WritingWorkbench from "./WritingWorkbench.vue";
import LiveAssistant from "./LiveAssistant.vue";

const catalog=ref([]),book=ref(),current=ref(),blocks=ref([]),assistant=ref(),tools=ref(false);
const loading=ref(false),error=ref(""),paper=ref(),selected=ref(null),back=ref(null);
const tab=ref("目录"),filter=ref(""),query=ref(""),mode=ref("exact"),hits=ref(null),offset=ref(0);
const running=ref(false),only=ref(false),lastQuery=ref(""),resultBox=ref();
const chapter=computed(()=>current.value?.number);
const position=computed(()=>book.value?.chapters.findIndex(c=>c.number===chapter.value));
const list=computed(()=>{
  const q=filter.value.trim();
  if(!q)return book.value.chapters;
  const n=q.match(/^第?(\d+)章?$/);
  return book.value.chapters.filter(c=>n?c.number===Number(n[1]):c.title.includes(q));
});
let requestId=0;
function status(s){error.value=s}
async function get(path){
  const res=await fetch("/api/library"+path);
  if(!res.ok)throw Error("无法加载书库，请检查作品版本或检索词。");
  return res.json()
}
const path=()=>"/"+book.value.id;
const label=c=>c.kind==="chapter"?"第 "+c.number+" 章":c.title;
const cut=(s,a,b)=>Array.from(s).slice(a,b).join("");
const record=()=>({number:chapter.value,top:paper.value?.scrollTop||0});
function remember(){
  if(book.value&&current.value&&!loading.value)
    localStorage.setItem("reader."+book.value.id,JSON.stringify(back.value||record()))
}
function center(){
  const item=document.querySelector(".shelf .active");
  if(item)item.parentElement.scrollTop=item.offsetTop-item.parentElement.clientHeight/2
}
function closeNarrow(){
  if(matchMedia("(max-width:1040px)").matches)
    document.querySelectorAll(".workbench-close").forEach(b=>{if(b.offsetWidth)b.click()})
}
async function openBook(id){
  if(loading.value||assistant.value?.busy)return;
  remember(); loading.value=true;status("");requestId++;running.value=false;
  try{
    const data=await get("/"+id);
    let saved;
    try{saved=JSON.parse(localStorage.getItem("reader."+id))}catch{}
    const section=data.chapters.find(c=>c.number===saved?.number)
      ||data.chapters.find(c=>c.kind==="chapter")||data.chapters[0];
    const page=await get("/"+id+"/chapter/"+section.number);
    book.value=data;current.value=section;blocks.value=page.blocks;
    localStorage.setItem("library.active",id);
    document.title=data.title+" · NarrativeOS";
    selected.value=back.value=hits.value=null;tools.value=only.value=false;
    query.value=lastQuery.value=filter.value="";tab.value="目录";mode.value="exact";
    await nextTick();
    paper.value.scrollTop=saved?.top||0;center();
  }catch(e){status(e.message)}finally{loading.value=false}
}
async function navigate(n,refData=null,top=0){
  if(loading.value)return;
  const section=book.value.chapters.find(c=>c.number===n);
  if(!section)return status("来源章节不存在");
  loading.value=true;status("");
  try{
    const page=await get(path()+"/chapter/"+n);
    if(refData){
      const b=page.blocks.find(b=>b.id===refData.block);
      if((refData.book??"wudu")!==page.book||!b||b.version!==refData.version||
          cut(b.text,refData.start,refData.end)!==refData.quote)throw Error("作品或版本不匹配，请重新查证。");
      if(!back.value)back.value=record();
    }else back.value=null;
    selected.value=refData;
    current.value=section;blocks.value=page.blocks;tools.value=false;
    if(only.value){requestId++;running.value=false;hits.value=null}
    closeNarrow();
    await nextTick();
    if(refData)paper.value.querySelector("mark")?.scrollIntoView({block:"center"});
    else paper.value.scrollTop=top;
    center()
  }catch(e){status(e.message)}finally{loading.value=false;remember()}
}
function locate(c){navigate(Number(c.block.split("-")[0].slice(2)),c)}
function resetResults(){requestId++;hits.value=null;running.value=false}
async function search(skip=0){
  if(!query.value.trim())return;
  const id=++requestId;
  const params=new URLSearchParams({q:query.value.trim(),mode:mode.value,offset:skip});
  if(only.value)params.set("chapter",chapter.value);
  running.value=true;status("");
  try{
    const r=await get(path()+"/search?"+params);
    if(id!==requestId)return;
    offset.value=skip;hits.value=r;lastQuery.value=query.value.trim();
    await nextTick();if(resultBox.value)resultBox.value.scrollTop=0;
  }catch(e){if(id===requestId)status(e.message)}finally{if(id===requestId)running.value=false}
}
function selection(){
  const s=window.getSelection();
  const t=s?.toString().trim();
  if(!t||!paper.value.contains(s.anchorNode))return status("请先选中一段正文。");
  const p=s.anchorNode.parentElement.closest("[data-bid]");
  ask("请回查 ["+p.dataset.bid+"]，根据原文解释「"+cut(t,0,100)+"」，并给出依据。")
}
function ask(text){
  status(""); tools.value=false;
  if(!document.querySelector(".writing-workbench.with-assistant"))
    document.querySelector('[aria-controls="workbench-assistant"]').click();
  assistant.value.setText(text);
  nextTick(()=>document.querySelector(".composer textarea")?.focus())
}
function askHit(c){ask("请回查 ["+c.block+"] 及相邻段落，说明这里与「"+lastQuery.value+"」相关的情节。请标注原文编号。")}
onMounted(async()=>{
  try{
    const res=await get("");catalog.value=res.books;
    const saved=localStorage.getItem("library.active");
    await openBook(res.books.some(b=>b.id===saved)?saved:res.default);
  }catch(e){status(e.message)}
});
</script>
<template>
<div class="folio library">
  <div class="brandbar">
    <b><svg viewBox="0 0 24 24"><path d="M3 4q5-2 9 1 4-3 9-1v15q-5-2-9 1-4-3-9-1z M12 5v15"/></svg>NarrativeOS</b>
    <label>作品库
      <select :value="book?.id" aria-label="切换作品" :disabled="loading||assistant?.busy" @change="openBook($event.target.value)">
        <option v-for="b in catalog" :key="b.id" :value="b.id">{{b.title}} · {{b.count}} 章</option>
      </select>
    </label><span class="badge">●　DeepSeek · 按次确认</span>
  </div>
  <div v-if="error" class="warn" role="alert">{{error}} <button @click="status('')">关闭</button></div>
  <WritingWorkbench v-if="book" :key="book.id" v-model:showTools="tools" :chapter-id="String(chapter)" :composing="false" assistant-open>
    <template #location>{{label(current)}} <span v-if="current.kind==='chapter'"> · {{current.title}}</span></template>
    <template #tools><h3>查证原文</h3><p>选中正文后，将选区和段落号加入提问框。确认前不会发送给模型。</p>
      <button @pointerdown.prevent @click="selection">询问选区</button>
    </template>
    <Teleport defer to="#workbench-outline-slot">
      <div class="shelftop">
        <h2>{{book.title}}</h2>
        <small>{{book.paragraphs.toLocaleString()}} 段 · 本地索引</small>
        <nav><button v-for="t in ['目录','全文检索']" :key="t" :aria-pressed="tab===t" @click="tab=t;nextTick(center)">{{t}}</button></nav>
      </div>
      <template v-if="tab==='目录'">
        <input v-model="filter" aria-label="查找章节" placeholder="输入章号或标题" @keydown.enter="list.length&&navigate(list[0].number)">
        <div class="shelf">
          <button v-for="c in list" :key="c.number" class="chapter" :class="{active:c.number===chapter}" @click="navigate(c.number)">
            <small>{{c.kind==='chapter'?c.number:'·'}}</small><span>{{c.title}}</span>
          </button>
          <p v-if="!list.length">没有匹配的章节</p>
        </div>
      </template>
      <template v-else>
        <form @submit.prevent="search()">
          <input v-model="query" @input="resetResults" maxlength="64" placeholder="多词用空格分开" aria-label="全文关键词">
          <div class="options"><select v-model="mode" aria-label="匹配方式" @change="resetResults"><option value="exact">同段精确</option><option value="related">相关排序</option><option value="hybrid">混合重排 · 最多 300 段</option></select>
          <label><input type="checkbox" v-model="only" @change="resetResults">本章</label>
          <button :disabled="running||!query.trim()">搜索</button></div>
        </form>
        <small v-if="hits">{{hits.total.toLocaleString()}} 段 · {{hits.ms}} ms</small>
        <div ref="resultBox" class="shelf" v-if="hits">
          <p v-if="!hits.total">没有匹配段落，可换用短词或相关排序。</p>
          <div class="hit" v-for="c in hits.items" :key="c.block">
            <button @click="locate(c)"><strong>{{c.block.replace(/ch(\d+)-(\d+)/,'第 $1 章 · 第 $2 段')}}</strong><br>{{c.quote}}</button>
            <button class="cite" @click="askHit(c)">问助手 ↗</button>
          </div>
        </div>
        <div class="options" v-if="hits?.total>20"><button :disabled="!offset" @click="search(offset-20)">上一页</button>{{offset/20+1}}<button :disabled="offset+20>=hits.total" @click="search(offset+20)">下一页</button></div>
      </template>
    </Teleport>
    <main ref="paper" @scroll.passive="remember">
      <article><small class="eyebrow">{{label(current)}}　·　{{blocks.length}} 段</small>
        <h1>{{current.title}}</h1><div class="rule"></div>
        <p v-for="b in blocks" :data-bid="b.id" :key="b.id"><template v-if="selected?.block===b.id">{{cut(b.text,0,selected.start)}}<mark>{{selected.quote}}</mark>{{cut(b.text,selected.end)}}</template><template v-else>{{b.text}}</template></p>
        <div class="end">◆</div>
      </article>
    </main>
    <footer><button :disabled="position<=0" @click="navigate(book.chapters[position-1].number)">← 上一章</button>
      <button v-if="back" @click="navigate(back.number,null,back.top)">返回阅读位置</button>
      <span v-else>{{loading?'读取中…':'原文只读'}}</span>
      <button :disabled="position>=book.chapters.length-1" @click="navigate(book.chapters[position+1].number)">下一章 →</button></footer>
    <Teleport defer to="#workbench-assistant-slot">
      <LiveAssistant ref="assistant" :book-id="book.id" :title="book.title" :chapter="chapter" @locate="locate"/>
    </Teleport>
  </WritingWorkbench>
  <p v-else-if="!error">正在建立本地索引…</p>
</div>
</template>
<style>
.library .brandbar label{margin-left:20px;white-space:nowrap;min-width:0}
.library .brandbar select{background:#295351;color:white;max-width:min(50vw,420px);border:0;border-radius:6px;font:inherit;padding:8px}
.library .workbench-outline{width:clamp(248px,20vw,320px);display:flex;flex-direction:column;overflow:hidden;padding:15px}
#workbench-outline-slot{min-height:0;display:flex;flex-direction:column;flex:1;gap:9px}
.shelftop h2{font-size:19px;line-height:1.5;margin:5px 0}
.shelftop nav,.options{display:flex;align-items:center;justify-content:space-between;margin-top:10px}
.shelftop nav button{flex:1}
.shelftop [aria-pressed=true],.options button{background:#155b51;color:white}
.options{font-size:12px}
.options select{max-width:90px;font:inherit}
.library .workbench-outline input:not([type]),.options select{width:100%;padding:8px;background:white;border:1px solid #d3ddd6;border-radius:7px;font-family:inherit}
.shelf{min-height:0;flex:1;overflow:auto;position:relative;scrollbar-width:thin}
.shelf .chapter{margin:0 0 2px;display:flex;align-items:baseline;padding:10px 5px}
.shelf .chapter small{min-width:28px;margin-right:6px;text-align:center}
.hit{padding:9px 0;border-bottom:1px solid var(--line)}
.hit button{text-align:left;line-height:1.65;font-size:13px;overflow-wrap:anywhere}
.hit strong{color:var(--ink)}
.library article p{overflow-wrap:anywhere}
.warn{position:fixed;top:10px;left:25%;z-index:10;background:#fff2cd;padding:6px 16px}
@media(max-width:800px){.library .badge{display:none}.library .brandbar b{font-size:0}.library .brandbar label{margin:0}.library .brandbar select{max-width:65vw}.library footer button{padding:6px}}
</style>
