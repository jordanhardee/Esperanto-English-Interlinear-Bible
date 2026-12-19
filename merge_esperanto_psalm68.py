#!/usr/bin/env python3
"""Integrate verified provisional Psalm 68 range corrections without renaming audio."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import shutil
import tempfile

from audio_index import write_json

CANDIDATE = "candidate_listen_required"
PREFIX = "audebla_biblio_3_el_5/19-psalmaro/"
MAPPINGS = {
    PREFIX + "19-psalmaro-068-01-27.mp3": ("19-psalmaro-068-01-18.mp3", 1, 18),
    PREFIX + "19-psalmaro-068-28-35.mp3": ("19-psalmaro-068-19-35.mp3", 19, 35),
}


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def safe(root, rel):
    path = root / rel
    if Path(rel).is_absolute() or not path.resolve().is_relative_to(root) or path.is_symlink():
        raise ValueError(f"Unsafe path: {path}")
    return path


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("audio_dir", type=Path)
    p.add_argument("review_dir", type=Path)
    p.add_argument("--corrected-audio", type=Path, required=True)
    p.add_argument("--corrected-review", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--text", type=Path, default=Path(__file__).resolve().parent / "inputs/epo_vpl.txt")
    a = p.parse_args()
    root, prior, staged, pilot, out = (x.resolve() for x in (
        a.audio_dir, a.review_dir, a.corrected_audio, a.corrected_review, a.output))
    dirs = (root, prior, staged, pilot, out)
    if out.exists() or not all(x.is_dir() for x in dirs[:-1]) or any(
        x.is_relative_to(y) or y.is_relative_to(x)
        for i,x in enumerate(dirs) for y in dirs[i+1:]
    ):
        p.error("Use separate existing input directories and a new output directory")
    summary, corrected = (read(x / "review-summary.json") for x in (prior, pilot))
    if any(s["mode"] != "all" for s in (summary, corrected)) or corrected["errors"] or corrected["rejected"] or corrected["overlapping_refs"]:
        raise ValueError("Expected complete, clean batch reports")
    corpus = {f"{b} {cv}" for b, cv, _ in (
        ln.split(" ", 2) for ln in a.text.read_text(encoding="utf-8-sig").splitlines())}
    text_hash = sha(a.text)
    old_rows = {r["source"]: r for r in summary["clips"]}
    new_rows = {r["source"]: r for r in corrected["clips"]}
    if set(new_rows) != {x[0] for x in MAPPINGS.values()} or not set(MAPPINGS) <= set(old_rows):
        raise ValueError("Unexpected corrected sources")
    affected = {f"PSA 68:{i}" for i in range(1,36)}
    if affected & (set(summary["overlapping_refs"]) | set(summary.get("resolved_overlaps",{}))):
        raise ValueError("Psalm 68 has unexpected overlaps")
    changed = {}
    old_refs, new_refs = set(), set()
    audit = []
    for source, (name, first, last) in MAPPINGS.items():
        old_path = safe(prior, old_rows[source]["report"])
        new_path = safe(pilot, new_rows[name]["report"])
        old, new = read(old_path), read(new_path)
        digest = sha(safe(root,source))
        if sha(safe(staged,name)) != digest:
            raise ValueError("Staged audio differs from original")
        for report, path in ((old,source),(new,name)):
            ident = report["identity"]
            if (ident["source"], ident["text_sha256"], ident["audio_sha256"]) != (path,text_hash,digest):
                raise ValueError(f"Stale or mismatched report: {path}")
        if abs(old["duration_seconds"]-new["duration_seconds"]) > .002:
            raise ValueError(f"Duration changed: {source}")
        expected = [f"PSA 68:{i}" for i in range(first,last+1)]
        if [v["ref"] for v in new["verses"]] != expected or len(new["boundaries"]) != len(expected)-1:
            raise ValueError(f"Unexpected corrected verse sequence: {name}")
        previous = 0
        for v in new["verses"]:
            if v["status"] != CANDIDATE:
                continue
            a,b = v["start"],v["end"]
            if not all(isinstance(t,(float,int)) and math.isfinite(t) for t in (a,b)) or not previous <= a < b <= new["duration_seconds"]:
                raise ValueError(f"Invalid corrected interval: {v['ref']}")
            previous = b
            new_refs.add(v["ref"])
        old_refs.update(v["ref"] for v in old["verses"] if v["status"] == CANDIDATE)
        evidence = dict(algorithm="psalm68-corrected-ranges-v1", original_source=source,
            staged_filename=name, original_report_sha256=sha(old_path),
            corrected_report_sha256=sha(new_path), audio_sha256=digest,
            previous_refs=[v["ref"] for v in old["verses"]], corrected_refs=expected,
            requires_listening_review=True)
        new["identity"] = dict(new["identity"],source=source)
        new["range_correction"] = evidence
        changed[source] = new
        audit.append(evidence)
    if len(old_refs)!=14 or len(new_refs)!=25 or not old_refs <= new_refs:
        raise ValueError("Expected exactly 11 additional candidates and no loss of prior references")
    # Recompute coverage and unresolved mappings globally. No changes to other sources.
    before, after, unresolved, reasons, rows = Counter(), Counter(), [], Counter(), []
    for row in summary["clips"]:
        old = read(safe(prior,row["report"]))
        if (old["identity"]["source"],old["identity"]["text_sha256"]) != (row["source"],text_hash):
            raise ValueError(f"Stale previous report: {row['source']}")
        if row["source"] not in changed and any(v["ref"] in affected for v in old["verses"]):
            raise ValueError("Unexpected extra Psalm 68 source")
        before.update(v["ref"] for v in old["verses"] if v["status"] == CANDIDATE)
        report = changed.get(row["source"],old)
        rows.append(dict(row,complete_candidate=report["complete_candidate"]))
        for v in report["verses"]:
            if v["status"] == CANDIDATE:
                after[v["ref"]] += 1
            else:
                why = v.get("anchored_failure",{}).get("why",v["reasons"])
                unresolved.append(dict(source=row["source"],ref=v["ref"],reasons=why))
                reasons.update(why if isinstance(why,list) else [why])
    overlaps = set(summary["overlapping_refs"])
    previous, unique = set(before)-overlaps, set(after)-overlaps
    if len(previous)!=summary["candidates"] or corpus-previous!=set(summary["missing_candidate_refs"]) or unique-previous!=new_refs-old_refs or not previous<=unique:
        raise ValueError("Inconsistent previous or corrected coverage")
    names = {val[0]:src for src,val in MAPPINGS.items()}
    variants = [v for v in summary.get("recorded_text_variants",[]) if v.get("source") not in changed]
    variants += [dict(v,source=names[v["source"]]) for v in corrected.get("recorded_text_variants",[]) if v.get("source") in names]
    updated = dict(summary, clips=rows, candidates=len(unique),candidate_occurrences=sum(after.values()),
        missing_candidate_refs=sorted(corpus-unique), unresolved=unresolved, unresolved_reasons=dict(reasons),
        recorded_text_variants=variants, psalm68_range_corrections=audit)
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as td:
        temp=Path(td)/"merged"
        shutil.copytree(prior,temp)
        for source, report in changed.items():
            write_json(safe(temp,old_rows[source]["report"]),report)
        write_json(temp/"psalm68-range-evidence.json",dict(corrections=audit,previous_candidates=sorted(old_refs),
            new_candidates=sorted(new_refs),requires_listening_review=True))
        write_json(temp/"review-summary.json",updated)
        temp.rename(out)
    print(f"{len(unique)}/{len(corpus)} unique candidates; 11 added. Original filenames and audio unchanged.")
    print("Only two Psalm 68 reports superseded; prior reports retained. All results provisional.")

if __name__ == "__main__":
    main()
