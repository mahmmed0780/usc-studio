"""Bounded repairs and conservative text compaction, without executing candidate code."""
import hashlib
import json
import os
import posixpath
import re
import tempfile
from pathlib import Path
from urllib.parse import quote


def permissions(meta, controls):
    actions = {
        "allowed-tools": "Require an enforceable tool allowlist. Prompt guidance alone is insufficient.",
        "disallowed-tools": "Require an enforced deny list.",
        "user-invocable": "Retain the direct invocation restriction. Implicit invocation is a separate setting.",
        "disable-model-invocation": "Check host support for disabling implicit invocation.",
        "hooks": "Review trigger, authority and side effects. Do not run the hook.",
        "agent": "Check delegation limits and availability.",
        "context": "Check isolation and context-sharing requirements."
    }
    return [dict(control=k, decision="blocked", guidance=actions.get(k,"Review source and host semantics."),
                 source_value=meta[k] if type(meta.get(k)) is bool else None)
            for k in controls]


def signature(*parts):
    return hashlib.sha256(json.dumps(parts,sort_keys=True).encode()).hexdigest()


def remember(folder, key, value=None):
    if not folder:
        return None
    slot=folder/(key+".json")
    if slot.is_symlink() or folder.is_symlink():
        raise ValueError("Linked memory location")
    if value is None:
        if not slot.is_file() or slot.stat().st_size>1024:
            return None
        try:
            entry=json.loads(slot.read_text())
            return entry.get("target") if isinstance(entry,dict) else None
        except (ValueError,OSError):
            return None
    folder.mkdir(parents=True,exist_ok=True,mode=0o700)
    with tempfile.NamedTemporaryFile("w",dir=folder,delete=False) as tmp:
        json.dump({"target":value},tmp)
    os.replace(tmp.name,slot)


def heal(files, inspect, repair, memory=None):
    before=inspect(files)
    candidate=repair(files)
    pending=[]
    reused=0
    # Resolve a moved document only inside an existing bundle. Never fetch or invent it.
    initial=before if candidate==files else inspect(candidate)
    for item in sorted(set(initial["missing_links"])):
        if " -> " not in item:
            continue
        owner,ref=item.split(" -> ",1)
        if (owner not in candidate or not owner.lower().endswith(".md")
                or not re.fullmatch(r"[A-Za-z0-9_./-]+[.]md",ref,re.I)
                or ref.startswith("/") or ".." in ref.split("/")):
            continue
        leaf=posixpath.basename(ref).casefold()
        options=[p for p in candidate if p.casefold().startswith("references/")
                 and posixpath.basename(p).casefold()==leaf and p!=owner]
        key=signature("link-v1",before["name"],owner,ref)
        known=remember(memory,key)
        matches=[p for p in options if signature(p,hashlib.sha256(candidate[p]).hexdigest())==known]
        if len(matches)==1:
            target=matches[0]
        elif len(options)==1:
            target=options[0]
        else:
            continue
        dest=quote(posixpath.relpath(target,posixpath.dirname(owner) or "."),safe="/._-")
        old=candidate[owner]
        new=re.sub(rb"\]\("+re.escape(ref.encode())+rb"(?=[#)])", b"]("+dest.encode(),old)
        if old!=new:
            candidate[owner]=new
            reused+=int(bool(matches))
            pending.append((key,signature(target,hashlib.sha256(candidate[target]).hexdigest())))
    after=inspect(candidate) if pending else initial
    regressed=(set(after["blockers"])-set(before["blockers"]) or
               set(after["missing_links"])-set(before["missing_links"]))
    if regressed:
        candidate,after,pending,reused=files,before,[],0
    return candidate,after,dict(missing_before=len(before["missing_links"]),
                                missing_after=len(after["missing_links"]),reused=reused,
                                reverted=bool(regressed)),pending


def count_tokens(text,encoder):
    if not encoder:
        return None
    return len(encoder.encode_ordinary(text))


def parse_without_space(value):
    return re.findall(r"\S+",value)


