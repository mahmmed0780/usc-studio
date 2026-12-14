"""Package a reviewed project skill without activating it."""
import io
import tarfile
from pathlib import Path

TARGETS={"codex":".agents/skills","claude":".claude/skills","copilot":".github/skills"}


def export(args,api):
    api.check(args.source.is_dir(),"Use a reviewed local candidate")
    api.catalog.check_location(args.output,args.source,api)
    files=api.read_files(args.source)
    meta,_=api.parse(files["SKILL.md"])
    report=api.inspect(files)
    api.check(report["status"]=="review","Resolve blockers before exporting")
    api.check(args.approve==report["sha256"],"Review this exact digest before export")
    api.check(not set(meta)-{"name","description","license","metadata","compatibility"},
              "Review platform-specific settings before export")
    api.check(not any(p.lower().startswith("agents/") for p in files) or args.target=="codex",
              "Manually adapt agent settings for the selected host")
    name=report["name"]
    api.valid_path(name)
    api.check(args.target!="claude" or name!="synced","Reserved Claude skill name")
    root=TARGETS[args.target]+"/"+name+"/"
    api.check(not args.output.exists(),"Use a new output directory")
    buffer=io.BytesIO()
    with tarfile.open(fileobj=buffer,mode="w:gz") as tar:
        for path,data in sorted(files.items()):
            member=tarfile.TarInfo(root+path)
            member.mode=0o644
            member.size=len(data)
            tar.addfile(member,io.BytesIO(data))
    data=buffer.getvalue()
    with tarfile.open(fileobj=io.BytesIO(data),mode="r:gz") as tar:
        copied={m.name[len(root):]:tar.extractfile(m).read() for m in tar
                if m.isfile() and m.name.startswith(root)}
    api.check(api.digest(copied)==report["sha256"],"Package validation failed")
    filename=name+"-"+args.target+".tar.gz"
    args.output.mkdir(parents=True,exist_ok=False)
    with (args.output/filename).open("xb") as handle:
        handle.write(data)
    result=dict(name=name,target=args.target,project_path=root,archive=filename,
                content_sha256=report["sha256"],archive_sha256=api.catalog.fingerprint(data),
                file_count=len(files),installed=False,host_execution_verified=False)
    api.write_report(args.output/"export.json",result)
    return result
