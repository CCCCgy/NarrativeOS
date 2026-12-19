"""Local P3 routes. Single process, one author, version-scoped works."""
import asyncio
import json
import os
import time
from pathlib import Path
from datetime import datetime, timezone, timedelta
from uuid import uuid4
from fastapi import HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, ConfigDict
import httpx
from tools.runtime_paths import VALIDATION, require_runtime_path

from app.story_live import Halt, agent, chunks
from app.story_memory import Fact, analyze, update, excerpt
from app import story_increment as inc

ROOT=VALIDATION/"author"



def safe(p):
    if require_runtime_path(p)!=p or p.is_symlink():
        raise RuntimeError("PATH")
    return p


def save(name, data):
    p=safe(ROOT/name)
    pending=safe(ROOT/(uuid4().hex+".pending"))
    with pending.open("x",encoding="utf8") as f:
        json.dump(data,f,ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(pending,p)


def load(name, default):
    p=safe(ROOT/name)
    return json.loads(p.read_text(encoding="utf8")) if p.exists() else default


def day():
    return datetime.now(timezone(timedelta(hours=8))).date().isoformat()


class Ledger:
    # One writer, durable pending reservation before each send. No automatic replay.
    def __init__(self, key):
        self.key=key

    daily_limit=1

    def reserve(self, step):
        entries=load("usage.json",[])
        entries=[r for r in entries if r.get("rejected")!="HTTP_401"]
        if any("usage" not in r or r["usage"]["high"]>0.10 for r in entries):
            raise Halt("UNSETTLED")
        if sum(r["usage"]["high"] for r in entries if r["day"]==day())+0.10>self.daily_limit:
            raise Halt("BUDGET")
        entries=load("usage.json",[])
        entries.append(dict(key=self.key,step=step,day=day()))
        save("usage.json",entries)

    def settle(self, step, usage):
        entries=load("usage.json",[])
        r=entries[-1]
        if r["key"]!=self.key or r["step"]!=step or "usage" in r:
            raise Halt("UNSETTLED")
        r["usage"]=usage
        save("usage.json",entries)
        if usage["high"]>0.10:
            raise Halt("BUDGET")


class Command(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    key:str=Field(pattern=r"^[0-9a-f]{32}$")
    text:str=Field(min_length=1,max_length=320)
    revision:int
    confirm:bool
    evaluation:bool=False
    blind:bool=False
    extract:str=""
    unit:str=Field(default="",max_length=64)
    bounded:bool=False


class Edit(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    revision:int
    op:str
    value:str=Field(default="",max_length=180)
    fact:Fact|None=None


def credential():
    return os.environ.get("DEEPSEEK_API_KEY","").strip()


def filename(book):
    return "dialog.json" if book=="wudu" else "dialog-"+book+".json"


def state(book):
    data=load(filename(book),dict(revision=0,notes=[],turns=[]))
    if data.get("book",book)!=book or any(
            ref.get("book","wudu")!=book for turn in data["turns"]
            for ref in turn.get("refs",{}).values()):
        raise HTTPException(409,"记忆或引用与当前书籍版本不符")
    if any(f.get("book")!=book for f in data.get("facts",[])):
        raise HTTPException(409,"知识库与当前书籍版本不符")
    data["book"]=book
    return data


def commit(s,book):
    if s.get("book",book)!=book:
        raise HTTPException(409,"无法跨书写入记忆")
    s["book"]=book
    s["revision"]+=1
    save(filename(book),s)


def attach(app, blocks):
    from sample_story import CHAPTERS
    from app.novel_library import Library
    library=Library([title for title,_ in CHAPTERS],blocks)
    library.attach(app)
    safe(ROOT).mkdir(exist_ok=True)
    active={}
    import sys
    from room_api import attach_room
    attach_room(app,library,active,sys.modules[__name__])

    def validate(req,rev,book):
        volume=library.get(book)
        if req.headers.get("origin")!="http://127.0.0.1:18765" or req.headers.get("x-p3")!=book:
            raise HTTPException(403)
        if active or state(book)["revision"]!=rev:
            raise HTTPException(409,"正在处理任务或会话已变化，请刷新后再试。")

        return volume

    def snapshot(book):
        s=state(book)
        s.pop("retired",None)
        s["completed"]=len(s.pop("progress",{}))
        s["analysis"]=analyze(s.get("facts",[]))
        return s

    @app.get("/api/p3/plan")
    async def estimate(book:str,first:int,last:int):
        volume=library.get(book)
        plan=inc.plan(volume,state(book),first,last)
        spent=sum(r.get("usage",{}).get("high",0) for r in load("usage.json",[]) if r["day"]==day())
        return dict(**plan,remaining=round(max(0,1-spent),5))

    @app.get("/api/p3/asof")
    async def asof(book:str,limit:int):
        volume=library.get(book)
        if limit not in volume.pages:
            raise HTTPException(422)
        return inc.overview(state(book),limit)

    @app.get("/api/p3/benchmark")
    async def benchmark():
        return []

    @app.get("/api/p3")
    async def session(book:str="wudu"):
        library.get(book)
        return dict(**snapshot(book),active=bool(active),ready=bool(credential()),
                    pending=any("usage" not in r and r.get("rejected")!="HTTP_401" for r in load("usage.json",[])))

    @app.post("/api/p3/edit")
    async def edit(req:Request,c:Edit,book:str="wudu"):
        volume=validate(req,c.revision,book)
        s=state(book)
        if c.op in ("approve","reject"):
            inc.review(s,volume,c.value,c.op=="approve",c.fact)
        elif c.op in ("fact","retire"):
            update(s,volume,c.op,c.fact,c.value)
        elif c.op=="new":
            s["turns"]=[]
        elif c.op=="add" and c.value and c.value not in s["notes"] and len(s["notes"])<20:
            s["notes"].append(c.value)
        elif c.op=="drop" and c.value in s["notes"]:
            s["notes"].remove(c.value)
        else:
            raise HTTPException(422,"记忆重复、为空或已满。")
        commit(s,book)
        return snapshot(book)

    @app.post("/api/p3/cancel/{key}")
    async def cancel(key:str,req:Request,book:str="wudu"):
        if req.headers.get("x-p3")!=book or req.headers.get("origin")!="http://127.0.0.1:18765":
            raise HTTPException(403)
        if (book,key) in active:
            active[book,key].cancel()
        return {"ok":True}

    @app.post("/api/p3/stream")
    async def run(req:Request,c:Command,book:str="wudu",chapter:int=1):
        volume=validate(req,c.revision,book)
        if not c.confirm or chapter not in volume.pages:
            raise HTTPException(403)
        if any(r["key"]==c.key for r in load("usage.json",[])):
            raise HTTPException(409,"该请求已发送，不会自动重发。")
        secret=credential()
        if not secret:
            raise HTTPException(409,"后端未配置 DeepSeek 密钥")
        s=state(book)
        if c.unit and (c.extract or c.evaluation or c.bounded):
            raise HTTPException(422)
        if c.bounded and (c.evaluation or c.extract or chapter<1):
            raise HTTPException(422)
        part=inc.source_for(volume,s,chapter,c.unit) if c.unit else None
        if c.blind and not c.evaluation:
            raise HTTPException(422)
        if c.extract and (c.evaluation or c.extract not in volume.blocks or not c.extract.startswith(f"ch{chapter}-")):
            raise HTTPException(422)
        if c.evaluation or c.extract:
            s=dict(revision=s["revision"],notes=[],turns=[])
        queue=asyncio.Queue()
        events=[]
        started=time.perf_counter()

        async def emit(event,**data):
            msg=dict(event=event,**data)
            if event not in ("delta","draft.clear"):
                msg.update(seq=len(events)+1,elapsed_us=int((time.perf_counter()-started)*1e6))
                events.append(msg)
            queue.put_nowait(msg)

        async def produce():
            try:
                await emit("run.started")
                limit=chapter if c.bounded else None
                memory=[] if part else inc.context(s.get("facts",[]),c.text,chapter,limit)
                async with httpx.AsyncClient(timeout=25,trust_env=False,follow_redirects=False) as client:
                    result=await asyncio.wait_for(agent(c.text,[] if part else s["turns"],[] if part else s["notes"],volume.blocks,
                        Ledger(c.key),lambda data:chunks(client,data,secret),emit,volume=volume,chapter=None if c.blind else chapter,
                        memory=memory,limit=limit,
                        source=excerpt(volume,c.extract) if c.extract else part),90)
                if part:
                    inc.checkpoint(s,volume,c.unit,chapter,result)
                await emit("run.answered")
                turn=dict(text=c.text,events=events,**result)
                if not part:
                    s["turns"]=(s["turns"]+[turn])[-20:]
                if not c.evaluation and not c.extract:
                    commit(s,book)
                queue.put_nowait(dict(event="done",turn=turn,revision=s["revision"]))
            except (Exception,asyncio.CancelledError) as exc:
                reason=str(exc) if isinstance(exc,Halt) else (
                    "CANCELLED" if isinstance(exc,asyncio.CancelledError) else "TRANSPORT")
                if reason=="HTTP_401":
                    entries=load("usage.json",[])
                    if entries and entries[-1]["key"]==c.key and "usage" not in entries[-1]:
                        entries[-1]["rejected"]=reason
                        save("usage.json",entries)
                await emit("run.failed",reason=reason)
            finally:
                active.pop((book,c.key),None)
                queue.put_nowait(None)

        task=asyncio.create_task(produce())
        active[book,c.key]=task
        def cleanup(finished):
            if active.get((book,c.key)) is finished:
                active.pop((book,c.key),None)
                queue.put_nowait(None)
        task.add_done_callback(cleanup)

        async def stream():
            try:
                while True:
                    try:
                        msg=await asyncio.wait_for(queue.get(),5)
                    except asyncio.TimeoutError:
                        yield ": ping\n\n"
                        continue
                    if msg is None:
                        return
                    yield "data: "+json.dumps(msg,ensure_ascii=False)+"\n\n"
            finally:
                if not task.done():
                    task.cancel()
        return StreamingResponse(stream(),media_type="text/event-stream",
                                 headers={"X-Accel-Buffering":"no"})