def optimize(files,parse,encoding=None,defer=None):
    # Only load a pre-cached tokenizer. Never initiate a vocabulary download.
    encoder=None
    if encoding:
        import tiktoken
        cache=Path(os.environ.get("TIKTOKEN_CACHE_DIR",str(Path(tempfile.gettempdir())/"data-gym-cache")))
        url="https://openaipublic.blob.core.windows.net/encodings/"+encoding+".tiktoken"
        if not (cache/hashlib.sha1(url.encode()).hexdigest()).is_file():
            raise ValueError("Provide a trusted local tokenizer cache")
        import tiktoken.load
        from unittest.mock import patch
        with patch.object(tiktoken.load,"read_file",side_effect=ValueError("No network vocabulary loads")):
            encoder=tiktoken.get_encoding(encoding)
    raw=files["SKILL.md"].decode("utf-8-sig")
    meta,body=parse(files["SKILL.md"])
    header=raw.replace("\r\n","\n")[:-len(body)]
    lines=[]
    fence=None
    blank=False
    for line in body.split("\n"):
        mark=re.match(r"^ {0,3}(`{3,}|~{3,})",line)
        if fence:
            lines.append(line)
            if re.fullmatch(r" {0,3}"+re.escape(fence[0])+"{"+str(len(fence))+",} *",line):
                fence=None
            blank=False
            continue
        if mark:
            fence=mark[1]
        if not line.strip() and blank:
            continue
        blank=not line.strip()
        lines.append(line if line.strip() else "")
    compact=header+"\n".join(lines)
    # Preserve original line endings and BOM where no shortening is possible.
    if len(compact)>=len(raw) or re.search(r"(?m)^(?:    |\t|<pre\b|<textarea\b)",body,re.I):
        compact=raw
    if parse_without_space(raw)!=parse_without_space(compact):
        raise ValueError("Content changed")
    extra={}
    if defer:
        if not re.fullmatch(r"[\w -]{1,80}",defer) or not re.search(r"(?i)examples?|reference|samples?|أمثلة",defer):
            raise ValueError("Only optional example or reference headings are supported")
        headings=[]
        fence=None
        offset=0
        for line in compact.splitlines(keepends=True):
            marker=re.match(r"^ {0,3}(`{3,}|~{3,})",line)
            if fence:
                if re.fullmatch(re.escape(fence[0])+"{"+str(len(fence))+",}",line.strip()):
                    fence=None
            elif marker:
                fence=marker[1]
            elif re.match(r"^#{1,2} ",line):
                headings.append((line.strip(),offset))
            offset+=len(line)
        found=[i for i,(title,_) in enumerate(headings) if title=="## "+defer]
        if len(found)!=1 or fence:
            raise ValueError("Missing or ambiguous heading")
        idx=found[0]
        start=headings[idx][1]
        end=headings[idx+1][1] if idx+1<len(headings) else len(compact)
        chunk=compact[start:end]
        dest="usc-examples.md"
        if any(k.casefold()==dest for k in files) or re.search(
                r"(?i)\b(must|never|required|mandatory|always|permission|security|restriction|warning|license)\b|يجب|يحظر|ممنوع|تحذير|إلزامي",chunk):
            raise ValueError("Review constraints or filename collision")
        replacement="## "+defer+"\n\nRead ["+defer+"]("+dest+") when needed for this task.\n\n"
        compact=compact[:start]+replacement+compact[end:]
        extra[dest]=chunk.encode()
        if len(compact)>=len(raw):
            raise ValueError("No initial context reduction")
    first=count_tokens(raw,encoder)
    last=count_tokens(compact,encoder)
    if encoder and last>=first:
        compact,last,extra=raw,first,{}
    out={**files,**extra}
    if compact!=raw:
        out["SKILL.md"]=compact.encode()
    if parse(out["SKILL.md"])[0]!=meta:
        raise ValueError("Content changed")
    return out,dict(chars_before=len(raw),chars_after=len(compact),encoding=encoding,
                    tokens_before=first,tokens_after=last,deferred=list(extra),scope="Initial SKILL.md only")


def runtime(report, path, kind, count):
    import subprocess
    import sys
    import time
    if report["status"]!="review":
        raise ValueError("Resolve candidate restrictions first")
    if not path.is_file() or path.is_symlink() or path.stat().st_size>16_000_000:
        raise ValueError("Expected a local regular artifact up to 16 MB")
    data=path.read_bytes()
    start=time.monotonic()
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp)/"input").write_bytes(data)
        cmd=[sys.executable,"-I","-B",str(Path(__file__).resolve().with_name("probe.py")),
             kind,str(count) if count is not None else "-"]
        try:
            run=subprocess.run(cmd,cwd=tmp,env={"HOME":tmp,"TMPDIR":tmp},stdin=subprocess.DEVNULL,
                               capture_output=True,timeout=8)
            result=json.loads(run.stdout) if run.returncode==0 else dict(passed=False,error="Worker stopped")
        except subprocess.TimeoutExpired:
            result=dict(passed=False,error="Timeout")
    return dict(result,status="review" if result["passed"] else "blocked",kind=kind,
                candidate_sha256=report["sha256"],artifact_sha256=hashlib.sha256(data).hexdigest(),
                check_ms=round((time.monotonic()-start)*1000,2),imported_code_executed=False)
