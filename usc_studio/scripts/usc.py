"""Universal Skill Converter 3.0.0. No imported commands are executed."""
import argparse
import ast
import hashlib
import json
import posixpath
import os
import re
import shutil
import sys
import tempfile
import unicodedata
from pathlib import Path, PurePosixPath
from urllib.parse import unquote
from importlib.metadata import version, PackageNotFoundError

import yaml
from convert import source
from checks import assess, smoke
import history
import benchmark
import refine
import catalog
import portable

TOOLS = "python3 node npm npx ffmpeg ffprobe blender git".split()
FLAGS = {
    "shell": r"curl\s|wget\s|subprocess\.|os\.system|child_process|\beval\(",
    "network": r"https?://|\bfetch\(|requests\.",
    "credential access": r"API_KEY|\.ssh/|\.env\b|os\.environ|process\.env",
    "review instructions": r"ignore (all |the )?(previous|prior)|bypass (approval|permission)",
    "provider feature": r"mcp__|Claude Code|\.claude/|\bTask\(",
    "packages": r"pip install|npm (install|ci)|npx ",
}
BLOCK = {
    "dynamic command": r"(?<![\w\x60])!\x60|\$\{?CLAUDE_(?:PLUGIN|SESSION|SKILL_DIR)|\$ARGUMENTS",
    "privileged or destructive action": r"\bsudo\s|\brm\s+-[rf]*r[f]*\s",
    "possible embedded credential": r"BEGIN (?:RSA |OPENSSH )?PRIVATE KEY|gh[pousr]_[A-Za-z0-9]{24,}",
}
CONTROL = {"allowed-tools","hooks","context","agent","disable-model-invocation","user-invocable","tools","permissions","disallowed-tools"}
NAME = r"[a-z0-9]+(?:-[a-z0-9]+)*"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def valid_path(key):
    for part in key.split("/"):
        check(part not in ("", ".", "..") and not part.endswith((" ", ".")) and
              not re.search(r'[<>:"\\|?*\x00-\x1f]',part) and
              not re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?",part),
              "Unsafe path: "+repr(key))


def read_files(src):
    files = {}
    seen = set()
    size = 0
    for key,n,read in source(str(src)):
        valid_path(key)
        keyid=unicodedata.normalize("NFC",key).casefold()
        check(keyid not in seen, "Duplicate path")
        seen.add(keyid)
        size+=n
        check(size<=64000000 and n<=8000000 and len(files)<5000,"Input too large")
        files[key]=read()
        check(len(files[key])==n, "Input changed")
    check(files, "Empty input")
    return files


def digest(files):
    h=hashlib.sha256()
    for k in sorted(files):
        h.update(k.encode()+b"\0"+hashlib.sha256(files[k]).digest())
    return h.hexdigest()


class StrictLoader(yaml.SafeLoader):
    def compose_node(self,parent,index):
        check(not self.check_event(yaml.AliasEvent),"YAML aliases unsupported")
        return super().compose_node(parent,index)

    def construct_mapping(self,node,deep=False):
        data=super().construct_mapping(node,deep)
        check(len(data)==len(node.value),"Duplicate YAML key")
        return data


def parse(raw):
    check(len(raw)<=512000,"Oversized definition")
    match=re.fullmatch(r"---[ \t]*\n(.*?)\n---[ \t]*\n(.+)",raw.decode("utf-8-sig").replace("\r\n","\n"),re.S)
    check(match,"Missing YAML header or body")
    meta=yaml.load(match[1],Loader=StrictLoader)
    check(isinstance(meta,dict) and all(isinstance(k,str) for k in meta),"Bad metadata")
    name=meta.get("name","")
    desc=meta.get("description")
    check(isinstance(name,str) and len(name)<=64 and re.fullmatch(NAME,name),"Invalid skill name")
    check(isinstance(desc,str) and desc.strip() and len(desc)<=1024 and match[2].strip(),"Invalid description or body")
    return meta,match[2]


