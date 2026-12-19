"""Private single-author ballot. Keep the mapping off the wire until the last vote."""
from collections import Counter
from itertools import permutations
from random import SystemRandom
from uuid import uuid4
from fastapi import HTTPException
from pydantic import Field
from app.story_perspective import Strict
from app.scene_checks import audit,extract

BOOK="wudu"
DATA="p56-candidates.json"
VOTES="p56-preferences.json"


class Inspect(Strict):
    text:str=Field(min_length=1,max_length=4000)
    draft:str=Field(min_length=1,max_length=5000)
    chapter:int=Field(ge=1,le=999999)


class Vote(Strict):
    token:str
    choice:int=Field(ge=0,le=3)


def ballot(live,vote=None):
    deck=live.load(DATA,None)
    if not deck or deck["book"]!=BOOK or len(deck["cases"])!=12:
        raise HTTPException(404,"本机没有导入已封存的 12 组稿件")
    state=live.load(VOTES,None)
    if not state:
        if vote:
            raise HTTPException(409,"请先打开盲评")
        orders=[''.join(x) for x in permutations('ABC')]*2
        SystemRandom().shuffle(orders)
        state=dict(dataset=deck["dataset"],orders=orders,token=uuid4().hex,votes=[])
        live.save(VOTES,state)
    if deck["dataset"]!=state["dataset"]:
        raise HTTPException(409,"数据集版本不一致")
    count=len(state["votes"])
    if vote:
        if count>=12 or state["token"]!=vote.token:
            raise HTTPException(409,"本题已提交，请重新打开盲评")
        answer=state["orders"][count][vote.choice] if vote.choice<3 else "none"
        state["votes"].append(dict(chapter=deck["cases"][count]["chapter"],answer=answer))
        state["token"]=uuid4().hex
        live.save(VOTES,state)
        count+=1
    if count==12:
        return dict(count=count,tally=Counter(x["answer"] for x in state["votes"]),
                    votes=state["votes"],orders=state["orders"])
    case=deck["cases"][count]
    return dict(token=state["token"],count=count,chapter=case["chapter"],text=case["text"],
                samples=case["samples"],drafts=[case["drafts"][a] for a in state["orders"][count]])


def pages(library,book,chapter):
    if book=="wudu" or book in library.paths:
        return library.get(book).pages.get(chapter,[])
    return []


def attach_checks(app,check,library,live):
    from demo_cards import demo_deck
    if live.load(DATA,None) is None:
        live.save(DATA,demo_deck())
    from fastapi import Request

    @app.post("/api/room/inspect")
    async def inspect(req:Request,book:str,c:Inspect):
        check(req,book)
        blocks=pages(library,book,c.chapter)
        return audit(c.text,c.draft,c.chapter,extract(c.text,c.chapter,blocks),blocks)

    @app.post("/api/room/ballot")
    async def start(req:Request,book:str):
        check(req,book)
        if book!=BOOK:
            raise HTTPException(404,"仅在本次评测作品中开放")
        return ballot(live)

    @app.post("/api/room/vote")
    async def submit(req:Request,book:str,c:Vote):
        check(req,book)
        if book!=BOOK:
            raise HTTPException(404)
        return ballot(live,c)
