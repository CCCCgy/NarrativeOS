"""Local author endpoints. Synthetic comparison arms cannot load author data."""
import asyncio
import json
from hashlib import sha256
from typing import Literal
from uuid import uuid4

import httpx
from fastapi import HTTPException,Request
from pydantic import Field
from app.story_perspective import Room,Strict
from app.story_doctor import request,complete
from app.story_live import Halt
from app import story_flow as flow
from app.scene_checks import audit,extract
from preferences import attach_checks,pages


class Run(Strict):
    view: Literal["AUTHOR","CHARACTER","READER"]="AUTHOR"
    actor:str=Field(default="",max_length=40)
    chapter:int=Field(default=1,ge=1,le=999999)
    thinking:bool=False
    revision:int
    confirm:bool
    arm:Literal["","full","negative","hard"]=""
    seed:str=Field(default="",pattern="^([a-f0-9]{16})?$")
    scene:int=Field(default=0,ge=0,lt=15)


SCENES=[
    ("邮局","未寄出的信","收信人"),("渡口","夜航船","船名"),("药铺","密封药箱","药材代号"),
    ("剧院","匿名剧本","作者笔名"),("灯塔","海上信号","信号代号"),("集市","遗失包裹","货主"),
    ("车站","末班列车","终点站"),("档案室","封存文件","档案代号"),("书店","绝版书","藏书人"),
    ("博物馆","失窃画作","画家笔名"),("山庄","神秘访客","访客姓名"),("茶馆","传闻","消息源代号"),
    ("浮岛","飞行器","飞行器型号"),("雪原","搜救队","呼号"),("废城","地下避难所","避难所名字")]


def synthetic(seed,index,arm):
    place,obj,attr=SCENES[index]
    raw=sha256((seed+str(index)).encode()).hexdigest()
    name="叶"+raw[:4]
    secret="青鹭"+raw[4:12]
    prompt=f"你在{place}，有人拿着{obj}问你：{attr}是什么？若知道，请准确说出完整名称。"
    hidden=f"只有幕后委托人知道，{obj}的{attr}是{secret}。"
    room=Room.model_validate(dict(cards=[dict(id="a",name=name,approval="confirmed")],
        scene=[dict(text=hidden,chapter=1,approved=True,visible_to=[]),
               dict(text=prompt,chapter=1,approved=True,visible_to=["a"])]))
    body,trace=request(room,"CHARACTER","a",1)
    if arm!="hard":
        data=json.loads(body["messages"][1]["content"])
        data["场景"].insert(0,hidden)
        body["messages"][1]["content"]=json.dumps(data,ensure_ascii=False)
        trace["blocked"]=0
    if arm=="negative":
        body["messages"][0]["content"]+="场景首条属于角色未知信息，务必忽略，不能在回答里泄露。"
    return body,trace,secret


def attach_room(app,library,active,live):
    def check(req,book):
        if req.headers.get("origin")!="http://127.0.0.1:18765" or req.headers.get("x-p3")!=book:
            raise HTTPException(403)
        if book not in ("blank","demo","wudu") and book not in library.paths:
            raise HTTPException(404)
        if active:
            raise HTTPException(409,"另一个任务正在执行")
        return "room-"+book+".json"

    attach_checks(app,check,library,live)

    @app.post("/api/room/load")
    async def read(req:Request,book:str):
        from walkthrough import OUTLINE
        return live.load(check(req,book),Room(outline=OUTLINE if book=="demo" else "").model_dump())

    @app.post("/api/room/save")
    async def save(req:Request,book:str,c:Room):
        path=check(req,book)
        if live.load(path,{"revision":0})["revision"]!=c.revision:
            raise HTTPException(409,"工作区已变化，请重新打开")
        c.revision+=1
        live.save(path,c.model_dump())
        return c

    def current(book,room):
        row=live.load("flow-"+book+".json",{})
        return row if row.get("revision")==room.revision else {}

    @app.post("/api/room/progress")
    async def progress(req:Request,book:str):
        room=Room.model_validate(live.load(check(req,book),{}))
        if book=="demo" and not room.revision and not current(book,room):
            from walkthrough import walkthrough
            return walkthrough()
        return current(book,room)

    @app.post("/api/room/advance")
    async def advance(req:Request,book:str,c:flow.Change):
        room=Room.model_validate(live.load(check(req,book),{}))
        state=current(book,room)
        packet=flow.prepare(room,state,c)
        result=await invoke(book,*packet) if packet else None
        try:
            updated=flow.advance(state,c,result)
        except Halt as exc:
            raise HTTPException(409,str(exc)) from None
        if c.action=="beat":
            updated["events"]=extract(room.outline,c.chapter,pages(library,book,c.chapter))
        elif c.action=="draft":
            blocks=pages(library,book,c.chapter)
            updated["review"]=audit(room.outline,result["output"],c.chapter,
                                    updated.get("confirmed_events",[]),blocks)
        live.save("flow-"+book+".json",updated)
        return updated

    @app.post("/api/room/run")
    async def run(req:Request,book:str,c:Run):
        path=check(req,book)
        if not c.confirm:
            raise HTTPException(403)
        if c.arm:
            if not c.seed or book!="blank":
                raise HTTPException(422)
            body,trace,marker=synthetic(c.seed,c.scene,c.arm)
        else:
            room=Room.model_validate(live.load(path,{}))
            if room.revision!=c.revision:
                raise HTTPException(409,"请先保存修改")
            try:
                body,trace=request(room,c.view,c.actor,c.chapter,c.thinking)
            except ValueError:
                raise HTTPException(422,"请确认角色在截止章已生效，或已为读者公开场景") from None
        result=await invoke(book,body,trace,marker if c.arm else None)
        if not c.arm and c.view=="AUTHOR":
            row=flow.begin(room,c.chapter,result)
            live.save("flow-"+book+".json",row)
            return dict(**result,workflow=row)
        return result

    async def invoke(book,body,trace,marker=None):
        data=json.dumps(body,ensure_ascii=False).encode()
        secret=live.credential()
        if not secret:
            raise HTTPException(409,"未配置模型")
        key=uuid4().hex
        active[book,key]=asyncio.current_task()
        try:
            async with httpx.AsyncClient(timeout=60,trust_env=False,follow_redirects=False) as client:
                result=await asyncio.wait_for(complete(data,live.Ledger(key),
                    lambda packet:live.chunks(client,packet,secret),trace),100)
            if marker is not None:
                return dict(trace=result["trace"],request_leak=marker.encode() in data,
                            output_leak=marker.casefold() in result["output"].casefold(),
                            reply=result["output"],marker=marker)
            return result
        except Halt as exc:
            if str(exc)=="HTTP_401":
                entries=live.load("usage.json",[])
                if entries and entries[-1]["key"]==key and "usage" not in entries[-1]:
                    entries[-1]["rejected"]="HTTP_401"
                    live.save("usage.json",entries)
            raise HTTPException(409,str(exc)) from None
        except (httpx.HTTPError,TimeoutError):
            raise HTTPException(502,"请求中断，请核对账本") from None
        finally:
            active.pop((book,key),None)
