"""Local integration tests for reviewed candidates and fixed artifact probes."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import sys

import usc
import refine
from selftest import fixture


class Refine(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.source=self.root/"source"
        self.output=self.root/"out"
        self.memory=self.root/"memory"

    def cli(self,*args):
        with patch.object(sys,"argv",["usc",*map(str,args)]):
            return usc.main()

    def test_memory(self):
        files=fixture(body="[guide](old/guide.md#test)")
        files["references/one/guide.md"]=b"approved"
        usc.save(files,self.source)
        def run(folder):
            return self.cli("auto",self.source,self.root/folder,"--memory",self.memory)
        first=run("first")
        self.assertEqual(first["healing"]["missing_after"],0)
        self.assertIn("#test",(self.root/"first/candidate/SKILL.md").read_text())
        usc.save({"guide.md":b"different"},self.source/"references/two")
        self.assertEqual(run("next")["healing"]["reused"],1)
        (self.source/"references/one/guide.md").write_bytes(b"changed")
        self.assertEqual(run("last")["status"],"blocked")
        self.assertNotIn("approved",next(self.memory.iterdir()).read_text())

    def test_permissions(self):
        usc.save(fixture(extra="user-invocable: false\nallowed-tools: Read\n"),self.source)
        report=self.cli("auto",self.source,self.output)
        self.assertEqual(len(report["permissions"]),2)
        self.assertEqual(report["status"],"blocked")
        self.assertFalse(report["permissions"][1]["source_value"])

    def test_blocked(self):
        with self.assertRaises(ValueError):
            refine.runtime({"status":"blocked"},self.source,"html",None)

    def test_memory_location(self):
        usc.save(fixture(),self.source)
        with self.assertRaises(ValueError):
            self.cli("auto",self.source,self.output,"--memory",self.source/"memory")

    def test_no_outside_rewrite(self):
        files=fixture(body="[guide](../guide.md)")
        files["references/guide.md"]=b"text"
        self.assertEqual(refine.heal(files,usc.inspect,usc.repair)[1]["status"],"blocked")

    def test_defer(self):
        chunk="## Examples\n"+"Useful example. "*20+"\n"
        usc.save(fixture(body="Do the task.\n"+chunk+"## Next\nKeep this."),self.source)
        result=self.cli("optimize",self.source,self.output,"--defer","Examples")
        self.assertTrue(result["test"]["passed"])
        self.assertEqual((self.output/"candidate/usc-examples.md").read_text(),chunk)
        self.assertIn("Keep this.",(self.output/"candidate/SKILL.md").read_text())
        self.assertIsNone(result["optimization"]["tokens_after"])

    def test_mandatory(self):
        with self.assertRaises(ValueError):
            refine.optimize(fixture(body="## Examples\nMust keep. "+"x"*200),usc.parse,None,"Examples")

    def test_code_whitespace(self):
        code="```txt\n1\n\n\n2\n```"
        files=fixture(body="Hello\n\n\n\n"+code)
        out,stats=refine.optimize(files,usc.parse)
        self.assertIn(code,out["SKILL.md"].decode())
        self.assertLess(stats["chars_after"],stats["chars_before"])

    def test_captions(self):
        usc.save(fixture(),self.source)
        f=self.root/"captions.json"
        row={"startMs":0,"endMs":8,"text":"طلب"}
        f.write_text(json.dumps([row]))
        self.assertTrue(self.cli("runtime",self.source,"captions",f,"--count",1)["passed"])
        f.write_text(json.dumps([row,row]))
        self.assertFalse(self.cli("runtime",self.source,"captions",f)["passed"])

    def test_html(self):
        usc.save(fixture(),self.source)
        f=self.root/"document"
        f.write_text('<html dir="rtl"><title>Arabic</title><main></main></html>')
        self.assertTrue(self.cli("runtime",self.source,"html",f)["passed"])
        f.write_text("<html></html>")
        self.assertFalse(self.cli("runtime",self.source,"html",f)["passed"])

    def test_invalid_pdf(self):
        usc.save(fixture(),self.source)
        f=self.root/"bad.pdf"
        f.write_bytes(b"invalid")
        self.assertFalse(self.cli("runtime",self.source,"pdf",f)["passed"])


if __name__=="__main__":
    unittest.main(verbosity=2)
