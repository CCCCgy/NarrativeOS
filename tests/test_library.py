import sys
from pathlib import Path
import unittest
from time import perf_counter
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
import web
from app.novel_library import Library
from app.story_live import Reader,Halt


class LibraryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.library=Library([t for t,_ in web.CHAPTERS],web.BLOCKS)
        cls.book=cls.library.get(cls.library.default)

    def test_sections(self):
        b=self.book
        self.assertEqual([c["number"] for c in b.chapters if c["kind"]=="chapter"],list(range(1,4)))
        self.assertTrue(all(b.pages[n] for n in range(1,4)))
        self.assertEqual(sum(map(len,b.pages.values())),len(b.ids))
        self.assertEqual(b.key,"wudu")

    def test_retrieval(self):
        b=self.book
        for n in (1,2,3):
            term=max(b.pages[n],key=lambda p:len(p["text"]))["text"][:5]
            self.assertEqual(b.lookup(term,order="book"),[k for k in b.ids if term in b.blocks[k]["text"]])
            self.assertTrue(b.lookup(term,n))
            self.assertTrue(b.lookup(term,n,"related"))
            self.assertFalse(b.lookup("unmatched-f7abec",n))

    def test_tools(self):
        b=self.book
        reader=Reader(b.blocks,"test",b)
        text=b.pages[3][0]["text"][:4]
        result=reader.read("search_prose",{"keyword":"3|"+text})
        self.assertIn("ch3-1",result)
        window=reader.read("read_window",{"block":"ch3-1"})
        self.assertIn("ch3-2",window)
        self.assertEqual(reader.refs["ch3-1"]["book"],b.key)
        with self.assertRaises(Halt):
            reader.read("read_window",{"block":"ch1-2"})
        self.assertEqual(reader.read("read_passage",{"block":"ch1-1"})["ch1-1"],b.blocks["ch1-1"]["text"])
        self.assertNotIn("ch4-1",self.library.sample.blocks)


if __name__=="__main__":
    unittest.main(verbosity=2)
