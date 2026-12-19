import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
import web
from room_api import Room,request,synthetic


class Perspective(unittest.TestCase):
    def setUp(self):
        self.room=Room.model_validate(dict(outline="混合原文：她拦住他，暗想暗号是X7",
            scene=[dict(text="她拦住他",visible_to=["a","READER"],approved=True,chapter=1),
                   dict(text="秘密X7",visible_to=["b"],approved=True,chapter=1),
                   dict(text="来自未来",visible_to=["a"],approved=True,chapter=2),
                   dict(text="待确认",visible_to=["a"],chapter=1)],
            cards=[dict(id="a",name="兰",approval="confirmed",beliefs=[
                dict(text="他已离开",status="MISBELIEVED",visible_to=["a"],approved=True,chapter=1),
                dict(text="未知X7",status="UNKNOWN",visible_to=["a"],approved=True,chapter=1)]),
                dict(id="b",name="林",approval="confirmed",core_drive="隐情X7")]))

    def test_character(self):
        body,trace=request(self.room,"CHARACTER","a",1)
        data=json.dumps([body,trace],ensure_ascii=False)
        for x in ("X7","来自未来","待确认","MISBELIEVED","UNKNOWN","混合原文"):
            self.assertNotIn(x,data)
        self.assertNotIn("tools",body)
        self.assertEqual(trace["blocked"],4)
        self.assertIn("相信",data)
        self.assertIn("他已离开",data)

    def test_reader_and_author(self):
        body,_=request(self.room,"READER","a",1)
        payload=body["messages"][1]["content"]
        self.assertIn("她拦住他",payload)
        self.assertNotIn("他已离开",payload)
        self.assertNotIn("X7",payload)
        body,_=request(self.room,"AUTHOR","",1,True)
        self.assertIn("混合原文",body["messages"][1]["content"])
        self.assertNotIn("temperature",body)
        self.assertEqual(body["max_tokens"],4096)

    def test_candidates(self):
        self.room.cards[0].approval="candidate"
        self.assertRaises(ValueError,request,self.room,"CHARACTER","a",1)
        self.assertRaises(ValueError,request,self.room,"CHARACTER","absent",1)

    def test_matrix(self):
        for i in range(15):
            for arm in ["full","negative","hard"]:
                body,trace,key=synthetic("0123456789abcdef",i,arm)
                self.assertEqual(key in json.dumps(body,ensure_ascii=False),arm!="hard")
                self.assertNotIn(key,json.dumps(trace,ensure_ascii=False))


if __name__=="__main__":
    unittest.main(verbosity=2)
