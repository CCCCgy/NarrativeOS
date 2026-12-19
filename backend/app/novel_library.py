"""Local-only edition catalogue, chapter paging and Chinese bigram retrieval."""
from array import array
from functools import lru_cache
from hashlib import sha256
import json
import math
from pathlib import Path
from threading import Lock
from time import perf_counter
import re

from fastapi import HTTPException, Query
from tools.runtime_paths import VALIDATION, require_runtime_path

ROOT = VALIDATION / "novel-library"


def safe(path):
    if (require_runtime_path(path) != path or path.is_symlink()
            or getattr(path, "is_junction", lambda: False)()):
        raise ValueError("Invalid library path")
    return path


def metadata(path):
    return json.loads(safe(path).read_bytes())


def grams(word):
    return {word[i:i+2] for i in range(len(word)-1)}


class Book:
    def __init__(self, key, title, chapters, blocks):
        self.key, self.title, self.chapters, self.blocks = key, title, chapters, blocks
        self.pages = {c["number"]: [] for c in chapters}
        self.ids = list(blocks)
        self.index = {}
        total = 0
        for i, (bid, b) in enumerate(blocks.items()):
            n = int(bid[2:].split("-")[0])
            self.pages[n].append(b)
            text = b["text"]
            total += len(text)
            for gram in grams(text):
                if gram not in self.index:
                    self.index[gram] = array("I")
                self.index[gram].append(i)
        self.average = total/max(1,len(blocks))

    def lookup(self, query, chapter=None, mode="exact", order="rank"):
        if mode == "hybrid":
            return self.hybrid(query, chapter)
        terms = list(dict.fromkeys(query.split()))
        if not terms or len(terms)>8 or (chapter is not None and chapter not in self.pages):
            raise ValueError("Invalid query")
        tokens = set().union(*(grams(t) or {t} for t in terms))
        postings = {}
        for t in tokens:
            postings[t] = self.index.get(t, ()) if len(t)>1 else [
                i for i,k in enumerate(self.ids) if t in self.blocks[k]["text"]]
        if mode == "exact":
            candidates = min(postings.values(), key=len)
        else:
            candidates = {i for items in postings.values() for i in items}
        weights = {t: math.log(1+(len(self.ids)-len(p)+.5)/(len(p)+.5)) for t,p in postings.items()}
        ranked = []
        for i in candidates:
            bid = self.ids[i]
            if chapter is not None and not bid.startswith(f"ch{chapter}-"):
                continue
            text = self.blocks[bid]["text"]
            exact = all(t in text for t in terms)
            if not exact and mode=="exact":
                continue
            length = 1.2*(.25+.75*len(text)/self.average)
            score = sum(w*tf*2.2/(tf+length) for t,w in weights.items() if (tf:=text.count(t)))
            ranked.append((0 if order=="book" else -int(exact),0 if order=="book" else -score,i))
        return [self.ids[i] for _,_,i in sorted(ranked)]

    def hybrid(self, query, chapter=None):
        """Fuse literal, character BM25 and expanded lexical ranks, then rerank."""
        terms = list(dict.fromkeys(query.split()))
        exact = self.lookup(query, chapter)
        sparse = self.lookup(query, chapter, "related")
        # Small local synonym sets, never learned from one author's notes.
        synonyms = (("父亲", "爸爸", "老爸"), ("母亲", "妈妈", "老妈"),
                    ("太阳", "日头"), ("死亡", "死去", "丧生"),
                    ("学校", "高中", "中学"), ("住宅", "住处", "家里"),
                    ("级别", "等级"), ("手机", "电话"), ("寒冷", "严寒", "冰冷"))
        more = [word for group in synonyms if any(t in group for t in terms)
                for word in group if word not in terms][:8]
        expanded = self.lookup(" ".join(more), chapter, "related") if more else []
        fusion = {}
        for weight, ids in ((1.4, exact), (1, sparse), (.6, expanded)):
            for rank, bid in enumerate(ids[:100]):
                fusion[bid] = fusion.get(bid, 0) + weight / (60 + rank)
        tokens = set().union(*(grams(t) or {t} for t in terms))

        def score(bid):
            text = self.blocks[bid]["text"]
            positions = [text.find(t) for t in terms if t in text]
            coverage = len(positions) / len(terms)
            proximity = 1 / (1 + (max(positions)-min(positions))/24) if positions else 0
            overlap = sum(g in text for g in tokens) / len(tokens)
            return (60 * fusion[bid] + 2 * coverage + overlap + .6 * proximity
                    + .5 * any(t in text for t in more))
        return sorted(fusion, key=score, reverse=True)

    def follow(self, origin, section, bridge, hint, question="",limit=None):
        """Keep the bridge literal. Recover rare partial characters in scoped hints."""
        terms = [w for w in hint.split() if w not in {"工作台","章节","目标章","目录"}]
        query = " ".join([bridge, *terms])
        ranked = self.hybrid(query,section)
        candidates = [k for k in ranked if not k.startswith(f"ch{origin}-")
                      and bridge in self.blocks[k]["text"]]
        if limit is not None:
            candidates=[k for k in candidates if 1<=int(k[2:].split("-")[0])<=limit]
        if section is None:
            # Re-rank literal bridge hits outside the source chapter, even when
            # very frequent names crowd the global top 100.
            if not terms:
                return candidates[:5]
            pool=[k for k in self.lookup(bridge) if not k.startswith(f"ch{origin}-")]
            if limit is not None:
                pool=[k for k in pool if 1<=int(k[2:].split("-")[0])<=limit]
            grams_hint=set().union(*(grams(t) or {t} for t in terms))
            ranks={k:i for i,k in enumerate(candidates)}
            def relevance(k):
                text=self.blocks[k]["text"]
                return (sum(t in text for t in terms),sum(g in text for g in grams_hint),
                        -ranks.get(k,301))
            return sorted(pool,key=relevance,reverse=True)[:5]
        pool = self.lookup(bridge,section)
        if not terms and question:
            # Fall back to terms from the question that actually occur in this chapter.
            cues = grams(question) - grams(bridge)
            counts = {g:sum(g in self.blocks[k]["text"] for k in pool) for g in sorted(cues)
                      if re.fullmatch("[一-龥]{2}",g) and g not in {"工作","作台","原文","引用","人物"}}
            terms = sorted((g for g in counts if counts[g]),key=counts.get)[:6]
        if not terms:
            return candidates[:5]
        chars = set("".join(terms)) - set(bridge)
        weights = {c:math.log((len(pool)+1)/(1+sum(c in self.blocks[k]["text"] for k in pool)))
                   for c in chars}
        ranks = {k:i for i,k in enumerate(candidates)}

        def score(k):
            text = self.blocks[k]["text"]
            partial = sum(w for c,w in weights.items() if c in text)
            exact = sum(t in text for t in terms)
            return 4*exact + partial + 1/(1+ranks.get(k,300))
        return sorted(pool,key=score,reverse=True)[:5]

    def search(self, q, chapter=None, order="rank"):
        hits = self.hybrid(q, chapter)
        return hits[:5]