def doctor():
    hints={t:bool(shutil.which(t)) for t in TOOLS}
    chrome=os.getenv("CHROME_BIN")
    hints["chrome_override"]=bool(chrome and Path(chrome).is_file() and os.access(chrome,os.X_OK))
    return hints


def inspect(files):
    meta,body=parse(files["SKILL.md"])
    blocks=["Requires explicit adaptation: "+k for k in sorted(CONTROL.intersection(meta))]
    if "<" in meta["description"] or ">" in meta["description"]:
        blocks.append("Remove angle brackets from description")
    notes={}
    missing=[]
    tools=set()
    packages={}
    for k,b in files.items():
        p=PurePosixPath(k)
        if k!="SKILL.md" and p.name.lower()=="skill.md":
            blocks.append("Nested definition: "+k)
        if any(part.lower() in (".git",".agents",".codex",".claude",".ssh",".github",".venv","node_modules") or part.lower().startswith(".env") for part in p.parts):
            blocks.append("Private or control path: "+k)
        tags=[]
        if p.suffix.lower() in (".sh",".command",".py",".js",".ts",".mjs",".ps1",".bat",".exe",".dll",".so"):
            tags.append("executable content")
        if k.startswith("agents/"):
            tags.append("agent settings")
        if b"\x00" in b[:2048]:
            notes[k]=["binary asset"]+tags
            continue
        text=b.decode("utf8","replace")
        if p.suffix==".json":
            try:
                json.loads(text)
            except ValueError:
                blocks.append(k+": malformed JSON")
                continue
        if p.suffix==".py":
            try:
                compile(text,k,"exec",dont_inherit=True)
                tree=ast.parse(text)
                imports=set()
                for node in ast.walk(tree):
                    if isinstance(node,ast.Import):
                        imports.update(n.name.split(".")[0] for n in node.names)
                    if isinstance(node,ast.ImportFrom) and node.module and not node.level:
                        imports.add(node.module.split(".")[0])
                packages[k]={"imports":sorted(imports)}
            except SyntaxError:
                blocks.append(k+": Python syntax error or interpreter mismatch")
        tags += [label for label,rx in FLAGS.items() if re.search(rx,text,re.I)]
        if re.search(r"""channel:\s*['"]chrome['"]""",text):
            tags.append("Chrome channel required; check CHROME_BIN support")
        for label,rx in BLOCK.items():
            if label=="dynamic command" and re.search(r"(?<![\w$])\$[0-9]+(?!\w|\.\d)",text):
                tags.append("review literal currency or runtime positional variables")
                prose=re.sub(r"```.*?```|~~~.*?~~~","",text,flags=re.S)
                if p.suffix.lower() in (".md",".mdx") and re.search(r"(?<![\w$])\$[0-9]+(?!\w|\.\d)",prose):
                    tags.append("confirm numeric values in prose before use")
            if label=="dynamic command" and p.suffix.lower() not in (".md",".mdx"):
                if re.search(rx,text,re.I):
                    tags.append("review runtime variables or embedded commands")
                continue
            if re.search(rx,text,re.I):
                blocks.append(k+": "+label)
        if tags:
            notes[k]=tags
        tools.update(re.findall(r"(?i)\b("+ "|".join(TOOLS)+r")\b",text.lower()))
        if p.name=="package.json":
            obj=json.loads(text)
            check(isinstance(obj,dict), "Invalid package.json")
            packages[k]={x:obj[x] for x in ("dependencies","devDependencies","engines","optionalDependencies","peerDependencies") if x in obj}
            check(all(isinstance(v,dict) for v in packages[k].values()), "Invalid dependency mapping")
            if obj.get("scripts"):
                notes.setdefault(k,[]).append("package scripts")
        if p.name=="requirements.txt":
            packages[k]=[]
            for line in text.splitlines():
                line=re.split(r"\s+#",line.strip(),maxsplit=1)[0]
                match=re.fullmatch(r"([a-zA-Z0-9][a-zA-Z0-9_.-]*)(?:\s*[<>=!~][a-zA-Z0-9_.+*<>=!~, -]*)?",line)
                if match:
                    try:
                        current=version(match[1])
                    except PackageNotFoundError:
                        current=None
                    packages[k].append([line.strip(),current])
                elif line.strip() and not line.startswith("#"):
                    blocks.append(k+": review nonstandard requirement")
        if p.suffix.lower()==".md":
            for ref in re.findall(r"(?:^|[\s`\"'])(?:\./)?((?:scripts|references|assets|examples|templates|core)/[a-zA-Z0-9_./-]+\.(?:py|js|sh|md|json|ts|html|svg|css))\b",text):
                if ref not in files and posixpath.join(str(p.parent),ref) not in files:
                    missing.append(k+" -> "+ref)
            for ref in re.findall(r"\]\(([^)\s]+)",text):
                ref=unquote(ref.split("#")[0].split("?")[0])
                if not ref or re.match("^(https?://|mailto:)",ref): continue
                dest=posixpath.normpath(posixpath.join(str(p.parent),ref))
                if dest not in files and not any(x.startswith(dest+"/") for x in files):
                    missing.append(k+" -> "+ref)
    for lic in re.findall(r"(?i)\bLICENSE\.(?:txt|md)",str(meta.get("license",""))):
        if lic not in files: missing.append(lic)
    if isinstance(meta.get("metadata"),dict) and meta["metadata"].get("usc-review"):
        blocks.append("Resolve original control settings before installation")
    outputs={}
    for item in missing:
        ref=item.split(" -> ")[-1]
        if ref.startswith("assets/"):
            scripts=[k for k,b in files.items() if k.startswith("scripts/") and ref.encode() in b]
            if scripts: outputs[ref]=scripts
    available=doctor()
    return assess(dict(name=meta["name"],sha256=digest(files),status="blocked" if blocks or missing else "review",
                possible_generators=outputs,blockers=blocks,missing_links=sorted(set(missing)),review=notes,
                runtime_hints={t:available[t] for t in sorted(tools)},manifests=packages,
                files=sorted(files)))


