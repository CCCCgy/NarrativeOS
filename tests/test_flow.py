"""Offline route checks using isolated state and a captured provider request."""
from pathlib import Path
import sys
import json
import unittest
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
import web
import live_api as live
from app.story_flow import Beat
from fastapi import FastAPI
from fastapi.testclient import TestClient
from tools.runtime_paths import TEMP


class Flow(unittest.TestCase):
    def setUp(self):
        root=live.safe(TEMP/("flow-"+uuid4().hex))
        root.mkdir()
        guard=patch("httpx.AsyncHTTPTransport.handle_async_request",side_effect=AssertionError("network disabled in tests"))
        guard.start()
        self.addCleanup(guard.stop)
        self.requests=[]
        self.beat={k:"节拍"+k for k in Beat.model_fields}
        branches=[dict(direction=d,cost="失去信任",setup="旧事") for d in ("一","二")]
        self.outputs=[dict(risks=["风险"],questions=["甲","乙"],branches=branches),self.beat,"最终片段"]

        async def fake(client,data,secret):
            self.requests.append(json.loads(data))
            output=self.outputs.pop(0)
            yield dict(model="deepseek-flash",usage=dict(prompt_tokens=100,completion_tokens=8,
                prompt_cache_hit_tokens=0,prompt_cache_miss_tokens=100),
                choices=[dict(delta=dict(content=output if isinstance(output,str) else json.dumps(output)),
                              finish_reason="stop")])
        for attr,value in (("ROOT",root),("credential",lambda:"fake"),("chunks",fake)):
            p=patch.object(live,attr,value)
            p.start()
            self.addCleanup(p.stop)
        app=FastAPI()
        live.attach(app,web.BLOCKS)
        self.client=TestClient(app,headers={"origin":"http://127.0.0.1:18765","x-p3":"blank"})
        self.post("save",dict(outline="大纲绝密"))
        self.row=self.post("run",dict(revision=1,confirm=True))["workflow"]
        self.cmd=dict(action="beat",revision=1,chapter=1,token=self.row["token"],branch=1,opinion="保留悬念",confirm=True)

    def post(self,path,body,expected=200):
        r=self.client.post("/api/room/"+path+"?book=blank",json=body)
        self.assertEqual(r.status_code,expected,r.text[:100])
        return r.json()

    def next(self,action):
        self.cmd["action"]=action
        self.row=self.post("advance",self.cmd)
        self.cmd["token"]=self.row["token"]

    def test_booking(self):
        self.next("beat")
        self.assertIn("保留悬念",str(self.requests[-1]))
        self.cmd.update(beat=self.beat,samples=["甲"*22,"乙"*22],scope="只写对话")
        self.post("advance",dict(self.cmd,action="draft"),409)
        self.beat["goal"]="修改后的目标"
        self.next("approve")
        self.assertEqual(len(self.requests),2)
        draft=dict(self.cmd,action="draft")
        self.post("advance",dict(draft,branch=0),409)
        self.post("advance",dict(draft,opinion="新意见"),409)
        self.post("advance",dict(draft,beat=dict(self.beat,goal="偷换")),409)
        self.post("advance",dict(draft,samples=["乙"*22]*2),422)
        self.post("advance",dict(draft,samples=[]),422)
        self.next("draft")
        self.post("advance",draft,409)
        self.assertEqual(self.post("progress",{}),self.row)
        self.assertEqual(self.row["draft"]["output"],"最终片段")
        self.assertEqual(len(self.requests),3)
        packet=self.requests[-1]
        self.assertNotIn("tools",packet)
        self.assertEqual(packet["model"],"deepseek-flash")
        self.assertNotIn("大纲绝密",str(packet))
        for text in ["甲"*22,"乙"*22,"修改后的目标","只写对话"]:
            self.assertIn(text,str(packet))

    def test_enhanced(self):
        from app.story_flow import Situation
        snapshot={k:"不明" for k in Situation.model_fields}
        self.outputs[0]=dict(self.beat,situation=snapshot,type="json_object")
        self.cmd.update(enhanced=True)
        self.next("beat")
        self.assertIn("perceptions",str(self.requests[-1]))
        self.cmd.update(beat=self.beat)
        self.post("advance",dict(self.cmd,action="approve"),409)
        self.cmd.update(situation=dict(snapshot,departed="司机已离开"))
        self.next("approve")
        self.cmd.update(samples=["“开门！”"*8,"不……"*10],scope="继续")
        self.post("advance",dict(self.cmd,action="draft",situation=snapshot),409)
        self.next("draft")
        data=str(self.requests[-1])
        self.assertIn("司机已离开",data)
        self.assertIn("声线指纹",data)
        self.assertNotIn("大纲绝密",data)
        self.assertGreater(self.row["voice"]["对话占比"],0)
        self.assertEqual(len(self.requests),3)

    def test_evidence_chain(self):
        self.post("save",dict(revision=1,outline="她将钥匙还给了林叔。"))
        self.outputs.insert(0,dict(risks=["风险"],questions=["甲","乙"],
            branches=[dict(direction=k,cost="代价",setup="铺垫") for k in ["甲","乙"]]))
        self.outputs[-1]="她把钥匙递回去。"
        self.row=self.post("run",dict(revision=2,confirm=True))["workflow"]
        self.cmd.update(token=self.row["token"],revision=2)
        self.next("beat")
        self.assertEqual(self.row["events"][0]["holder"],"林叔")
        self.cmd.update(beat=self.beat)
        self.post("advance",dict(self.cmd,action="approve",event_ids=["bogus"]),409)
        self.cmd.update(event_ids=[self.row["events"][0]["id"]])
        self.next("approve")
        self.cmd.update(samples=["甲"*22,"乙"*22],scope="只写动作")
        self.post("advance",dict(self.cmd,action="draft",event_ids=[]),409)
        self.next("draft")
        self.assertEqual(len(self.row["review"]["alerts"]),1)
        self.assertIn("已核对状态",str(self.requests[-1]))
        self.assertNotIn("她将钥匙还给了林叔",str(self.requests[-1]))
        self.assertEqual(self.post("progress",{}),self.row)

    def test_stale(self):
        self.post("advance",dict(self.cmd,chapter=2),409)
        self.post("advance",dict(self.cmd,confirm=False),403)
        self.post("advance",dict(self.cmd,branch=2),422)
        self.post("save",dict(revision=1,outline="已更改"))
        self.assertFalse(self.post("progress",{}))
        self.post("advance",self.cmd,409)
        self.assertEqual(len(self.requests),1)

    def test_failed_generation(self):
        self.outputs[0]={"goal":"不完整"}
        self.post("advance",self.cmd,409)
        self.assertEqual(self.post("progress",{}),self.row)


if __name__=="__main__":
    unittest.main(verbosity=2)
