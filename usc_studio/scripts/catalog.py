"""Snapshot comparison, keyword discovery and non-installing composition."""
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from packaging.requirements import Requirement, InvalidRequirement
from packaging.utils import canonicalize_name

GROUPS = {
    "تصميم الواجهات": "تصميم واجهة واجهات الواجهات مستخدم design frontend ux ui accessibility",
    "التطوير": "اختبار اختبارات تطوير برمجة debugging test testing development verification plans",
    "الفيديو": "فيديو الفيديو مونتاج ترجمة video storyboard captions remotion explainer",
    "المستندات": "ملف ملفات مستند مستندات مستندات وثائق تقرير pdf document documents coauthoring comms",
    "البيانات": "بيانات البيانات تحليل احصاء sql statistical data analysis",
    "الأتمتة": "أتمتة اتمتة تذاكر دعم automation workflows triage ticket webapp",
}


def tokens(value):
    return set(re.findall(r"[^\W_]+",value.casefold()))


def labels(name):
    return [label for label,words in GROUPS.items() if tokens(name)&tokens(words)]


def relevance(row,query):
    name=tokens(row["name"])
    desc=tokens(row["description"])
    related=set()
    for key in row["tags"]:
        related.update(tokens(GROUPS[key]+" "+key))
    return sum(8 if word in name else 3 if word in desc else 1 if word in related else 0
               for word in tokens(query))


def pins(files):
    result=defaultdict(set)
    for path,raw in files.items():
        if Path(path).name=="requirements.txt":
            for line in raw.decode("utf8","replace").splitlines():
                try:
                    req=Requirement(line.split("#")[0].strip())
                except InvalidRequirement:
                    continue
                if not req.marker:
                    for spec in req.specifier:
                        if spec.operator=="==" and "*" not in spec.version:
                            result["python/"+canonicalize_name(req.name)].add(spec.version)
        if Path(path).name=="package.json":
            try:
                manifest=json.loads(raw)
            except ValueError:
                continue
            if not isinstance(manifest,dict):
                continue
            for group in ("dependencies","devDependencies","peerDependencies"):
                deps=manifest.get(group)
                if isinstance(deps,dict):
                    for name,v in deps.items():
                        if isinstance(v,str) and re.fullmatch(r"\d+\.\d+\.\d+",v):
                            result["node/"+name].add(v)
    return {k:sorted(v) for k,v in result.items()}


def conflicts(rows):
    names=Counter(r["name"] for r in rows)
    versions=defaultdict(set)
    for row in rows:
        for pkg,vs in row["pins"].items():
            versions[pkg].update(vs)
    for row in rows:
        row["conflicts"]=[]
        if names[row["name"]]>1:
            row["conflicts"].append("duplicate-name")
            row["status"]="blocked"
        for pkg in row["pins"]:
            if len(versions[pkg])>1:
                row["conflicts"].append("pin:"+pkg)


def compare(rows,previous):
    old={r["id"]:r for r in previous["rows"]} if previous else {}
    for r in rows:
        before=old.pop(r["id"],None)
        r["change"]="baseline" if previous is None else "added" if before is None else "unchanged"
        if before:
            r["changed_files"]=sorted(p for p in set(before["files"])|set(r["files"])
                                      if before["files"].get(p)!=r["files"].get(p))
            if r["changed_files"]:
                r["change"]="modified"
            elif before["status"]!=r["status"] or before["candidate"]!=r["candidate"]:
                r["change"]="review-changed"
            r["controls_changed"]=before["control_digest"]!=r["control_digest"]
    return [r["id"] for r in old.values()]


def fingerprint(data):
    return hashlib.sha256(data).hexdigest()


