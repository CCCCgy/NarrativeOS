"""Pure local regression checks. Ballot uses a memory-only ledger."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
import web
from unittest import TestCase,main
from copy import deepcopy
from fastapi import HTTPException
from app.scene_checks import audit,extract
from preferences import ballot,BOOK,DATA,VOTES,Vote


class Review(TestCase):
    def test_exact_source(self):
        text="阿宁将信封还给了老秦。"
        b=dict(id="ch2-1",text="当夜。"+text,offset=100,version="x")
        state=extract(text,2,[b])[0]
        self.assertEqual(state["holder"],"老秦")
        self.assertEqual(state["evidence"]["offset"],103)
        self.assertEqual(extract(text,2,[b,b])[0]["evidence"]["kind"],"material")
        self.assertEqual(extract(text,2,[])[0]["evidence"]["kind"],"material")
        for s,expected in [("她把信封递回去。",1),("她想起刚才把信封还给他。",0),
                           ("他把信封拿回。她把信封递回去。",0)]:
            self.assertEqual(len(audit(text,s,2,[state])["alerts"]),expected)

    def test_hypothetical(self):
        self.assertFalse(extract("他没有将信封还给老秦。",1))
        self.assertFalse(extract("她打算捡起钥匙。",1))

    def test_demo(self):
        t="她将钥匙还给了林叔。林叔转身离开了广播室。"
        for draft,expected in [("她把钥匙递回去。林叔还站在窗边。",2),
                               ("林叔回到了广播室。林叔还站在窗边。",0)]:
            result=audit(t,draft,1,extract(t,1))
            self.assertEqual(len(result["alerts"]),expected)

    def test_ballot(self):
        class Memory:
            def __init__(self):
                self.rows={DATA:dict(book=BOOK,dataset="test",cases=[
                    dict(chapter=i,text="前文",samples=["甲","乙"],drafts=dict(A="一",B="二",C="三"))
                    for i in range(12)])}
            def load(self,k,default):
                return deepcopy(self.rows.get(k,default))
            def save(self,k,v):
                self.rows[k]=deepcopy(v)
        store=Memory()
        state=ballot(store)
        self.assertEqual(state,ballot(store))
        for i in range(12):
            self.assertEqual(set(state),{"token","count","chapter","text","samples","drafts"})
            self.assertEqual(state["count"],i)
            command=Vote(choice=i%4,token=state["token"])
            state=ballot(store,command)
            with self.assertRaises(HTTPException):
                ballot(store,command)
        self.assertEqual(state["tally"]["none"],3)
        self.assertEqual(sum(state["tally"].values()),12)
        self.assertEqual(len(store.rows[VOTES]["votes"]),12)
        self.assertEqual(state,ballot(store))
        for pos in range(3):
            self.assertEqual(sum(o[pos]=="B" for o in state["orders"]),4)
        store.rows[DATA]["dataset"]="changed"
        with self.assertRaises(HTTPException):
            ballot(store)


if __name__=="__main__":
    main()