def load_edition(path, key, title):
    meta = metadata(path/"book.json")
    if (meta["sha256"]!=key or meta["original"]!=path.name+".txt"
            or meta["title"]!=title or meta["index"]!="sections.json"):
        raise ValueError("Edition changed")
    raw = safe(path/meta["original"]).read_bytes()
    if sha256(raw).hexdigest()!=key:
        raise ValueError("Source changed, reindex required")
    text = raw.decode("utf-8-sig")
    sections = metadata(path/"sections.json")
    chapters, blocks = [], {}
    cursor = ordinal = 0
    extra = meta["chapters"]
    for section in sections:
        start, end, kind = section["start"], section["end"], section["kind"]
        if not (start==cursor and start<end<=len(text)):
            raise ValueError("Index gap")
        lines = text[start:end].splitlines(keepends=True)
        cursor = end
        label = section["title"]
        if kind=="chapter":
            ordinal += 1
            number = ordinal
            if section["ordinal"]!=number or lines[0].strip()!=label:
                raise ValueError("Stale heading")
            label = re.sub(r"^第?[零〇一二三四五六七八九十百千万两0-9０-９]+章\s*", "", label)
            if section.get("irregular"):
                label = section["title"].split(maxsplit=1)[-1]
        elif kind=="front":
            number = 0
        else:
            extra += 1
            number = extra
            label = {"extra":"番外","end_notes":"文末附注","unsegmented":"全文"}.get(kind,label)
        chapters.append(dict(number=number,title=label,kind=kind))
        pos = start
        count = 0
        for idx,line in enumerate(lines):
            body = line.strip()
            at = pos+len(line)-len(line.lstrip())
            pos += len(line)
            if not body or (idx==0 and kind=="chapter"):
                continue
            count += 1
            bid = f"ch{number}-{count}"
            blocks[bid] = dict(id=bid,version=key,text=body,offset=at)
    if cursor!=len(text) or ordinal!=meta["chapters"] or not blocks:
        raise ValueError("Incomplete edition")
    return Book(key,title,chapters,blocks)


