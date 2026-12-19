import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
"""Offline public package acceptance, independent of credentials and private data."""
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4
from fastapi import FastAPI
from fastapi.testclient import TestClient
from tools.runtime_paths import TEMP,require_runtime_path
from sample_story import BLOCKS
import live_api as live


class Release(TestCase):
    def setUp(self):
        root=require_runtime_path(TEMP/uuid4().hex)
        for guard in (patch.object(live,"ROOT",root),patch.object(live,"credential",return_value=""),
                      patch("httpx.AsyncHTTPTransport.handle_async_request",side_effect=AssertionError("network"))):
            guard.start()
            self.addCleanup(guard.stop)
        app=FastAPI()
        live.attach(app,BLOCKS)
        self.client=TestClient(app,headers={"origin":"http://127.0.0.1:18765"})

    def post(self,book,path,**kwargs):
        return self.client.post("/api/room/"+path+"?book="+book,headers={"X-P3":book},json=kwargs)

    def test_no_key(self):
        self.assertFalse(self.client.get("/api/p3").json()["ready"])
        self.assertEqual(self.post("wudu","run",revision=0,confirm=True).status_code,409)
        self.assertFalse((live.ROOT/"usage.json").exists())

    def test_walkthrough(self):
        row=self.post("demo","progress").json()
        self.assertTrue(row["example"])
        self.assertEqual(len(row["review"]["alerts"]),2)
        self.assertNotIn("trace",row["draft"])

    def test_demo_deck(self):
        first=self.post("wudu","ballot").json()
        self.assertEqual(len(first["drafts"]),3)
        self.assertNotIn("orders",first)
        self.assertEqual(first,self.post("wudu","ballot").json())

    def test_guard(self):
        with self.assertRaises(ValueError):
            require_runtime_path(TEMP/".."/"x")
        self.assertEqual(self.client.post("/api/room/load?book=wudu",headers={"X-P3":"other"}).status_code,403)

    def test_book(self):
        chapters=self.client.get("/api/library/wudu").json()["chapters"]
        self.assertEqual(len(chapters),3)
        response=self.client.get("/api/library/wudu/search",params={"q":"墨羽"})
        self.assertEqual(response.json()["total"],2)
