"""Offline, paired evaluation of rendered prompts or independently recorded outputs."""
import hashlib
import json
import math
import statistics
import unicodedata
from pathlib import Path

METRICS = ("latency_ms", "tokens", "cost_usd")
RULES = {"id", "prompt", "include", "exclude", "exact", "max_lines", "max_chars", "labels"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load(path):
    path = Path(path)
    require(path.is_file() and path.stat().st_size <= 16_000_000, "Expected JSON file up to 16 MB")
    return json.loads(path.read_text(encoding="utf-8-sig"))


def fingerprint(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def text(value):
    return isinstance(value, str) and value.strip()


def validate(suite):
    require(isinstance(suite, dict) and set(suite)=={"cases"}, "Expected cases only")
    cases = suite["cases"]
    require(isinstance(cases, list) and 1 <= len(cases) <= 200, "Use 1–200 cases")
    ids = set()
    for c in cases:
        require(isinstance(c, dict) and not set(c)-RULES, "Unknown case key")
        require(text(c.get("id")) and c["id"] not in ids and text(c.get("prompt")), "Missing prompt or duplicate id")
        ids.add(c["id"])
        require(c.get("include") or text(c.get("exact")), "Set at least one positive check")
        for rule in ("include","exclude"):
            values = c.get(rule, [])
            require(isinstance(values, list), "Use a list of strings")
            for v in values:
                require(text(v) or (rule=="include" and isinstance(v,list) and v and all(map(text,v))),
                        "Use nonempty strings or alternative phrases in include")
        for k in ("max_lines","max_chars"):
            if k in c:
                require(type(c[k]) is int and c[k]>0, "Invalid length constraint")
        if "labels" in c:
            require(isinstance(c["labels"],list) and len(c["labels"])==len(c.get("include",[]))
                    and all(map(text,c["labels"])), "One public label per inclusion rule")
        if "exact" in c:
            require(text(c["exact"]), "Invalid exact text")
    return cases


def norm(s):
    return unicodedata.normalize("NFC", s.strip()).casefold()


def grade(case, output):
    content = norm(output)
    failures = []
    for index, clause in enumerate(case.get("include", []),1):
        alternatives = clause if isinstance(clause,list) else [clause]
        if not any(norm(s) in content for s in alternatives):
            failures.append(f"include:{index}")
    for index, phrase in enumerate(case.get("exclude", []),1):
        if norm(phrase) in content:
            failures.append(f"exclude:{index}")
    if "exact" in case and output.strip()!=case["exact"].strip():
        failures.append("exact")
    if len(output.strip().splitlines()) > case.get("max_lines",math.inf):
        failures.append("max_lines")
    if len(output.strip()) > case.get("max_chars",math.inf):
        failures.append("max_chars")
    return failures


def plan(suite, skills, environment, repeats):
    require(text(environment) and 1<=repeats<=20, "Specify environment and 1–20 repeats")
    cases = validate(suite)
    require(1<=len(skills)<=32, "Use 1–32 candidates")
    require(len(skills)*len(cases)*repeats<=5000, "Too many trials")
    return dict(schema=1, environment=environment, suite_sha256=fingerprint(suite),
                repeats=repeats, skills={name:r["sha256"] for name,r in skills.items()},
                runs=[dict(skill=name,case=c["id"],trial=i,output=None)
                      for i in range(1,repeats+1) for c in cases for name,r in skills.items()
                      if r["status"]!="blocked"])


def evaluate(suite, skills, records, priority="quality", budget=None):
    require(priority in ("quality",)+METRICS, "Invalid priority")
    require(budget is None or (math.isfinite(budget) and budget>=0), "Invalid total USD budget")
    require(type(records.get("repeats")) is int, "Invalid repeat count")
    expected = plan(suite,skills,records["environment"],records["repeats"])
    def key(r):
        require(type(r["trial"]) is int, "Invalid trial number")
        return r["skill"],r["case"],r["trial"]
    required = {key(r) for r in expected.pop("runs")}
    require({k:v for k,v in records.items() if k!="runs"}==expected,
            "Suite, skill snapshot or manifest changed. Prepare a fresh plan.")
    indexed = {}
    for run in records["runs"]:
        k = key(run)
        require(k in required and k not in indexed, "Unexpected or duplicate trial")
        require(not set(run)-{"skill","case","trial","output","error",*METRICS}, "Unknown trial field")
        require((text(run.get("output")) and run.get("error") is None)
                or (text(run.get("error")) and run.get("output") is None),
                "Record one output or an explicit execution error for every trial")
        for m in METRICS:
            if run.get(m) is not None:
                value = run[m]
                require(type(value) in (int,float) and math.isfinite(value) and value>=0
                        and (m!="tokens" or type(value) is int), "Invalid metric: "+m)
        indexed[k] = run
    require(set(indexed)==required, "Incomplete paired comparison")
    cases = {c["id"]:c for c in suite["cases"]}
    rows = []
    for name,report in skills.items():
        results = []
        samples = {m:[] for m in METRICS}
        for (skill,cid,i),run in indexed.items():
            if skill!=name:
                continue
            failures = ["execution"] if run.get("error") else grade(cases[cid],run["output"])
            labels=cases[cid].get("labels",[])
            results.append(dict(case=cid,trial=i,failures=failures,
                                labels={f"include:{j}":label for j,label in enumerate(labels,1)
                                        if f"include:{j}" in failures}))
            for metric in samples:
                if run.get(metric) is not None:
                    samples[metric].append(run[metric])
        n = len(results)
        metrics = {m:(statistics.median(values) if m=="latency_ms" else sum(values))
                   if n and len(values)==n else None for m,values in samples.items()}
        passed = sum(not r["failures"] for r in results)
        rows.append(dict(name=name,compatibility=report["score"],blocked=not n,passed=passed,
                         total=n,pass_pct=round(100*passed/n,2) if n else None,
                         results=results,**metrics))
    rows.sort(key=lambda row:(row["blocked"],-row["passed"],row["name"]))
    pool=[r for r in rows if not r["blocked"]]
    reason="quality"
    if not pool:
        reason="all_blocked"
    elif budget is not None:
        if any(r["cost_usd"] is None for r in pool):
            reason, pool = "missing_cost", []
        else:
            pool=[r for r in pool if r["cost_usd"]<=budget]
            if not pool:
                reason="over_budget"
    if pool:
        pool=[r for r in pool if r["passed"]==pool[0]["passed"] and r["passed"]>0]
        if not pool:
            reason="no_pass"
    if len(pool)>1 and priority!="quality":
        if any(r[priority] is None for r in pool):
            reason="missing_metric"
        else:
            best=min(r[priority] for r in pool)
            pool=[r for r in pool if r[priority]==best]
            reason=priority
    return dict(environment=records["environment"],suite_sha256=records["suite_sha256"],
                skills=records["skills"],repeats=records["repeats"],cases=len(cases),
                priority=priority,budget_usd=budget,rows=rows,leaders=[r["name"] for r in pool],
                reason=reason,scope="Recorded outputs. Metrics supplied by runner. No candidate code executed by scorer.")


def run(args,read_files,inspect,write_report):
    suite=load(args.suite)
    skills={}
    for path in args.candidates:
        require(Path(path).is_dir(), "Use local candidate directories")
        report=inspect(read_files(path))
        require(report["name"] not in skills,"Duplicate candidate name")
        skills[report["name"]]=report
    if args.cmd=="plan":
        records=plan(suite,skills,args.environment,args.repeats)
        args.output.mkdir(parents=True,exist_ok=False)
        write_report(args.output/"runs.json",records)
        write_report(args.output/"tasks.json",[{k:c[k] for k in ("id","prompt")} for c in suite["cases"]])
        return dict(trials=len(records["runs"]),directory=str(args.output),
                    excluded={n:r["blockers"]+r["missing_links"] for n,r in skills.items() if r["status"]=="blocked"})
    result=evaluate(suite,skills,load(args.runs),args.priority,args.budget)
    from dashboard import render
    html=render(result)
    args.output.mkdir(parents=True,exist_ok=False)
    write_report(args.output/"report.json",result)
    (args.output/"USC-Benchmark.html").write_text(html,encoding="utf8")
    return result
