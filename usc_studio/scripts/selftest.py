"""Run isolated USC regression checks without network or account changes."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import usc


def fixture(name="office", body="Summarize this request.", extra=""):
    return {"SKILL.md": f"---\nname: {name}\ndescription: Draft office note\n{extra}---\n{body}".encode()}


class Tests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.source = self.base/"input"
        self.out = self.base/"output"
        self.root = self.base/"skills"

    def cli(self, *args):
        with patch.object(sys,"argv",["usc.py", *map(str,args)]):
            return usc.main()

    def test_arabic(self):
        files = fixture(body="اكتب $ARGUMENTS[0] إلى $1 وفق [النموذج](references/Form.md)",
                        extra="argument-hint: 'request recipient'\n")
        files["references/form.md"] = "الموضوع".encode()
        usc.save(files,self.source)
        scan = self.cli("scan",self.source)
        result = self.cli("auto",self.source,self.out)
        self.assertEqual(result["source_digest"],scan["sha256"])
        self.assertEqual(result["score"],100)
        self.assertEqual(result["repaired"],["SKILL.md"])
        test = self.cli("test",self.out/"candidate","--arg","طلب نقل","--arg","الإدارة","--expect","طلب نقل إلى الإدارة")
        self.assertTrue(test["test"]["passed"])
        self.assertEqual(self.cli("test",self.out/"candidate","--arg","نقل")["status"],"blocked")

    def test_punctuation(self):
        usc.save(fixture(body="طلب $0 إلى $1. المبلغ $1.50"),self.source)
        self.cli("auto",self.source,self.out)
        result=self.cli("test",self.out/"candidate","--arg","نقل","--arg","شؤون المواطنين",
                        "--expect","طلب نقل إلى شؤون المواطنين. المبلغ $1.50")
        self.assertTrue(result["test"]["passed"])

    def test_expectation(self):
        usc.save(fixture(body="اكتب $ARGUMENTS"),self.source)
        self.cli("auto",self.source,self.out)
        result=self.cli("test",self.out/"candidate","--arg","نقل","--expect","إجازة")
        self.assertFalse(result["test"]["passed"])

    def test_github_snapshot(self):
        import io
        import zipfile
        data=io.BytesIO()
        with zipfile.ZipFile(data,"w") as archive:
            archive.writestr("repo-main/skills/office/SKILL.md",fixture()["SKILL.md"])
            archive.writestr("repo-main/other.txt",b"outside")
        data.seek(0)
        with patch("convert.urlopen",return_value=data):
            report=self.cli("auto","https://github.com/example/repo/tree/main/skills/office",self.out)
        self.assertEqual(report["files"],["SKILL.md"])
        self.assertEqual(report["status"],"review")

    def test_legacy(self):
        usc.save(fixture(body="[file](File.md)") | {"file.md":b"ok"},self.source)
        self.assertEqual(self.cli("convert",self.source,self.out)["status"],"blocked")
        repaired=self.base/"repaired"
        self.cli("repair",self.out/"candidate",repaired)
        self.assertEqual(self.cli("verify",repaired)["status"],"review")

    def test_currency(self):
        files,_=usc.adapt(fixture(body="Price $5 and $50 + $200 = $250, index $ARGUMENTS[20]"))
        self.assertIn(b"Price $5 and $50 + $200 = $250, index [user argument at index 20]",files["SKILL.md"])

    def test_code_literal(self):
        files,_=usc.adapt(fixture(body="Use `!` for emphasis.\n```py\nvalue='$50'\n```"))
        self.assertEqual(usc.inspect(files)["status"],"review")
        self.assertEqual(usc.inspect(fixture(body="Run !`example`"))["status"],"blocked")

    def test_manifest_version(self):
        files,_=usc.adapt(fixture(extra="version: 4.0.5\n"))
        self.assertEqual(usc.parse(files["SKILL.md"])[0]["metadata"]["source-version"],"4.0.5")
        files,_=usc.adapt(fixture(extra="version: 4.0.5\nallowed-tools: Read\n"))
        self.assertEqual(usc.inspect(files)["status"],"blocked")

    def test_connectors(self):
        files={"a/b/SKILL.md":fixture(body="[link](../../CONNECTORS.md)")["SKILL.md"],"CONNECTORS.md":b"example"}
        converted,_=usc.adapt(files)
        self.assertEqual(converted["references/CONNECTORS.md"],b"example")
        self.assertEqual(usc.inspect(converted)["missing_links"],[])
        self.assertEqual(usc.inspect({"SKILL.md":files["a/b/SKILL.md"]})["status"],"blocked")

    def test_slash_usage(self):
        files,_=usc.adapt(fixture(body="```\n/office $ARGUMENTS\n```\nInspect @$1"))
        self.assertNotIn(b"index 1",files["SKILL.md"])
        self.assertEqual(usc.inspect(files)["status"],"review")

    def test_batch(self):
        for folder,name in (("one","good"),("two","duplicate"),("three","duplicate")):
            usc.save(fixture(name),self.source/folder)
        usc.save({"SKILL.md":b"broken"},self.source/"broken")
        result=self.cli("batch",self.source,self.out)
        self.assertEqual((result["total"],result["review"],result["blocked"]),(4,1,3))
        self.assertEqual(self.cli("auto",self.source,self.base/"one","--name","good")["score"],100)

    def test_nested(self):
        usc.save(fixture(),self.source)
        usc.save(fixture("child"),self.source/"child")
        result=self.cli("batch",self.source,self.out)
        self.assertEqual(result["review"],2)
        self.assertEqual(len(list(self.out.rglob("SKILL.md"))),2)

    def test_controls(self):
        files,_=usc.adapt(fixture(extra="allowed-tools: Read\n"))
        self.assertEqual(usc.inspect(files)["status"],"blocked")

    def test_dependencies(self):
        files=fixture()
        files["requirements.txt"]=b"PyYAML>=6 # trusted\npackaging>9999\nusc-missing-test-pkg==1"
        files["package.json"]=b'{"dependencies":{"test":"^1"}}'
        usc.save(files,self.source)
        items=self.cli("deps",self.source)["items"]
        self.assertCountEqual([x["state"] for x in items],["ok","mismatch","missing","review"])

    def test_links(self):
        self.assertEqual(usc.inspect(fixture(body="[missing](gone.md)"))["score"],80)

    def test_code(self):
        files=fixture()
        files["script.py"]=b"raise RuntimeError()"
        usc.save(files,self.source)
        self.assertTrue(self.cli("test",self.source)["test"]["passed"])
        files["script.py"]=b"return 0"
        self.assertEqual(usc.inspect(files)["status"],"blocked")

    def test_bad_json(self):
        self.assertEqual(usc.inspect(dict(fixture(), **{"data.json":b"{"}))["status"],"blocked")

    def test_output(self):
        usc.save(fixture(),self.source)
        with self.assertRaises(ValueError):
            self.cli("auto",self.source,self.source/"draft")

    def test_review(self):
        usc.save(fixture(),self.source)
        with self.assertRaises(ValueError):
            self.cli("install",self.source,"--root",self.root,"--approve","wrong")
        self.assertFalse(self.root.exists())

    def prepare(self):
        usc.save(fixture(),self.source)
        self.old=usc.digest(fixture())
        self.dest=self.root/"office"
        self.cli("install",self.source,"--approve",self.old,"--root",self.root)
        new=fixture(body="Updated version")
        usc.save(new,self.out)
        self.new=usc.digest(new)

    def update(self):
        return self.cli("update",self.out,"--approve",self.new,"--current",self.old,"--root",self.root)

    def rollback(self):
        return self.cli("rollback","office","--current",self.new,"--root",self.root)

    def test_rollback(self):
        self.prepare()
        self.assertEqual(self.update()["sha256"],self.new)
        self.assertEqual(self.rollback()["sha256"],self.old)
        self.assertEqual(usc.read_files(self.dest),fixture())

    def test_recovery(self):
        self.prepare()
        with patch("history.os.replace",side_effect=OSError("simulated failure")):
            with self.assertRaises(OSError):
                self.update()
        self.assertEqual(usc.read_files(self.dest),fixture())
        self.assertEqual(self.update()["sha256"],self.new)

    def test_stale(self):
        self.prepare()
        (self.dest/"local.txt").write_text("keep")
        with self.assertRaises(ValueError):
            self.update()
        self.assertEqual((self.dest/"local.txt").read_text(),"keep")

    def test_backup(self):
        self.prepare()
        backup=Path(self.update()["backup"])
        (backup/"SKILL.md").write_text("changed")
        with self.assertRaises(ValueError):
            self.rollback()
        self.assertEqual(usc.digest(usc.read_files(self.dest)),self.new)


if __name__=="__main__":
    unittest.main(verbosity=2)