def save(files,dest):
    dest.mkdir(parents=True,exist_ok=False)
    for k,b in files.items():
        valid_path(k)
        p=dest/k
        p.parent.mkdir(parents=True,exist_ok=True)
        with p.open("xb") as fp: fp.write(b)


def adapt(files,selection=None,exact=None,source_hash=None):
    choices=[]
    for k in files:
        if PurePosixPath(k).name!="SKILL.md": continue
        if exact and k!=exact: continue
        m,body=parse(files[k])
        if selection is None or m["name"]==selection: choices.append((k,m,body))
    check(len(choices)==1,"Select one exact --name or narrow the source path")
    key,m,body=choices[0]
    prefix=key[:-8]
    bundle={k[len(prefix):]:b for k,b in files.items() if k.startswith(prefix)}
    nested=[k[:-8] for k in bundle if k.endswith("/SKILL.md")]
    if nested:
        bundle={k:b for k,b in bundle.items() if not any(k.startswith(d) for d in nested)}
    header={k:m[k] for k in ("name","description","license") if k in m}
    controls=sorted(set(m)-{"name","description","license","argument-hint","metadata"})
    if "metadata" in m and not isinstance(m["metadata"],dict):
        controls.append("metadata")
    if isinstance(m.get("metadata"),dict) and m["metadata"].get("usc-review"):
        controls.append("previous unresolved controls")
    if "version" in controls and isinstance(m["version"],str) and re.fullmatch(r"[0-9]+(?:[.][0-9]+){1,3}",m["version"]) and isinstance(m.get("metadata",{}),dict) and "source-version" not in m.get("metadata",{}):
        controls.remove("version")
        header["metadata"]={**m.get("metadata",{}),"source-version":m["version"]}
    if controls:
        header.setdefault("metadata",{})["usc-review"]=", ".join(controls)
    changes=[]
    if "version" in m and "version" not in controls:
        changes.append(["source-version",1])
    for link in ("../CONNECTORS.md","../../CONNECTORS.md"):
        original=posixpath.normpath(posixpath.join(prefix,link))
        target="references/CONNECTORS.md"
        if ("]("+link+")" in body and original in files and not original.startswith("../")
                and not any(k.casefold()==target.casefold() for k in bundle)):
            bundle[target]=files[original]
            body=body.replace("]("+link+")","]("+target+")")
            changes.append(["bundled "+original,1])
    usage=r"(?m)^`{3}\n/"+re.escape(m["name"])+r" +\$ARGUMENTS\n`{3}$"
    body,count=re.subn(usage,"Use this skill with [user-provided arguments].",body)
    if count:
        changes.append(["slash usage",count])
        if body.count("@$1")==1 and not re.search(r"\$[02-9]|\$1[0-9]",body):
            body=body.replace("@$1","[user-provided arguments] (review the supplied reference only, without automatic file expansion)")
            changes.append(["explicit reference review",1])
    if "argument-hint" in m:
        check(isinstance(m["argument-hint"],str),"Invalid argument hint")
        body=body.rstrip()+"\n\nExpected arguments: "+m["argument-hint"]+"\n"
        changes.append(["argument-hint",1])
    for pattern,repl in [(r"\$(?:\{CLAUDE_SKILL_DIR\}|CLAUDE_SKILL_DIR\b)","[absolute directory of this SKILL.md]"),
                         (r"\$ARGUMENTS\[(\d+)\]|(?<![\w$])\$([0-9])(?!\w|\.\d)",lambda x:"[user argument at index "+(x[1] or x[2])+"]"),
                         (r"\$ARGUMENTS\b","[user-provided arguments]")]:
        # Preserve literal code samples, shell variables and spreadsheet formulas.
        parts=re.split(r"(```.*?```|~~~.*?~~~|`[^`\n]*`)",body,flags=re.S)
        count=0
        for j,part in enumerate(parts):
            if j%2 and not re.fullmatch(r"`\$(?:ARGUMENTS(?:\[\d+\])?|\d+|\{CLAUDE_SKILL_DIR\}|CLAUDE_SKILL_DIR)`",part):
                continue
            skipped=0
            def replace_token(match):
                nonlocal skipped
                if match[0].startswith("$") and match[0][1:].isdigit():
                    left=match.string[max(0,match.start()-45):match.start()]
                    if re.search(r"(?:price|cost|fee|pay|amount|revenue|budget|سعر|كلفة|مبلغ)\s*[:=]?\s*$",left,re.I):
                        skipped+=1
                        return match[0]
                return repl(match) if callable(repl) else repl
            parts[j],num=re.subn(pattern,replace_token,parts[j])
            count+=num-skipped
        body="".join(parts)
        if count: changes.append([pattern,count])
    if isinstance(m.get("metadata"),dict) and not controls:
        header.setdefault("metadata",m["metadata"])
    if not changes and set(m)==set(header) and not controls:
        return bundle,dict(source_digest=source_hash or digest(files),source_path=key,changes=[],original_keys=sorted(m),controls=[])
    bundle["SKILL.md"]=("---\n"+yaml.safe_dump(header,allow_unicode=True,sort_keys=False,width=2000)+"---\n"+body).encode()
    return bundle,dict(source_digest=source_hash or digest(files),source_path=key,changes=changes,
                       original_keys=sorted(m),controls=controls)


