import json
import sys
import tempfile
import unittest
import tarfile
from pathlib import Path
from unittest.mock import patch
from selftest import fixture
import usc


class Portable(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.src=self.root/"candidate"
        self.files=fixture("office")
        self.files["references/example.md"]="طلب نقل".encode()
        usc.save(self.files,self.src)

    def cli(self,*args):
        with patch.object(sys,"argv",["usc",*map(str,args)]):
            return usc.main()

    def export(self,target):
        return self.cli("export",self.src,self.root/target,"--target",target,"--approve",usc.digest(self.files))

    def test_archives(self):
        for target,folder in (("codex",".agents"),("claude",".claude"),("copilot",".github")):
            result=self.export(target)
            with tarfile.open(self.root/target/result["archive"]) as t:
                for k,b in self.files.items():
                    self.assertEqual(t.extractfile(folder+"/skills/office/"+k).read(),b)
            self.assertFalse(result["installed"])

    def test_digest(self):
        (self.src/"new.md").write_text("change")
        self.assertRaises(ValueError,self.export,"codex")

    def test_block(self):
        self.files["SKILL.md"]=fixture(extra="permissions: Read\n")["SKILL.md"]
        (self.src/"SKILL.md").write_bytes(self.files["SKILL.md"])
        self.assertRaises(ValueError,self.export,"claude")

    def test_host_settings(self):
        self.files["agents/openai.yaml"]=b"interface: {}"
        (self.src/"agents").mkdir()
        (self.src/"agents/openai.yaml").write_bytes(self.files["agents/openai.yaml"])
        self.assertRaises(ValueError,self.export,"copilot")

    def test_studio(self):
        self.cli("catalog",self.root/"catalog","sample="+str(self.src))
        data=self.root/"catalog/catalog.json"
        obj=json.loads(data.read_text())
        obj["rows"][0]["description"]="</script><script>bad()</script>"
        data.write_text(json.dumps(obj))
        page=self.root/"test.html"
        self.cli("studio",data,page)
        self.assertNotIn("<script>bad()",page.read_text())
        self.assertRaises(FileExistsError,self.cli,"studio",data,page)

    def test_no_replace(self):
        self.export("codex")
        self.assertRaises(ValueError,self.export,"codex")


if __name__=="__main__":
    unittest.main(verbosity=2)
