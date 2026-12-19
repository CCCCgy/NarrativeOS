"""Chapter checkpoints and bounded, evidence-backed memory retrieval."""
import json
from hashlib import sha256
from uuid import uuid4

from fastapi import HTTPException
from app.story_memory import Fact, analyze, canonical, position, recall, update


def units(book, chapter):
    """Never drop a paragraph tail. Each request covers <= 20 blocks / 1800 characters."""
    part = {}
    size = 0
    for b in book.pages[chapter]:
        text = b["text"]
        for i in range(0,len(text),1800):
            chunk = text[i:i+1800]
            if part and (size+len(chunk)>1800 or len(part)>=20 or b["id"] in part):
                yield part
                part,size = {},0
            part[b["id"]] = chunk
            size += len(chunk)
    if part:
        yield part


def fingerprint(source, index):
    raw=json.dumps([index,source],ensure_ascii=False,sort_keys=True).encode()
    return sha256(raw).hexdigest()


def plan(book,s,first,last):
    if not 1<=first<=last<=max(book.pages):
        raise HTTPException(422,"请检查章节范围")
    pending=[]
    done=chars=0
    for chapter in range(first,last+1):
        if chapter not in book.pages:
            raise HTTPException(422,"章节不存在")
        for i,part in enumerate(units(book,chapter)):
            key=fingerprint(part,i)
            if key in s.get("progress",{}):
                done+=1
                continue
            pending.append(dict(chapter=chapter,unit=key))
            chars+=sum(map(len,part.values()))
    n=len(pending)
    # Planning heuristic including schema, source, and typical structured output.
    tokens=int(chars*1.2)+n*850
    return dict(steps=pending,done=done,characters=chars,tokens=tokens,
                estimate=round((tokens*2+n*400*6)/1_000_000,5))


def source_for(book,s,chapter,key):
    if key not in s.get("progress",{}):
        for i,src in enumerate(units(book,chapter)):
            if fingerprint(src,i)==key:
                return src
    raise HTTPException(409,"分片已完成或发生变化，请重新估算")


def signature(f):
    return (f["kind"],canonical(f["subject"]),canonical(f["predicate"]),
            canonical(f["value"]),f["scope"],position(f)[0])


def checkpoint(s,book,key,chapter,result):
    try:
        parsed=json.loads(result["reply"])
        if not isinstance(parsed["facts"],list) or (parsed["facts"] and not result["drafts"]):
            raise ValueError
    except (TypeError,KeyError,ValueError):
        from app.story_live import Halt
        raise Halt("INVALID_DRAFT")
    queue=s.setdefault("review",[])
    known={signature(f) for f in queue+s.get("facts",[])}
    for f in result["drafts"]:
        if signature(f) not in known:
            queue.append(dict(**f,id=uuid4().hex,book=book.key))
            known.add(signature(f))
    s.setdefault("progress",{})[key]=dict(chapter=chapter,usage=result["usage"])


def review(s,book,uid,accept,fact):
    rows=s.get("review",[])
    r=next((x for x in rows if x["id"]==uid and x["book"]==book.key),None)
    if not r:
        raise HTTPException(409,"候选已处理")
    if accept:
        data=fact or Fact.model_validate({k:r[k] for k in Fact.model_fields})
        if data.block!=r["block"]:
            raise HTTPException(422,"不能变更候选的原文出处")
        update(s,book,"fact",data,None)
    rows.remove(r)


def context(rows,question,chapter,limit=None):
    visible=[f for f in rows if limit is None or position(f)[0]<=limit]
    seeds=recall(visible,question,chapter)
    # Expand named endpoints through up to two hops, including the reverse direction.
    nodes={f["subject"] for f in visible if f["subject"] in question}
    nodes.update(f["value"] for f in visible if f["kind"]=="关系" and f["value"] in question)
    aliases={}
    for f in visible:
        if f["kind"]=="人物" and f["predicate"]=="别名":
            aliases.setdefault(f["value"],set()).add(f["subject"])
    for name,targets in aliases.items():
        if name in question and len(targets)==1:
            nodes.update(targets)
    edges=sorted((f for f in visible if f["kind"]=="关系"),key=position,reverse=True)
    links=[]
    for _ in range(2):
        found=set()
        hop=[]
        for e in edges:
            endpoints={e["subject"],e["value"]}
            if nodes & endpoints and endpoints-nodes:
                hop.append(e)
                found.update(endpoints)
        if hop:
            links.append(hop[0])
        nodes.update(found)
    adjacent=[f for f in sorted(visible,key=position,reverse=True)
              if f["subject"] in nodes and f["kind"]!="关系"]
    merged=[]
    for f in seeds[:2]+links[:2]+adjacent+seeds[2:]:
        clean={k:f[k] for k in Fact.model_fields}
        if clean not in merged:
            merged.append(clean)
        if len(merged)==6:
            break
    return merged


def overview(s,limit):
    rows=[r for r in s.get("facts",[]) if position(r)[0]<=limit]
    latest={}
    for f in sorted(rows,key=position):
        if f["kind"]=="事件":
            continue
        key=(f["kind"],f["subject"],f["value"] if f["kind"]=="关系" else f["predicate"])
        if f["predicate"]=="别名":
            key+= (f["value"],)
        latest[key]=f
    return dict(rows=rows,latest=list(latest.values()),analysis=analyze(rows))