def catalog(args,api):
    rows=[]
    for source in args.sources:
        # Logical aliases remain stable when a pinned revision or its directory changes.
        alias,sep,location=source.partition("=")
        api.check(sep and re.fullmatch(r"[a-zA-Z0-9_.-]+",alias) and location,"Use alias=path or alias=https://github.com/owner/repo")
        api.check(not any(r["source"]==alias for r in rows),"Duplicate source alias")
        check_location(args.output,location,api)
        files=api.read_files(location)
        digest=api.digest(files)
        paths=sorted(p for p in files if Path(p).name=="SKILL.md")
        api.check(paths,"No SKILL.md in "+alias)
        for path in paths:
            prefix=path[:-8]
            definition={p[len(prefix):]:v for p,v in files.items() if p.startswith(prefix)}
            row=dict(id=alias+"/"+path,source=alias,name=path,description="",status="blocked",
                     score=0,controls=[],pins={},candidate=None,issues=[],control_digest=None)
            try:
                meta,_=api.parse(files[path])
                row.update(name=meta["name"],description=meta["description"])
                bundle,detail=api.adapt(files,exact=path,source_hash=digest)
                fixed,report,_,_=api.refine.heal(bundle,api.inspect,api.repair)
                controls=detail["controls"]
                record={k:meta.get(k) for k in controls}
                record["marker"]=str(meta.get("metadata",{}))
                row.update(status=report["status"],score=report["score"],pins=pins(bundle),
                           controls=controls,candidate=report["sha256"],
                           control_digest=fingerprint(json.dumps(record,sort_keys=True,default=str).encode()),
                           issues=report["blockers"]+report["missing_links"])
                if any("credential" in issue or "Private or control" in issue for issue in row["issues"]):
                    row["description"]=""
                for label,_ in detail["changes"]:
                    if label.startswith("bundled "):
                        definition["@shared/"+label[8:]]=files[label[8:]]
            except Exception as exc:
                row["issues"]=["Unable to inspect: "+type(exc).__name__]
            row["files"]={k:fingerprint(v) for k,v in definition.items()}
            row["tags"]=labels(row["name"])
            rows.append(row)
    conflicts(rows)
    previous=api.benchmark.load(args.previous) if args.previous else None
    if previous is not None:
        api.check(previous.get("schema")=="usc-catalog-1","Wrong snapshot type")
    removed=compare(rows,previous)
    result=dict(schema="usc-catalog-1",rows=rows,removed=removed)
    from panel import render
    html=render(result)
    args.output.mkdir(parents=True,exist_ok=False)
    api.write_report(args.output/"catalog.json",result)
    (args.output/"USC-Manager.html").write_text(html,encoding="utf8")
    return dict(total=len(rows),blocked=sum(r["status"]=="blocked" for r in rows),
                conflicts=sum(bool(r["conflicts"]) for r in rows),changes=dict(Counter(r["change"] for r in rows)),
                removed=removed,directory=str(args.output))


def search(args,api):
    data=api.benchmark.load(args.snapshot)
    api.check(data.get("schema")=="usc-catalog-1","Wrong snapshot type")
    results=[]
    for row in data["rows"]:
        rank=relevance(row,args.query)
        if rank and (not args.ready or row["status"]=="review"):
            results.append(dict(name=row["name"],id=row["id"],match=rank,status=row["status"],
                                conflicts=row["conflicts"],compatibility=row["score"]))
    return {"matches":sorted(results,key=lambda r:(r["status"]=="blocked",-r["match"],r["name"]))}


def check_location(output,location,api):
    dest=output.resolve()
    api.check(not {p.casefold() for p in dest.parts}&{".agents",".codex",".claude","remote-skills"},
              "Keep drafts outside skill discovery")
    if not str(location).startswith("https://"):
        src=Path(location).resolve()
        api.check(not dest.is_relative_to(src.parent if src.is_file() else src),"Output inside source")


def fuse(args,api):
    api.check(re.fullmatch(api.NAME,args.name) and len(args.name)<=64,"Invalid fused name")
    api.valid_path(args.name)
    api.check(2<=len(args.candidates)<=10,"Use two to ten reviewed candidates")
    rows=[]
    outputs={}
    lines=["---","name: "+json.dumps(args.name),"description: "+json.dumps(args.description,ensure_ascii=False),
           "---","# Combined workflow","",
           "Apply the following stages in order to the same task. Pass the relevant result to the next stage.",
           "Resolve all relative paths in each guide from its own directory. Preserve every restriction.",
           "Stop if stages disagree on permissions or if required inputs are unavailable.",""]
    for path in args.candidates:
        check_location(args.output,path,api)
        files=api.read_files(path)
        meta,_=api.parse(files["SKILL.md"])
        api.check(not set(meta)-{"name","description","license","metadata"},"Convert vendor controls before composition")
        report=api.inspect(files)
        name=report["name"]
        api.check(name!=args.name and report["status"]=="review","Blocked or recursive component: "+name)
        api.check(not any(p.startswith("agents/") for p in files),"Agent settings require manual composition")
        api.check(not any(p.casefold()=="guide.md" for p in files),"Guide name collision")
        rows.append(dict(name=name,status="review",pins=pins(files),sha256=report["sha256"]))
        base="references/"+name+"/"
        lines.append(f'{len(rows)}. Read [{name}]({base}guide.md) and complete its applicable steps.')
        for key,blob in files.items():
            outputs[base+("guide.md" if key=="SKILL.md" else key)]=blob
    conflicts(rows)
    api.check(not any(r["conflicts"] for r in rows),"Duplicate names or incompatible pins")
    outputs["SKILL.md"]=("\n".join(lines)+"\n").encode()
    report=api.inspect(outputs)
    test=api.smoke(outputs,report,api.save,api.read_files,api.digest,None)
    api.check(test["passed"],"Combined checks failed. Review cross-file references.")
    args.output.mkdir(parents=True,exist_ok=False)
    api.save(outputs,args.output/"candidate")
    result=dict(report,components=rows,test=test)
    api.write_report(args.output/"report.json",result)
    return result
