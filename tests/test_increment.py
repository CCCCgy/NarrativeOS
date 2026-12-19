import sys
from pathlib import Path
from unittest import TestCase,main
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
import web
from app import story_increment as inc
from app.novel_library import Library
from app.story_live import Reader
from fastapi import HTTPException


def record(i,subject,value,kind="关系",predicate="好友"):
    return dict(id=str(i),subject=subject,predicate=predicate,value=value,kind=kind,
                scope="当章",block=f"ch{i}-1",book="wudu")


class Increment(TestCase):
    def setUp(self):
        self.b=Library([t for t,_ in web.CHAPTERS],web.BLOCKS).sample

    def test_chunks(self):
        b=SimpleNamespace(pages={1:[dict(id="ch1-1",text="字"*4001)]})
        chunks=list(inc.units(b,1))
        self.assertEqual([len(x["ch1-1"]) for x in chunks],[1800,1800,401])
        self.assertEqual(len(inc.plan(b,{},1,1)["steps"]),3)

    def test_resume_and_review(self):
        s={}
        steps=inc.plan(self.b,s,1,2)["steps"]
        for item in steps:
            self.assertTrue(inc.source_for(self.b,s,**dict(chapter=item["chapter"],key=item["unit"])))
        item=steps[0]
        f=dict(subject="沈砚",predicate="动作",value="系船",kind="事件",scope="当章",block="ch1-1")
        inc.checkpoint(s,self.b,item["unit"],1,dict(reply='{"facts":[{}]}',drafts=[f,f],usage={}))
        self.assertEqual(len(s["review"]),1)
        self.assertEqual(inc.plan(self.b,s,1,2)["steps"],steps[1:])
        self.assertRaises(HTTPException,inc.source_for,self.b,s,1,item["unit"])
        inc.review(s,self.b,s["review"][0]["id"],True,None)
        self.assertEqual(len(s["facts"]),1)
        self.assertEqual(s["review"],[])

    def test_graph(self):
        rows=[record(1,"沈砚","陆清"),record(2,"陆清","林风"),record(3,"林风","离开","事件","去向")]
        self.assertIn("林风",[x["value"] for x in inc.context(rows,"沈砚的朋友",1,2)])
        self.assertNotIn("离开",[x["value"] for x in inc.context(rows,"沈砚的朋友",1,2)])
        self.assertEqual(len(inc.overview(dict(facts=rows),1)["rows"]),1)

    def test_review_revision(self):
        from app.story_memory import Fact
        row=record(1,"沈砚","陆清")
        s=dict(review=[row])
        inc.review(s,self.b,row["id"],True,Fact(kind="关系",subject="沈砚",
            predicate="认识",value="陆清",block="ch1-1"))
        self.assertEqual(s["facts"][0]["predicate"],"认识")
        self.assertFalse(s["review"])

    def test_invalid_batch(self):
        from app.story_live import Halt
        s={}
        with self.assertRaises(Halt):
            inc.checkpoint(s,self.b,"abc",1,dict(reply="{}",drafts=[]))
        self.assertNotIn("progress",s)

    def test_bound(self):
        reader=Reader(self.b.blocks,"",self.b,limit=1)
        self.assertEqual(reader.read("read_passage",dict(block="ch2-3")),{})
        self.assertEqual(reader.read("search_prose",dict(keyword="2|茶盏")),{})
        reader.read("read_passage",dict(block="ch1-1"))
        self.assertFalse(reader.read("follow_evidence",dict(path="ch1-1|*|沈砚|茶盏")))
        self.assertTrue(all(k.startswith("ch1-") for k in reader.refs))


if __name__=="__main__":
    main(verbosity=2)