def repair(files):
    """Repair case mismatches and allow a Take One Chrome override."""
    import posixpath
    keys={k.casefold():k for k in files}
    updated=files.copy()
    for key,b in files.items():
        if key in ("scripts/frames.mjs","scripts/gate.mjs","scripts/export.mjs") and parse(files["SKILL.md"])[0]["name"]=="take-one":
            # Keep the original Chrome channel when the user has no override.
            before=b"chromium.launch({ channel: 'chrome',"
            after=b"chromium.launch({ ...(process.env.CHROME_BIN ? {executablePath: process.env.CHROME_BIN} : {channel: 'chrome'}),"
            updated[key]=b.replace(before,after)
        if not key.lower().endswith(".md"): continue
        parent=posixpath.dirname(key)
        def fix(match):
            href=match[1]
            path,sep,fragment=href.partition("#")
            norm=posixpath.normpath(posixpath.join(parent,path))
            target=keys.get(norm.casefold())
            if not target or norm==target or ":" in path or path.startswith("/"):
                return match[0]
            return "]("+posixpath.relpath(target,parent or ".")+sep+fragment+")"
        updated[key]=re.sub(r"\]\(([^)\s]+)\)",fix,b.decode("utf8")).encode()
    return updated


def install(files,root,approval):
    report=inspect(files)
    check(report["status"]=="review","Unresolved blockers or missing links")
    check(approval==report["sha256"],"Review this exact digest before installation")
    root=Path(root).expanduser()
    check(not root.is_symlink(),"Target root is linked")
    root.mkdir(parents=True,exist_ok=True)
    valid_path(report["name"])
    dest=root/report["name"]
    check(not dest.exists() and not dest.is_symlink(),"Already exists. Refusing overwrite")
    with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
        stage=Path(tmp)/"candidate"
        save(files,stage)
        check(digest(read_files(stage))==approval,"Staging failed")
        stage.rename(dest)
    return {"installed":str(dest),"sha256":approval}


