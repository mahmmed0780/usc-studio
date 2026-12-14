#!/usr/bin/env python3
"""Inspect a skill and prepare an inert draft for review."""
import sys, re, json, hashlib, io, zipfile, stat, os
from pathlib import Path, PurePosixPath
from urllib.request import urlopen
from urllib.parse import urlsplit, unquote, quote


def source(arg):
    if not arg.startswith("https://"):
        if Path(arg).is_symlink():
            raise ValueError("Source link rejected")
        root = Path(arg).resolve(strict=True)
        if root.is_file() and root.name == "SKILL.md":
            root = root.parent
        if not root.is_dir():
            raise ValueError("Expected directory or SKILL.md")
        for folder, dirs, files in os.walk(root):
            dirs[:] = [x for x in dirs if x not in (".git", "node_modules", ".venv")]
            for name in dirs + files:
                p = Path(folder) / name
                if p.is_symlink():
                    raise ValueError("Link rejected: " + str(p))
                if p.is_file():
                    yield p.relative_to(root).as_posix(), p.stat().st_size, p.read_bytes
        return
    u = urlsplit(arg)
    parts = unquote(u.path).strip("/").split("/")
    if (
        u.netloc != "github.com"
        or u.query
        or u.fragment
        or len(parts) < 2
        or any(x in ("", ".", "..") or not re.fullmatch(r"[\w. -]+", x) for x in parts)
    ):
        raise ValueError("Expected a GitHub HTTPS URL")
    owner, repo, *tail = parts
    if not all(re.fullmatch(r"[A-Za-z0-9_.-]+", x) for x in (owner, repo)):
        raise ValueError("Invalid owner or repository")
    ref = "HEAD"
    if tail:
        if len(tail) < 2 or tail[0] not in ("tree", "blob"):
            raise ValueError("Unsupported URL")
        ref = tail[1]
        tail = tail[2:]
        if tail[-1:] == ["SKILL.md"]:
            tail.pop()
    url = f'https://codeload.github.com/{owner}/{repo.removesuffix(".git")}/zip/{quote(ref)}'
    with urlopen(url, timeout=25) as r:
        data = r.read(32000001)
    if len(data) > 32000000:
        raise ValueError("Use a smaller local snapshot")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for item in z.infolist():
            if item.is_dir():
                continue
            path = item.filename.split("/")[1:]
            if path[: len(tail)] != tail:
                continue
            if stat.S_ISLNK(item.external_attr >> 16):
                raise ValueError("Archive link rejected")
            yield "/".join(path[len(tail) :]), item.file_size, lambda item=item: z.read(
                item
            )


def convert(args):
    files = {}
    size = 0
    for key, n, read in source(args[1]):
        size += n
        if size > 64000000 or n > 8000000 or len(files) >= 5000:
            raise ValueError("Limit exceeded. Narrow selection.")
        if (
            not key
            or key.startswith("/")
            or ".." in key.split("/")
            or "\\" in key
            or key in files
        ):
            raise ValueError("Invalid path")
        files[key] = read()
    if not files:
        raise ValueError("No files found")
    pattern = re.compile(
        r"\$ARGUMENTS|CLAUDE_\w+|\.claude/|!\x60|allowed-tools:|hooks:|context: fork|mcp__\w+|curl |wget |sudo |eval\(|process\.env|API_KEY|ffmpeg|python3?|npm |npx |node |pip ",
        re.I,
    )
    hits = {}
    candidates = []
    for k, b in files.items():
        if PurePosixPath(k).name == "SKILL.md":
            candidates.append(k)
        if b"\0" in b[:2048]:
            hits[k] = ["binary"]
        else:
            found = sorted(set(pattern.findall(b.decode("utf8", "replace"))))
            if found:
                hits[k] = found
    digest = hashlib.sha256()
    for k in sorted(files):
        digest.update(k.encode() + b"\0" + hashlib.sha256(files[k]).digest())
    report = dict(
        skills=candidates, review=hits, files=sorted(files), sha256=digest.hexdigest()
    )
    if args[0] == "scan":
        print(json.dumps(report))
        return
    try:
        import yaml
    except ImportError:
        raise ValueError(
            "Draft requires PyYAML. Use an isolated Python environment with PyYAML."
        )
    selected = []
    for k in candidates:
        if len(files[k]) > 512000:
            raise ValueError("Oversized skill definition")
        raw = files[k].decode("utf-8-sig").replace("\r\n", "\n")
        m = re.match(r"---\n(.*?)\n---[ \t]*\n(.*)", raw, re.S)
        if not m:
            continue
        meta = yaml.safe_load(m[1])
        if not isinstance(meta, dict):
            continue
        name = meta.get("name") or PurePosixPath(k).parent.name
        if len(args) == 4 and name != args[3]:
            continue
        selected.append((name, k, meta, m[2]))
    if len(selected) != 1:
        raise ValueError("Select one exact name or inspect nonstandard metadata")
    name, k, meta, body = selected[0]
    desc = meta.get("description")
    if (
        not isinstance(name, str)
        or not re.fullmatch("[a-z0-9]+(-[a-z0-9]+)*", name)
        or len(name) > 64
        or not isinstance(desc, str)
        or not desc.strip()
        or not body.strip()
    ):
        raise ValueError("Review name, description and body")
    out = Path(args[2])
    out.mkdir(exist_ok=False)
    report.update(
        selected=k,
        metadata_to_review=sorted(
            str(x) for x in meta if x not in ("name", "description")
        ),
    )
    report["resources_to_review"] = [
        x
        for x in sorted(files)
        if x != k and PurePosixPath(k).parent in PurePosixPath(x).parents
    ]
    draft = (
        "---\nname: "
        + json.dumps(name)
        + "\ndescription: "
        + json.dumps(desc, ensure_ascii=False)
        + "\n---\n"
        + body.replace(
            "${CLAUDE_SKILL_DIR}", "[directory containing SKILL.md]"
        ).replace("$ARGUMENTS", "[user-provided arguments]")
    )
    (out / "draft.txt").write_text(draft, encoding="utf8")
    (out / "inventory.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf8"
    )
    print("Review required. No source code executed or installed.")


if __name__ == "__main__":
    a = sys.argv[1:]
    try:
        if (len(a) == 2 and a[0] == "scan") or (len(a) in (3, 4) and a[0] == "draft"):
            convert(a)
        else:
            sys.exit("scan SOURCE | draft SOURCE NEW_DIRECTORY [NAME]")
    except Exception as e:
        sys.exit("Stopped: " + str(e))
