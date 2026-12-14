"""Offline checks. Never import a candidate or invoke its package manager."""
import json
import tempfile
from pathlib import Path, PurePosixPath
from importlib.metadata import version, PackageNotFoundError
from packaging.requirements import Requirement, InvalidRequirement


def dependencies(manifests, hints):
    items = []
    for path, data in manifests.items():
        name = PurePosixPath(path).name
        if name == "requirements.txt":
            for spec, _ in data:
                try:
                    req = Requirement(spec)
                    if req.url or req.extras or req.marker:
                        raise InvalidRequirement()
                    installed = version(req.name)
                    state = "ok" if req.specifier.contains(installed, prereleases=True) else "mismatch"
                except PackageNotFoundError:
                    installed, state = None, "missing"
                except (InvalidRequirement, ValueError):
                    installed, state = None, "review"
                items.append(dict(path=path, requirement=spec, installed=installed, state=state))
        elif name == "package.json":
            for group in ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies", "engines"):
                for package, spec in data.get(group, {}).items():
                    items.append(dict(path=path, group=group, requirement=package, constraint=spec,
                                      state="review"))
    return dict(items=items, unavailable_tools=sorted(k for k,v in hints.items() if not v),
                recommendations=sorted({
                    "Review Python requirements and install approved versions in a private virtual environment."
                    if x["path"].endswith("requirements.txt") else
                    "Check Node versions and lockfile in isolation. Review lifecycle scripts before installation."
                    for x in items if x["state"] != "ok"
                } | ({"Confirm missing tools are required and provision them from trusted sources."}
                     if not all(hints.values()) else set())))


def assess(report):
    deps = dependencies(report["manifests"], report["runtime_hints"])
    points = {
        "metadata": 20,
        "no_blockers": 30 if not report["blockers"] else 0,
        "links": 20 if not report["missing_links"] else 0,
        "dependencies": 15 if all(i["state"] == "ok" for i in deps["items"]) else 0,
        "tools": 5 if not deps["unavailable_tools"] else 0,
        "no_review_flags": 10 if not report["review"] else 0,
    }
    return dict(report, dependencies=deps, score=sum(points.values()), points=points,
                scope="Static compatibility only. Review required even at 100.")


def smoke(files, report, save, read_files, digest, arguments, expected=()):
    # This test exercises a complete local copy and prompt rendering without running imported code.
    import re
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "copy"
        save(files, root)
        restored = read_files(root)
        checks = {"round_trip": digest(restored) == report["sha256"],
                  "links": not report["missing_links"], "controls_and_syntax": not report["blockers"]}
        for key, data in restored.items():
            if key.endswith(".json"):
                try:
                    json.loads(data)
                    checks[key] = True
                except (ValueError, UnicodeError):
                    checks[key] = False
            if key.endswith(".py"):
                try:
                    compile(data.decode("utf-8-sig"), key, "exec", dont_inherit=True)
                    checks[key] = True
                except (SyntaxError, ValueError, UnicodeError):
                    checks[key] = False
        prompt = restored["SKILL.md"].decode("utf-8-sig")
        def substitute(match):
            if match[1] is None:
                if "user-provided" in match[0]:
                    if arguments is not None:
                        checks["arguments"] = bool(arguments)
                    return " ".join(arguments if arguments is not None else ["sample"])
                return str(root)
            index = int(match[1])
            if arguments is None:
                return "sample-" + match[1]
            checks["argument_" + match[1]] = index < len(arguments)
            return arguments[index] if index < len(arguments) else match[0]
        rendered = re.sub(r"\[(?:user-provided arguments|absolute directory of this SKILL\.md|user argument at index (\d+))\]", substitute, prompt)
        body = re.split(r"(?m)^---[ \t]*\r?$", rendered, maxsplit=2)[-1]
        for index, phrase in enumerate(expected):
            checks["expected_" + str(index)] = phrase in body
        result = dict(checks=checks, passed=all(checks.values()), imported_code_executed=False)
        if arguments:
            result["preview"] = body[:2000]
        return result