def write_report(path, result):
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf8")


def pipeline(files, args):
    batch = args.cmd == "batch"
    paths = sorted(k for k in files if PurePosixPath(k).name == "SKILL.md")
    check(paths, "No SKILL.md found")
    entries = []
    names = {}
    for path in paths:
        try:
            name = parse(files[path])[0]["name"]
            names.setdefault(name, []).append(path)
            entries.append((path, name, None))
        except Exception as exc:
            entries.append((path, None, str(exc)))
    if not batch:
        if args.name:
            entries = [entry for entry in entries if entry[1] == args.name]
        check(len(entries)==1, "Select an exact --name or use batch")
    source_hash = digest(files)
    args.output.mkdir(parents=True, exist_ok=False)
    rows = []
    for number, (path, name, error) in enumerate(entries, 1):
        folder = args.output / f"{number:04d}-{name or 'invalid'}" if batch else args.output
        if batch:
            folder.mkdir()
        result = dict(source_path=path, source_digest=source_hash, name=name, status="blocked", score=0)
        try:
            check(not error, error)
            check(len(names[name])==1, "Duplicate skill name")
            bundle, details = adapt(files, exact=path, source_hash=source_hash)
            fixed,report,healing,pending = refine.heal(bundle,inspect,repair,args.memory)
            details["permissions"]=refine.permissions(parse(files[path])[0],details["controls"])
            details["healing"]=healing
            check(not any("Private or control path" in b or "possible embedded credential" in b
                          for b in report["blockers"]), "Remove private paths or secrets first")
            result = {**report, **details, "repaired":[k for k in fixed if fixed[k]!=bundle[k]]}
            result["test"] = smoke(fixed, report, save, read_files, digest, None)
            if not result["test"]["passed"]:
                result["status"] = "blocked"
                result["blockers"].append("Inspect failed test checks")
                result["score"] -= result["points"]["no_blockers"]
                result["points"]["no_blockers"] = 0
            save(fixed, folder / "candidate")
            if result["status"]=="review":
                for key,value in pending:
                    refine.remember(args.memory,key,value)
        except Exception as exc:
            result.update(status="blocked", error=str(exc), score=0)
        write_report(folder / "report.json", result)
        if not batch:
            return result
        rows.append(dict(path=path, name=name, score=result["score"], status=result["status"],
                         report=folder.name + "/report.json", error=result.get("error")))
    blocked = sum(row["status"]=="blocked" for row in rows)
    summary = dict(source_digest=source_hash, status="blocked" if blocked else "review",
                   total=len(rows), blocked=blocked, review=len(rows)-blocked, results=rows)
    write_report(args.output / "report.json", summary)
    return summary


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--version",action="version",version="usc 3.0.0")
    sub=ap.add_subparsers(dest="cmd",required=True)
    sub.add_parser("doctor")
    rollback=sub.add_parser("rollback")
    rollback.add_argument("name")
    rollback.add_argument("--current",required=True)
    rollback.add_argument("--root",default="~/.agents/skills")
    for op in ("runtime","optimize"):
        p=sub.add_parser(op)
        p.add_argument("source")
        if op=="runtime":
            p.add_argument("kind",choices=["pdf","captions","html"])
            p.add_argument("artifact",type=Path)
            p.add_argument("--count",type=int)
        else:
            p.add_argument("output",type=Path)
            p.add_argument("--encoding",choices=["cl100k_base","o200k_base"])
            p.add_argument("--defer",help="Exact optional level-two heading")
    for op in ("scan","convert","verify","install","repair","auto","batch","test","deps","update"):
        p=sub.add_parser(op)
        p.add_argument("source")
        if op in ("convert","auto","batch"):
            p.add_argument("output",type=Path)
            if op!="batch": p.add_argument("--name")
        if op in ("batch","auto"):
            p.add_argument("--memory",type=Path)
        if op=="repair": p.add_argument("output",type=Path)
        if op=="test":
            p.add_argument("--arg",action="append",default=[])
            p.add_argument("--expect",action="append",default=[])
        if op=="update": p.add_argument("--current",required=True)
        if op in ("install","update"):
            p.add_argument("--approve",required=True)
            p.add_argument("--root",default="~/.agents/skills")
    for op in ("plan","benchmark"):
        p=sub.add_parser(op)
        p.add_argument("suite",type=Path)
        p.add_argument("output",type=Path)
        p.add_argument("candidates",nargs="+",type=Path)
        if op=="plan":
            p.add_argument("--environment",required=True)
            p.add_argument("--repeats",type=int,default=1)
        else:
            p.add_argument("--runs",required=True,type=Path)
            p.add_argument("--priority",choices=("quality",)+benchmark.METRICS,default="quality")
            p.add_argument("--budget",type=float)
    p=sub.add_parser("catalog",help="Build an Arabic dashboard from alias=source snapshots")
    p.add_argument("output",type=Path)
    p.add_argument("sources",nargs="+")
    p.add_argument("--previous",type=Path)
    p=sub.add_parser("search")
    p.add_argument("snapshot",type=Path)
    p.add_argument("query")
    p.add_argument("--ready",action="store_true")
    p=sub.add_parser("fuse")
    p.add_argument("output",type=Path)
    p.add_argument("candidates",nargs="+",type=Path)
    p.add_argument("--name",required=True)
    p.add_argument("--description",required=True)
    p=sub.add_parser("export",help="Create a verified project archive without installing")
    p.add_argument("source",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--target",choices=sorted(portable.TARGETS),required=True)
    p.add_argument("--approve",required=True)
    p=sub.add_parser("studio",help="Build a standalone bilingual catalog manager")
    p.add_argument("snapshot",type=Path)
    p.add_argument("output",type=Path)
    a=ap.parse_args()
    if a.cmd=="export":
        return portable.export(a,sys.modules[__name__])
    if a.cmd=="studio":
        import studio
        return studio.build(a.snapshot,a.output)
    if a.cmd in ("catalog","search","fuse"):
        return getattr(catalog,a.cmd)(a,sys.modules[__name__])
    if a.cmd in ("plan","benchmark"):
        check(not any(a.output.resolve().is_relative_to(p.resolve()) for p in a.candidates),
              "Keep output outside candidates")
        return benchmark.run(a,read_files,inspect,write_report)
    if a.cmd=="doctor": return doctor()
    if a.cmd=="rollback":
        check(re.fullmatch(NAME,a.name) and len(a.name)<=64,"Invalid name")
        valid_path(a.name)
        return history.replace(a.root,a.name,a.current,None,read_files,digest,save,inspect,check)
    if a.cmd in ("install","verify","test","deps","update","runtime","optimize"):
        check(Path(a.source).is_dir(),"Expected a local candidate directory")
    files=read_files(a.source)
    if hasattr(a,"output"):
        check(not any(part.casefold() in (".agents",".codex",".claude","remote-skills") for part in a.output.resolve().parts),"Use isolated output")
        if not a.source.startswith("https://"):
            base=Path(a.source).resolve()
            if base.is_file(): base=base.parent
            check(not a.output.resolve().is_relative_to(base),"Output must be outside source")
    if a.cmd in ("auto","batch"):
        if a.memory:
            mem=a.memory.resolve()
            check(not any(p.casefold() in (".agents",".codex",".claude","remote-skills") for p in mem.parts),"Keep memory outside discovery")
            check(not mem.is_relative_to(a.output.resolve()) and not a.output.resolve().is_relative_to(mem),"Separate memory and output")
            if not a.source.startswith("https://"):
                check(not mem.is_relative_to(base) and not base.is_relative_to(mem),"Separate memory and source")
        return pipeline(files,a)
    if a.cmd=="runtime":
        return refine.runtime(inspect(files),a.artifact,a.kind,a.count)
    if a.cmd=="optimize":
        original=inspect(files)
        check(original["status"]=="review","Resolve blockers before optimization")
        candidate,metrics=refine.optimize(files,parse,a.encoding,a.defer)
        report=inspect(candidate)
        trial=smoke(candidate,report,save,read_files,digest,None)
        check(trial["passed"] and report["status"]=="review","Optimization failed checks")
        result=dict(report,optimization=metrics,test=trial,original_sha256=original["sha256"])
        a.output.mkdir(parents=True,exist_ok=False)
        save(candidate,a.output/"candidate")
        write_report(a.output/"report.json",result)
        return result
    if a.cmd=="test":
        result=inspect(files)
        result["test"]=smoke(files,result,save,read_files,digest,a.arg,a.expect)
        if not result["test"]["passed"]: result["status"]="blocked"
        return result
    if a.cmd=="deps":
        report=inspect(files)
        return dict(report["dependencies"],status=report["status"],blockers=report["blockers"],
                    manifests=report["manifests"])
    if a.cmd=="update":
        report=inspect(files)
        check(report["sha256"]==a.approve,"Review this exact digest before update")
        valid_path(report["name"])
        return history.replace(a.root,report["name"],a.current,files,read_files,digest,save,inspect,check)
    if a.cmd=="scan":
        return dict(sha256=digest(files),skills=sorted(k for k in files if PurePosixPath(k).name=="SKILL.md"),files=len(files))
    if a.cmd=="repair":
        check(Path(a.source).is_dir(),"Repair a local candidate")
        fixed=repair(files)
        result=inspect(fixed)
        check(not any(part in (".agents",".codex",".claude") for part in a.output.resolve().parts),"Use an isolated output")
        check(not any("Private or control path" in b or "possible embedded credential" in b for b in result["blockers"]),"Review input first")
        save(fixed,a.output)
        return {**result,"changed":[k for k in fixed if fixed[k]!=files[k]]}
    if a.cmd=="convert":
        bundle,details=adapt(files,a.name)
        details["permissions"]=refine.permissions(parse(files[details["source_path"]])[0],details["controls"])
        report={**inspect(bundle),**details}
        check(not any(part in (".agents",".codex",".claude") for part in a.output.resolve().parts),"Stage outside discovery paths")
        check(not any("Private or control path" in b or "possible embedded credential" in b for b in report["blockers"]),"Remove private paths or secrets first")
        a.output.mkdir(parents=True,exist_ok=False)
        save(bundle,a.output/"candidate")
        (a.output/"report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf8")
        return report
    if a.cmd=="verify": return inspect(files)
    return install(files,a.root,a.approve)


if __name__=="__main__":
    try:
        result=main()
        print(json.dumps(result,indent=2,ensure_ascii=False))
        if result.get("status")=="blocked": sys.exit(2)
    except Exception as exc:
        sys.exit("Stopped: "+str(exc))
