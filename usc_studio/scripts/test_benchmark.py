"""Offline tests with synthetic records."""
import unittest
from benchmark import plan,evaluate,grade
from dashboard import render


class Benchmark(unittest.TestCase):
    def setUp(self):
        self.suite={"cases":[dict(id="a",prompt="private prompt",include=[["طلب النقل","طلب نقل"]],
                                  exclude=["00000"],max_lines=1,labels=["النوع"])]}
        self.skills={k:dict(sha256=k,score=100,status="review") for k in ("x","y")}
        self.records=plan(self.suite,self.skills,"<test>",2)
        for i,r in enumerate(self.records["runs"]):
            r.update(output="طلب النقل" if i%2 else "طلب نقل",tokens=11+i,cost_usd=i+1,latency_ms=100-i)

    def score(self,**kwargs):
        return evaluate(self.suite,self.skills,self.records,**kwargs)

    def test_tie(self):
        self.assertEqual(self.score()["leaders"],["x","y"])

    def test_metrics(self):
        for metric,name in [("tokens","x"),("latency_ms","y"),("cost_usd","x")]:
            self.assertEqual(self.score(priority=metric)["leaders"],[name])

    def test_budget(self):
        self.assertEqual(self.score(budget=4)["leaders"],["x"])
        self.assertEqual(self.score(budget=3)["leaders"],[])
        self.records["runs"][0].pop("cost_usd")
        self.assertEqual(self.score(budget=9)["reason"],"missing_cost")

    def test_unmeasured(self):
        self.records["runs"][0].pop("tokens")
        self.assertEqual(self.score(priority="tokens")["reason"],"missing_metric")
        self.assertIsNone(self.score()["rows"][0]["tokens"])

    def test_error(self):
        self.records["runs"][0].update(output=None,error="failure")
        self.assertEqual(self.score(priority="tokens")["leaders"],["y"])
        self.assertEqual(self.score()["rows"][1]["pass_pct"],50)

    def test_snapshot(self):
        self.skills["x"]["sha256"]="different"
        self.assertRaises(ValueError,self.score)

    def test_missing(self):
        self.records["runs"].pop()
        self.assertRaises(ValueError,self.score)

    def test_duplicate(self):
        self.records["runs"].append(self.records["runs"][0])
        self.assertRaises(ValueError,self.score)

    def test_rules(self):
        self.assertEqual(grade(self.suite["cases"][0],"طلب نقل\n00000"),["exclude:1","max_lines"])
        self.assertEqual(grade({"exact":"ok","max_chars":2},"bad"),["exact","max_chars"])

    def test_all_fail(self):
        for r in self.records["runs"]:
            r["output"]="other"
        self.assertEqual(self.score()["leaders"],[])

    def test_blocked(self):
        self.skills["x"]["status"]="blocked"
        self.records=plan(self.suite,self.skills,"test",1)
        self.assertEqual(len(self.records["runs"]),1)
        self.records["runs"][0]["output"]="طلب نقل"
        self.assertEqual(self.score()["leaders"],["y"])

    def test_bad_metric(self):
        for value in (True,-1,float("nan"),2.5):
            self.records["runs"][0]["tokens"]=value
            self.assertRaises(ValueError,self.score)

    def test_report(self):
        page=render(self.score())
        self.assertNotIn("<test>",page)
        self.assertNotIn("private prompt",page)
        self.assertNotIn("طلب النقل",page)
        self.assertIn("&lt;test&gt;",page)


if __name__=="__main__":
    unittest.main(verbosity=2)
