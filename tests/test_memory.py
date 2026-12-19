"""P4 isolated regression tests, no external requests or production writes."""
import sys
import json
import asyncio
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
import web
import live_api as live
from app.story_memory import Fact, analyze, update, recall, excerpt, candidates
from app.novel_library import Library, safe
from app.story_live import agent
from tools.runtime_paths import TEMP


class Knowledge(unittest.TestCase):
    def setUp(self):
        self.book=Library([t for t,_ in web.CHAPTERS],web.BLOCKS).sample
        self.s={"revision":0,"turns":[],"notes":[]}

    def add(self,kind,a,p,v,b="ch1-1",scope="当章"):
        f=Fact(kind=kind,subject=a,predicate=p,value=v,block=b,scope=scope)
        update(self.s,self.book,"fact",f,None)
        return self.s["facts"][-1]["id"]

    def test_alias_relation_change(self):
        self.add("人物","沈砚","别名","阿砚")
        x=self.add("关系","阿砚","好友","陆清")
        y=self.add("关系","沈砚","对手","陆清","ch2-3","变化")
        graph=analyze(self.s["facts"])
        self.assertEqual(graph["changes"],[[x,y]])
        self.assertFalse(graph["alerts"])
        self.assertIn(x,graph["entities"]["沈砚"])
        self.assertTrue(any(f["predicate"]=="对手" for f in recall(self.s["facts"],"阿砚是谁",5)))
        self.add("人物","陆清","别名","阿砚")
        self.assertTrue(analyze(self.s["facts"])["alerts"])

    def test_constraints(self):
        a=self.add("设定","风灯","颜色","红","ch1-4","全书")
        b=self.add("设定","风灯","颜色","青","ch2-2")
        self.add("事件","沈砚","过桥","未遂","ch2-2")
        self.assertEqual(analyze(self.s["facts"])["alerts"],[[a,b]])
        update(self.s,self.book,"retire",None,b)
        self.assertFalse(analyze(self.s["facts"])["alerts"])
        self.assertEqual(self.s["retired"][0]["id"],b)

    def test_storage(self):
        directory=safe(TEMP/("p4-"+uuid4().hex))
        directory.mkdir()
        with patch.object(live,"ROOT",directory):
            self.add("人物","沈砚","身份","旅人")
            live.commit(self.s,"wudu")
            stored=live.state("wudu")
            self.assertEqual(recall(stored["facts"],"沈砚是谁",3)[0]["value"],"旅人")
            self.assertFalse(recall(stored["facts"],"行程",3))
            self.assertNotIn("facts",live.state("a"*64))
            self.assertRaises(live.HTTPException,self.add,"人物","沈砚","身份","旅人")
            self.assertRaises(live.HTTPException,self.add,"人物","沈砚","身份","旅人","ch999-1")

    def test_routes(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        directory=safe(TEMP/("p4-api-"+uuid4().hex))
        directory.mkdir()
        with patch.object(live,"ROOT",directory), patch.object(live,"credential",return_value=""):
            app=FastAPI()
            live.attach(app,web.BLOCKS)
            client=TestClient(app,headers={"Origin":"http://127.0.0.1:18765","X-P3":"wudu"})
            fact=dict(kind="事件",subject="沈砚",predicate="系船",value="渡口",block="ch1-1")
            payload=dict(op="fact",revision=0,fact=fact)
            result=client.post("/api/p3/edit",json=payload)
            self.assertEqual(result.status_code,200)
            self.assertEqual(client.post("/api/p3/edit",json=payload).status_code,409)
            client.post("/api/p3/edit",json=dict(op="new",revision=1)).raise_for_status()
            row=client.get("/api/p3").json()["facts"][0]
            self.assertEqual(row["book"],"wudu")
            res=client.post("/api/p3/edit",json=dict(op="retire",value=row["id"],revision=2))
            self.assertFalse(res.json()["facts"])
            self.assertNotIn("retired",res.json())

    def test_candidate_scope(self):
        src=excerpt(self.book,"ch1-1")
        self.assertLessEqual(sum(map(len,src.values())),1800)
        f=dict(kind="人物",subject="沈砚",predicate="身份",value="旅人",block="ch1-1")
        drafts=candidates(json.dumps(dict(facts=[f,dict(f,block="ch2-1"),dict(f,subject="别书人物")])),src)
        self.assertEqual(len(drafts),1)

    def test_blind_payload(self):
        async def send(data):
            text=json.loads(data)["messages"]
            self.assertNotIn("当前阅读区段",text[0]["content"])
            self.assertEqual(len(text),2)
            yield dict(choices=[dict(delta=dict(content="证据不足"),finish_reason="stop")],
                       usage=dict(prompt_tokens=12,completion_tokens=2,prompt_cache_hit_tokens=0,prompt_cache_miss_tokens=12))
        async def emit(*a,**kw):
            pass
        asyncio.run(agent("查证",[],[],self.book.blocks,self,send,emit,volume=self.book,chapter=None))

    def reserve(self,*a):
        pass

    settle=reserve


if __name__=="__main__":
    unittest.main(verbosity=2)
