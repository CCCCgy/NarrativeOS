"""Offline protocol checks. No real credentials, transport or persistent state."""
import asyncio
import json
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
import web
from app.story_live import agent, Halt, Reader, measure

USAGE = dict(prompt_tokens=100,completion_tokens=12,prompt_cache_hit_tokens=20,prompt_cache_miss_tokens=80)
BLOCKS = web.BLOCKS


def packet(delta, finish=None):
    return {"choices":[{"delta":delta,"finish_reason":finish}]}


def call(arg, finish=None):
    fn=dict(arguments=arg)
    part=dict(index=0,function=fn)
    if not finish:
        part["id"]="test"
        fn["name"]="search_prose"
    return packet(dict(tool_calls=[part]),finish)


class Tests(unittest.TestCase):
    def execute(self, batches):
        self.sent,self.events,self.billing=[],[],[]

        async def send(data):
            self.sent.append(json.loads(data))
            for frame in batches.pop(0):
                yield frame

        async def emit(kind,**data):
            self.events.append((kind,data))

        return asyncio.run(agent("墨羽", [{"text":"之前","reply":"上轮"}], ["留白"],
                                 BLOCKS,self,send,emit))

    def reserve(self,n):
        self.billing.append(("reserve",n))

    def settle(self,n,usage):
        self.billing.append(("settle",n))

    def test_stream(self):
        result=self.execute([[call('{"keyword":"墨'),call('羽"}',"tool_calls"),dict(usage=USAGE)],
                             [packet(dict(content="证据")),packet(dict(content="[ch1-2]"),"stop"),dict(usage=USAGE)]])
        self.assertEqual(self.billing,[("reserve",1),("settle",1),("reserve",2),("settle",2)])
        self.assertEqual(self.sent[1]["messages"][-1]["role"],"tool")
        self.assertIn("留白",self.sent[0]["messages"][0]["content"])
        self.assertEqual(self.sent[0]["messages"][-2]["content"],"上轮")
        self.assertEqual(len([e for e in self.events if e[0]=="delta"]),2)
        self.assertEqual(result["usage"]["total"],224)
        self.assertEqual(result["refs"]["ch1-2"]["quote"],BLOCKS["ch1-2"]["text"])

    def test_tool_markup_is_not_an_answer(self):
        with self.assertRaisesRegex(Halt,"INVALID_TOOL_OUTPUT"):
            self.execute([[packet(dict(content="<｜｜DSML｜｜ calls>"),"stop"),dict(usage=USAGE)]])

    def test_flash_only(self):
        with self.assertRaisesRegex(Halt,"MODEL_MISMATCH"):
            self.execute([[packet(dict(content="test"),"stop"),dict(usage=USAGE,model="other")]])
        self.assertEqual(len(self.sent),1)
        self.assertEqual(self.sent[0]["model"],"deepseek-flash")
        self.assertEqual(self.billing[-1][0],"settle")

    def test_final_round(self):
        batches = [[call('{"keyword":"'),call(term+'"}',"tool_calls"),dict(usage=USAGE)]
                   for term in ("沈砚","墨羽","风灯")]
        batches.append([packet(dict(content="已核查"),"stop"),dict(usage=USAGE)])
        self.execute(batches)
        self.assertNotIn("tools",self.sent[-1])
        self.assertIn("工具阶段结束",self.sent[-1]["messages"][-1]["content"])

    def test_no_usage(self):
        with self.assertRaisesRegex(Halt,"UNKNOWN"):
            self.execute([[packet(dict(content="test"),"stop")]])
        self.assertEqual(self.billing,[("reserve",1)])

    def test_fake_citation(self):
        with self.assertRaisesRegex(Halt,"CITATION"):
            self.execute([[packet(dict(content="[ch9-1]"),"stop"),dict(usage=USAGE)]])

    def test_memory_and_scope(self):
        r=Reader(BLOCKS,"请记住：不要剧透")
        for tool,args in (("read_window",{"block":"ch2-2"}),("propose_memory",{"quote":"让人失踪"})):
            with self.assertRaisesRegex(Halt,"SCOPE"):
                r.read(tool,args)
        self.assertEqual(r.read("propose_memory",{"quote":"不要剧透"})["state"],"PENDING_AUTHOR")

    def test_loop(self):
        r=Reader(BLOCKS,"墨羽")
        r.read("search_prose",{"keyword":"墨羽"})
        with self.assertRaisesRegex(Halt,"LOOP"):
            r.read("search_prose",{"keyword":"墨羽"})

    def test_tariff(self):
        self.assertEqual(measure(USAGE)["high"],.0002568)
        with self.assertRaisesRegex(Halt,"UNKNOWN"):
            measure(dict(USAGE,prompt_tokens=109))


if __name__=="__main__":
    unittest.main(verbosity=2)