class Library:
    def __init__(self, titles, blocks):
        self.default = "wudu"
        self.sample = Book("wudu","雾渡",[dict(number=i,title=t,kind="chapter")
                            for i,t in enumerate(titles,1)],blocks)
        self.paths = {}
        self.catalog = [dict(id="wudu",title="雾渡",count=len(titles))]
        self.lock = Lock()
        if safe(ROOT).is_dir():
            for folder in sorted(ROOT.iterdir()):
                if not safe(folder).is_dir() or not safe(folder/"book.json").is_file():
                    continue
                data = metadata(folder/"book.json")
                key = data["sha256"]
                if not re.fullmatch("[a-f0-9]{64}",key) or key in self.paths:
                    continue
                self.paths[key] = folder
                self.catalog.append(dict(id=key,title=folder.name,count=data["chapters"]))
            if safe(ROOT/"default.json").is_file():
                key = metadata(ROOT/"default.json")["sha256"]
                if key in self.paths:
                    self.default = key

    @lru_cache(maxsize=2)
    def _get(self, key):
        return load_edition(self.paths[key],key,self.paths[key].name)

    def get(self,key):
        if key=="wudu":
            return self.sample
        if key not in self.paths:
            raise HTTPException(404,"找不到此版本")
        with self.lock:
            return self._get(key)

    def attach(self,app):
        @app.get("/api/library")
        def catalog():
            return dict(default=self.default,books=self.catalog)

        @app.get("/api/library/{key}")
        def contents(key:str):
            b=self.get(key)
            return dict(id=key,title=b.title,chapters=b.chapters,paragraphs=len(b.blocks))

        @app.get("/api/library/{key}/chapter/{number}")
        def page(key:str,number:int):
            b=self.get(key)
            if number not in b.pages:
                raise HTTPException(404,"章节不存在")
            return dict(book=key,number=number,blocks=b.pages[number])

        @app.get("/api/library/{key}/search")
        def search(key:str,q:str=Query(min_length=1,max_length=64),chapter:int|None=None,
                   mode:str=Query("exact",pattern="^(exact|related|hybrid)$"),offset:int=Query(0,ge=0)):
            b=self.get(key)
            start=perf_counter()
            try:
                hits=b.lookup(q,chapter,mode,order="book" if mode=="exact" else "rank")
            except ValueError:
                raise HTTPException(422,"请输入 1 至 8 个检索词，空格分隔")
            items=[]
            for bid in hits[offset:offset+20]:
                block=b.blocks[bid]
                text=block["text"]
                at=next((text.index(t) for t in q.split() if t in text),0)
                lo=max(0,at-30)
                hi=min(len(text),at+88)
                items.append(dict(book=key,block=bid,version=block["version"],
                                  start=lo,end=hi,quote=text[lo:hi]))
            return dict(total=len(hits),items=items,ms=round((perf_counter()-start)*1000,1))
