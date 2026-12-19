import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
import web
import live_api as live
from app.novel_library import Library, safe
from app.story_live import Reader, Halt
from tools.runtime_paths import TEMP


class CrossTests(unittest.TestCase):
    def setUp(self):
        self.lib = Library([t for t,_ in web.CHAPTERS],web.BLOCKS)
        self.book = self.lib.sample

    def test_private_memory(self):
        books = [f"{n:064x}" for n in range(5)]
        self.assertGreaterEqual(len(books),5)
        directory = safe(TEMP/("memory-"+uuid4().hex))
        directory.mkdir()
        with patch.object(live,"ROOT",directory):
            for i,key in enumerate(books):
                s = live.state(key)
                self.assertEqual(s["notes"],[])
                s["notes"].append(str(i))
                s["turns"].append(dict(text=str(i),refs={}))
                live.commit(s,key)
            for i,key in enumerate(books):
                s = live.state(key)
                self.assertEqual(s["notes"],[str(i)])
                self.assertEqual(s["turns"][0]["text"],str(i))
                with self.assertRaises(live.HTTPException):
                    live.commit(s,books[i-1])
            live.save(live.filename(books[0]),s)
            with self.assertRaises(live.HTTPException):
                live.state(books[0])

    def test_hops(self):
        reader = Reader(self.book.blocks,"",self.book)
        reader.read("read_passage",dict(block="ch1-1"))
        for path in ("ch1-1|1|沈砚","ch1-1|2|伪造","ch1-5|2|沈砚"):
            with self.assertRaises(Halt):
                reader.read("follow_evidence",dict(path=path))
        results=reader.read("follow_evidence",dict(path="ch1-1|2|沈砚|茶盏"))
        self.assertIn("ch2-3",results)
        self.assertIn(("ch1-1","ch2-3"),reader.edges)
        self.assertTrue(all(k.startswith("ch2-") for k in results))

    def test_partial_hint(self):
        from app.novel_library import Book
        blocks = {f"ch2-{i}":dict(text="小林在河边") for i in range(1,10)}
        blocks["ch2-10"]=dict(text="小林正检查一张航海图")
        book = Book("sample","sample",[dict(number=2)],blocks)
        self.assertEqual(book.follow(1,2,"小林","地图")[0],"ch2-10")

    def test_hybrid(self):
        self.assertEqual(self.book.hybrid("沈砚 茶盏",2)[0],"ch2-3")
        self.assertFalse(self.book.lookup("沈砚 茶盏",1))
        self.assertEqual(len(set(self.book.hybrid("沈砚"))),len(self.book.hybrid("沈砚")))
        with self.assertRaises(ValueError):
            self.book.hybrid(" ")


if __name__=="__main__":
    unittest.main(verbosity=2)
