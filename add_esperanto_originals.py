#!/usr/bin/env python3
"""Integrate newly located original AudioBoom recordings, preserving prior reports."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile

from audio_index import write_json

CANDIDATE = "candidate_listen_required"
# Original posts verified through the AudioBoom catalog for reader keneto (76504).
SOURCES = {
    "audebla_biblio_2_el_5/09-1a-samuel/09-1a-samuel-10-14-16.mp3": (592848, 14, 16),
    "audebla_biblio_2_el_5/09-1a-samuel/09-1a-samuel-10-17-24.mp3": (592850, 17, 24),
    "audebla_biblio_2_el_5/09-1a-samuel/09-1a-samuel-10-25-27.mp3": (592851, 25, 27),
}


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def safe(root, rel):
    path = root / rel
    if Path(rel).is_absolute() or not path.resolve().is_relative_to(root) or path.is_symlink():
        raise ValueError(f"Invalid path: {path}")
    return path


def install(src, dest, digest):
    """Never replace a pre-existing recording, including on an interrupted retry."""
    if dest.exists():
        if not dest.is_file() or sha(dest) != digest:
            raise ValueError(f"Refusing to overwrite {dest}")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        shutil.copy2(src, tmp)
        if sha(tmp) != digest:
            raise ValueError(f"Copy checksum mismatch: {src}")
        # Hard-link a complete temporary copy into place, failing if a file appeared.
        dest.hardlink_to(tmp)
    finally:
        tmp.unlink(missing_ok=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("audio_dir", type=Path)
    p.add_argument("review_dir", type=Path)
    p.add_argument("--new-audio", required=True, type=Path)
    p.add_argument("--new-review", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--text", type=Path, default=Path(__file__).resolve().parent / "inputs/epo_vpl.txt")
    a = p.parse_args()
    root, prior, staged, batch, out = (x.resolve() for x in (
        a.audio_dir, a.review_dir, a.new_audio, a.new_review, a.output))
    dirs = root, prior, staged, batch, out
    if out.exists() or not all(x.is_dir() for x in dirs[:-1]) or any(
        x.is_relative_to(y) or y.is_relative_to(x)
        for i, x in enumerate(dirs) for y in dirs[i+1:]
    ):
        p.error("Use separate existing input directories and a new output directory")
    summary, new = (read(x / "review-summary.json") for x in (prior, batch))
    if any(s.get("mode") != "all" for s in (summary, new)) or new["errors"] or new["rejected"] or new["unresolved"] or new["overlapping_refs"]:
        raise ValueError("Expected complete, clean new batch")
    corpus = {f"{book} {cv}" for book, cv, _ in (
        ln.split(" ", 2) for ln in a.text.read_text(encoding="utf-8-sig").splitlines())}
    text_hash = sha(a.text)
    coverage, mapped = Counter(), set()
    old_paths = set()
    for row in summary["clips"]:
        report = read(safe(prior, row["report"]))
        if (report["identity"]["text_sha256"], report["identity"]["source"]) != (text_hash, row["source"]):
            raise ValueError(f"Stale previous report: {row['source']}")
        old_paths.add(row["source"])
        for v in report["verses"]:
            ref = v["ref"]
            mapped.add(ref)
            if v["status"] == CANDIDATE:
                coverage[ref] += 1
    before = set(coverage) - set(summary["overlapping_refs"])
    if len(before) != summary["candidates"] or corpus - before != set(summary["missing_candidate_refs"]):
        raise ValueError("Inconsistent prior coverage")
    new_rows = {r["source"]: r for r in new["clips"]}
    if set(new_rows) != set(SOURCES) or old_paths & set(new_rows):
        raise ValueError("Unexpected or already mapped source paths")
    tasks = []
    added = set()
    for rel, (post_id, first, last) in SOURCES.items():
        src, dest = safe(staged, rel), safe(root, rel)
        digest = sha(src)
        if dest.exists() and sha(dest) != digest:
            raise ValueError(f"Conflicting destination: {dest}")
        row = new_rows[rel]
        report = read(safe(batch, row["report"]))
        ident = report["identity"]
        if (ident["source"], ident["audio_sha256"], ident["text_sha256"]) != (rel, digest, text_hash):
            raise ValueError(f"Alignment checksum mismatch: {rel}")
        expected = [f"1SA 10:{i}" for i in range(first, last + 1)]
        if [v["ref"] for v in report["verses"]] != expected or not report["complete_candidate"]:
            raise ValueError(f"Incomplete or unexpected references: {rel}")
        if set(expected) & (mapped | added) or not set(expected) <= corpus - before:
            raise ValueError(f"References not previously unmapped: {rel}")
        previous = 0
        for v in report["verses"]:
            start, end = v["start"], v["end"]
            if v["status"] != CANDIDATE or not all(
                isinstance(t, (int, float)) and math.isfinite(t) for t in (start, end)
            ) or not previous <= start < end <= report["duration_seconds"]:
                raise ValueError(f"Invalid candidate interval: {v['ref']}")
            previous = end
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i",
                        str(src), "-map", "0:a:0", "-f", "null", "-"], check=True)
        slug = Path(rel).stem
        report["source_recovery"] = {
            "post_id": post_id, "reader": "keneto", "reader_id": 76504,
            "original_url": f"https://audioboom.com/posts/{post_id}-{slug}.mp3",
            "audio_sha256": digest, "requires_listening_review": True,
        }
        tasks.append((src, dest, digest, row, report))
        added.update(expected)
        coverage.update(expected)
    after = set(coverage) - set(summary["overlapping_refs"])
    if after - before != added or len(added) != 14:
        raise ValueError("Expected fourteen additional unique references")
    updated = dict(summary, clips=summary["clips"] + [t[3] for t in tasks],
                   candidates=len(after), candidate_occurrences=sum(coverage.values()),
                   missing_candidate_refs=sorted(corpus - after),
                   completed=summary["completed"] + len(tasks), files=summary["files"] + len(tasks),
                   recovered_original_recordings=summary.get("recovered_original_recordings", []) +
                   [t[4]["source_recovery"] for t in tasks])
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as td:
        temp = Path(td) / "merged"
        shutil.copytree(prior, temp)
        for src, dest, digest, row, report in tasks:
            target = safe(temp, row["report"])
            if target.exists():
                raise ValueError(f"Conflicting report: {target}")
            write_json(target, report)
        write_json(temp / "review-summary.json", updated)
        for src, dest, digest, row, report in tasks:
            install(src, dest, digest)
            print("Added original recording:", row["source"], flush=True)
        temp.rename(out)
    print(f"{len(after)}/{len(corpus)} unique candidates; {len(added)} added. "
          "Prior reports and original intervals unchanged. All results provisional.")


if __name__ == "__main__":
    main()
