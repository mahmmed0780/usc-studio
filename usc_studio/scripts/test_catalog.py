import sys
import json
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
import usc
from selftest import fixture


class Catalog(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.src=self.root/"src"
        self.out=self.root/"catalog"
        self.a=self.src/"a"
        self.b=self.src/"b"
        self.snapshot=self.out/"catalog.json"

    def cli(self,*args):
        with patch.object(sys,"argv",["usc",*map(str,args)]):
            return usc.main()

    def build(self):
        return self.cli("catalog",self.out,"sample="+str(self.src))

    def fuse(self):
        return self.cli("fuse",self.root/"merged",self.a,self.b,"--name","new-skill","--description","Process office tasks")

    def test_arabic(self):
        usc.save(fixture("frontend-design"),self.a)
        usc.save(fixture("test-driven-development"),self.b)
        self.build()
        rows=self.cli("search",self.snapshot,"تصميم")["matches"]
        self.assertEqual([r["name"] for r in rows],["frontend-design"])

    def test_identical(self):
        usc.save(fixture(),self.a)
        self.build()
        result=self.cli("catalog",self.root/"next","sample="+str(self.src),"--previous",self.snapshot)
        self.assertEqual(result["changes"],{"unchanged":1})

    def test_diff(self):
        usc.save(fixture("alpha"),self.a)
        usc.save(fixture("beta"),self.b)
        self.build()
        (self.a/"SKILL.md").write_bytes(fixture("alpha",extra="user-invocable: false\n")["SKILL.md"])
        (self.b/"SKILL.md").unlink()
        usc.save(fixture("gamma"),self.src/"c")
        result=self.cli("catalog",self.root/"next","sample="+str(self.src),"--previous",self.snapshot)
        self.assertEqual(result["changes"],{"modified":1,"added":1})
        self.assertEqual(result["removed"],["sample/b/SKILL.md"])
        row=json.loads((self.root/"next/catalog.json").read_text())["rows"][0]
        self.assertTrue(row["controls_changed"])
        self.assertEqual(row["changed_files"],["SKILL.md"])

    def test_names(self):
        for p in (self.a,self.b):
            usc.save(fixture(),p)
        self.assertEqual(self.build()["conflicts"],2)
        self.assertRaises(ValueError,self.fuse)

    def test_pins(self):
        for i,p in enumerate((self.a,self.b)):
            usc.save({**fixture("sample-"+str(i)),"requirements.txt":f"example=={i}.0".encode()},p)
        self.assertEqual(self.build()["conflicts"],2)
        self.assertRaises(ValueError,self.fuse)

    def test_node(self):
        for i,p in enumerate((self.a,self.b)):
            usc.save({**fixture("sample-"+str(i)),"package.json":json.dumps({"dependencies":{"sample":f"{i}.0.0"}}).encode()},p)
        self.assertEqual(self.build()["conflicts"],2)

    def test_escaped(self):
        files=fixture()
        files["SKILL.md"]=files["SKILL.md"].replace(b"Draft office note",b"<script>BAD()</script>")
        usc.save(files,self.a)
        self.build()
        self.assertNotIn("<script>BAD()", (self.out/"USC-Manager.html").read_text())

    def test_invalid(self):
        usc.save({"SKILL.md":b"missing"},self.a)
        usc.save(fixture(),self.b)
        self.assertEqual(self.build()["blocked"],1)

    def test_fuse(self):
        for n,p in (("alpha",self.a),("beta",self.b)):
            usc.save({**fixture(n,body="[details](references/example.md)"),"references/example.md":n.encode()},p)
        self.assertTrue(self.fuse()["test"]["passed"])
        for name in ("alpha","beta"):
            self.assertEqual((self.root/"merged/candidate/references"/name/"references/example.md").read_text(),name)

    def test_permissions(self):
        usc.save(fixture("alpha",extra="allowed-tools: Read\n"),self.a)
        usc.save(fixture("beta"),self.b)
        self.assertRaises(ValueError,self.fuse)
        self.assertFalse((self.root/"merged").exists())

    def test_source_protection(self):
        usc.save(fixture(),self.a)
        with self.assertRaises(ValueError):
            self.cli("catalog",self.a/"out","a="+str(self.a))


if __name__=="__main__":
    unittest.main(verbosity=2)
