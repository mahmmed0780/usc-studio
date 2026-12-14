"""Reversible local updates. Backups stay outside the discovery directory."""
import os
import re
import tempfile
from pathlib import Path


def replace(root, name, current, incoming, read_files, digest, save, inspect, check):
    root = Path(root).expanduser()
    check(root.is_dir() and not root.is_symlink(), "Invalid installation root")
    root = root.resolve()
    dest = root / name
    check(dest.is_dir() and not dest.is_symlink(), "No local installation")
    vault = root.parent / (".usc-history-" + root.name)
    for path in (vault, vault / name):
        check(not path.is_symlink(), "Linked history directory")
        path.mkdir(mode=0o700, exist_ok=True)
    history = vault / name
    lock = history / "lock"
    lock.mkdir()
    try:
        original = read_files(dest)
        check(digest(original) == current, "Installed content changed")
        check(inspect(original)["name"] == name, "Installed name mismatch")
        if incoming is None:
            record = history / "previous"
            check(record.is_file() and not record.is_symlink(), "No previous release")
            token = record.read_text().strip()
            check(re.fullmatch(r"[0-9a-f]{64}-[a-z0-9_]+", token), "Invalid history")
            incoming = read_files(history / token)
            check(digest(incoming) == token[:64], "Backup changed")
        target = inspect(incoming)
        check(target["name"] == name and target["status"] == "review", "Invalid replacement")
        check(target["sha256"] != current, "Already current")
        with tempfile.TemporaryDirectory(dir=history) as temp:
            stage = Path(temp) / "stage"
            save(incoming, stage)
            check(digest(read_files(stage)) == target["sha256"], "Stage changed")
            old = history / (current + "-" + Path(temp).name)
            marker = Path(temp) / "previous"
            marker.write_text(old.name)
            check(digest(read_files(dest)) == current, "Concurrent edit")
            dest.rename(old)
            try:
                check(digest(read_files(old)) == current, "Backup changed")
                stage.rename(dest)
                check(digest(read_files(dest)) == target["sha256"], "Post-update check failed")
                os.replace(marker, history / "previous")
            except BaseException:
                if dest.exists():
                    dest.rename(history / ("failed-" + Path(temp).name))
                old.rename(dest)
                raise
            return dict(installed=str(dest), sha256=target["sha256"], previous=current,
                        backup=str(old))
    finally:
        lock.rmdir()
