#!/usr/bin/env python3
"""Restore exactly two original AudioBoom clips and merge their provisional reports."""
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

# Original URLs were found in the HTML documents shipped inside the source ZIPs.
REPAIRS = (
    ("audebla_biblio_2_el_5/08-rut/08-rut-02-15-19.mp3",
     "502651-08-rut-02-15-19", "RUT 2", 15, 19, "Hanjo"),
    ("audebla_biblio_3_el_5/15-ezra/15-ezra-06-13-18.mp3",
     "894931-15-ezra-06-13-18", "EZR 6", 13, 18, "keneto"),
)
CANDIDATE = "candidate_listen_required"

def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def safe(root, rel):
    p = root / rel
    if not p.resolve().is_relative_to(root) or p.is_symlink():
        raise ValueError(f"Unsafe path: {p}")
    return p

def read(p):
    return json.loads(p.read_text(encoding="utf-8"))

def is_original_html(path, clip_id):
    if not path.is_file() or path.stat().st_size > 2_000_000:
        return False
    data = path.read_bytes().lower()
    return b"<html" in data and (f"/boos/{clip_id}".encode() in data)

def atomic_copy(src, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        shutil.copy2(src, tmp)
        tmp.replace(dest)
    finally:
        tmp.unlink(missing_ok=True)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("audio_dir", type=Path)
    p.add_argument("review_dir", type=Path)
    p.add_argument("--repaired-audio", type=Path, required=True)
    p.add_argument("--repaired-review", type=Path, required=True)
    p.add_argument("--backup-dir", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--text", type=Path,
                   default=Path(__file__).resolve().parent / "inputs/epo_vpl.txt")
    a = p.parse_args()
    root, review, staged, pilot, backup, out = (
        x.resolve() for x in (a.audio_dir, a.review_dir, a.repaired_audio,
                              a.repaired_review, a.backup_dir, a.output))
    dirs = (root, review, staged, pilot, backup, out)
    if any(x.is_relative_to(y) or y.is_relative_to(x)
           for i, x in enumerate(dirs) for y in dirs[i+1:]):
        p.error("All six directories must be separate")
    if not all(x.is_dir() for x in dirs[:4]) or out.exists():
        p.error("Input directories must exist; choose a new output directory")
    summary = read(review / "review-summary.json")
    repairs = read(pilot / "review-summary.json")
    if summary["mode"] != "all" or repairs["mode"] != "all":
        p.error("Both reports must be complete batch summaries")
    text_hash = sha(a.text)
    corpus = {f"{b} {cv}" for b, cv, _ in
              (line.split(" ", 2) for line in a.text.read_text(encoding="utf-8-sig").splitlines())}
    if summary["corpus_references"] != len(corpus):
        raise ValueError("Corpus count changed")
    old_rows = {r["source"]: r for r in summary["clips"]}
    old_errors = {r["source"]: r for r in summary["errors"]}
    new_rows = {r["source"]: r for r in repairs["clips"]}
    tasks = []
    for rel, clip_id, chapter, first, last, reader in REPAIRS:
        name = Path(rel).name
        src, dest, saved = safe(staged, name), safe(root, rel), safe(backup, rel + ".html")
        if rel in old_rows or rel not in old_errors:
            raise ValueError(f"Not an original failed-source entry: {rel}")
        report_path = safe(pilot, new_rows[name]["report"])
        report = read(report_path)
        ident = report["identity"]
        digest = sha(src)
        if (ident["source"], ident["audio_sha256"], ident["text_sha256"]) != (name, digest, text_hash):
            raise ValueError(f"Stale repair report: {name}")
        expected = [f"{chapter}:{n}" for n in range(first, last+1)]
        if [v["ref"] for v in report["verses"]] != expected or not set(expected) <= corpus:
            raise ValueError(f"Unexpected verse references: {name}")
        if set(expected) & set(summary["overlapping_refs"]):
            raise ValueError(f"Repair introduces an overlap: {name}")
        prev = 0
        for v in report["verses"]:
            start, end = v["start"], v["end"]
            if (v["status"] != CANDIDATE or not isinstance(start, (int,float))
                or not isinstance(end, (int,float)) or not math.isfinite(start)
                or not math.isfinite(end) or not prev <= start < end <= report["duration_seconds"]):
                raise ValueError(f"Unresolved/invalid repair interval: {v['ref']}")
            prev = end
        if not report["complete_candidate"]:
            raise ValueError(f"Incomplete repair: {name}")
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i",
                        str(src), "-map", "0:a:0", "-f", "null", "-"], check=True)
        if not dest.is_file():
            raise ValueError(f"Missing archived source: {rel}")
        if is_original_html(dest, clip_id):
            if saved.exists() and sha(saved) != sha(dest):
                raise ValueError(f"Different backup already exists: {saved}")
            html = dest
        elif sha(dest) == digest and is_original_html(saved, clip_id):
            html = saved  # Safe retry after a previous interrupted restoration.
        else:
            raise ValueError(f"Refusing to replace unexpected file: {dest}")
        report["identity"] = dict(ident, source=rel)
        report["source_repair"] = dict(
            original_url=f"https://audioboo.fm/boos/{clip_id}.mp3",
            restored_url=f"https://audioboom.com/posts/{clip_id}.mp3",
            original_html_sha256=sha(html), restored_audio_sha256=digest,
            prior_repair_report_sha256=sha(report_path), reader=reader,
            prior_error=old_errors[rel])
        report_rel = "clips/" + rel + ".json"
        tasks.append((src, dest, saved, report, dict(source=rel, report=report_rel,
                                                   complete_candidate=True)))

    # Preserve every previous candidate exactly; recompute current coverage.
    coverage, occurrences = Counter(), Counter()
    records, unresolved = [], []
    def count(row, report):
        if (report["identity"]["source"] != row["source"]
                or report["identity"]["text_sha256"] != text_hash):
            raise ValueError(f"Stale prior report: {row['report']}")
        for v in report["verses"]:
            if v["ref"] not in corpus:
                raise ValueError(f"Unknown reference: {v['ref']}")
            occurrences[v["ref"]] += 1
            if v["status"] == CANDIDATE:
                coverage[v["ref"]] += 1
            else:
                unresolved.append(dict(source=row["source"], ref=v["ref"],
                                       reasons=v.get("anchored_failure", {}).get("why", v["reasons"])))
        records.append(row)
    for row in summary["clips"]:
        count(row, read(safe(review, row["report"])))
    for _, _, _, report, row in tasks:
        count(row, report)
    overlaps = set(summary["overlapping_refs"])
    if any(n > 1 and ref not in overlaps for ref, n in occurrences.items()):
        raise ValueError("Unexpected new overlapping references")
    unique = set(coverage) - overlaps
    if len(unique) != summary["candidates"] + 11:
        raise ValueError("Expected exactly eleven additional candidate references")
    restored = {r["source"] for *_, r in tasks}
    errors = [r for r in summary["errors"] if r["source"] not in restored]
    reasons = Counter()
    for item in unresolved:
        why = item["reasons"]
        reasons.update(why if isinstance(why, list) else [why])
    updated = dict(summary, clips=records, candidates=len(unique),
                   candidate_occurrences=sum(coverage.values()),
                   missing_candidate_refs=sorted(corpus-unique),
                   completed=len(records), files=len(records)+len(errors),
                   errors=errors, unresolved=unresolved, unresolved_reasons=dict(reasons),
                   source_repairs=[r["source_repair"] for _, _, _, r, _ in tasks])
    # Write and stage the merged report before replacing any bogus audio files.
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmpname:
        temp = Path(tmpname)
        for row in summary["clips"]:
            dest = safe(temp, row["report"])
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(safe(review, row["report"]), dest)
        for _, _, _, report, row in tasks:
            write_json(safe(temp, row["report"]), report)
        write_json(temp / "review-summary.json", updated)
        for src, dest, saved, report, row in tasks:
            if not saved.exists():
                atomic_copy(dest, saved)
            if not is_original_html(saved, Path(report["source_repair"]["original_url"]).stem):
                raise ValueError(f"Original HTML backup failed: {saved}")
            if sha(dest) != sha(src):
                atomic_copy(src, dest)
            if sha(dest) != report["identity"]["audio_sha256"]:
                raise ValueError(f"Restored source checksum mismatch: {dest}")
            print(f"Restored original recording: {row['source']}", flush=True)
        temp.rename(out)
    print(f"{len(unique)}/{len(corpus)} unique candidates; {len(unresolved)} unresolved mappings; "
          f"{len(errors)} failed recordings. Prior reports and HTML originals retained. All results provisional.")

if __name__ == "__main__":
    main()
