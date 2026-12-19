#!/usr/bin/env python3
"""Reconcile three known filename exceptions, including the Psalm 3 Sela variant."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import shutil
import tempfile

from align_esperanto_batch import sha, pause
from align_esperanto_ctc import MODEL as PRIMARY, RATE, STRIDE, acoustic_scores, analyze
from audio_index import PROVISIONAL, write_json
from recover_esperanto_anchored import decode_source
from recover_esperanto_second_model import MODEL as SECONDARY

CANDIDATE = "candidate_listen_required"
MAPPINGS = {
    "audebla_biblio_2_el_5/08-rut/08-rut-01-16-23.mp3": "08-rut-01-16-22.mp3",
    "audebla_biblio_3_el_5/19-psalmaro/19-psalmaro-003-01-09.mp3": "19-psalmaro-003-01-08.mp3",
    "audebla_biblio_3_el_5/19-psalmaro/19-psalmaro-005-01-13.mp3": "19-psalmaro-005-01-12.mp3",
}
OMISSION_REFS = {"PSA 3:2", "PSA 3:4", "PSA 3:8"}

def safe(root, rel):
    p = root / rel
    if not p.resolve().is_relative_to(root) or p.is_symlink():
        raise ValueError(f"Unsafe path: {p}")
    return p

def read(p):
    return json.loads(p.read_text(encoding="utf-8"))

def common_cuts(original, reports, rms):
    """Use only cuts within the gap supported by both acoustic models."""
    rows = [r["verses"] for r in reports]
    refs = [v["ref"] for v in original["verses"]]
    if len(rows) != 2 or any([v["ref"] for v in r] != refs for r in rows):
        raise ValueError("Model verse sequence changed")
    if any(v["status"] != CANDIDATE for row in rows for v in row):
        raise ValueError("Both variant models must first pass all candidate checks")
    boundaries = []
    cuts = [0.0]
    for i, previous in enumerate(original["boundaries"]):
        lo = max(row[i]["forced_end"] for row in rows)
        hi = min(row[i+1]["forced_start"] for row in rows)
        proposals = [r["boundaries"][i]["cut_seconds"] for r in reports]
        old = previous["cut_seconds"]
        cut = pause(rms, lo, hi)
        # A prior quiet cut can remain if BOTH independently aligned words bracket it.
        if old is not None and lo <= old <= hi and cut is not None:
            cut = old
        if cut is None or not lo <= cut <= hi or cut <= cuts[-1]:
            raise ValueError(f"No common acoustic cut after {refs[i]}: {lo:.3f}–{hi:.3f}")
        boundaries.append(dict(after=refs[i], before=refs[i+1], cut_seconds=cut,
                               reason="dual-model common quiet gap on recorded variant",
                               gap_seconds=round(hi-lo,3), prior_cut=old, model_cuts=proposals))
        cuts.append(cut)
    duration = reports[0]["duration_seconds"]
    if duration != original["duration_seconds"] or duration != reports[1]["duration_seconds"] or duration <= cuts[-1]:
        raise ValueError("Duration mismatch")
    cuts.append(duration)
    return cuts, boundaries

def psalm_variant(src, original, canonical):
    import numpy as np
    import torch
    import transformers
    from transformers import AutoProcessor, AutoModelForCTC
    if not torch.cuda.is_available():
        raise ValueError("CUDA unavailable")
    expected = []
    for v in original["verses"]:
        ref = v["ref"]
        text = canonical[ref]
        altered = re.sub(r"\s+Sela\.?$", "", text) if ref in OMISSION_REFS else text
        if ref in OMISSION_REFS and altered == text:
            raise ValueError(f"Expected a terminal Sela in {ref}")
        expected.append((ref, altered))
    samples = decode_source(src)
    evidence, models = [], []
    for model_id in (PRIMARY, SECONDARY):
        print(f"Psalm 3 variant: {model_id}", flush=True)
        model = AutoModelForCTC.from_pretrained(model_id, local_files_only=True,
                                                trust_remote_code=False).eval().cuda()
        revision = model.config._commit_hash
        if not revision:
            raise ValueError("Unknown model revision")
        processor = AutoProcessor.from_pretrained(model_id, revision=revision,
                                                   local_files_only=True, trust_remote_code=False)
        blank = model.config.pad_token_id
        if blank != processor.tokenizer.pad_token_id or model.config.inputs_to_logits_ratio != STRIDE:
            raise ValueError("Unexpected blank or stride")
        scores, centers = acoustic_scores(samples, processor, model, "cuda", 15)
        result = analyze(expected, samples, scores, centers, processor.tokenizer, blank)
        evidence.append(result)
        models.append(dict(model=model_id, revision=revision, chunk_seconds=15,
                           torch=str(torch.__version__), transformers=transformers.__version__))
        for v in result["verses"]:
            print(f"{v['ref']}: {v['status']} ({v['greedy_similarity']})", flush=True)
        del model, processor, scores, centers
        torch.cuda.empty_cache()
    rms = [float(np.sqrt(np.mean(x*x))) * 32768 for x in
           (samples[i:i+STRIDE] for i in range(0,len(samples),STRIDE))]
    cuts, boundaries = common_cuts(original, evidence, rms)
    verses = []
    for i, v in enumerate(evidence[0]["verses"]):
        ref = v["ref"]
        row = dict(v, start=cuts[i], end=cuts[i+1],
                   recovery="dual-model Psalm 3 recorded-text alignment")
        if ref in OMISSION_REFS:
            row["recorded_text_variant"] = dict(
                kind="apparent omitted terminal word", omitted_word="Sela",
                canonical_text=canonical[ref], modeled_recording_text=expected[i][1],
                independently_recognized=[r["verses"][i]["recognized"] for r in evidence],
                exact_wording_match=False, requires_listening_review=True)
        verses.append(row)
    result = dict(original, verses=verses, boundaries=boundaries,
                  complete_candidate=True, variant_alignment=dict(models=models,
                  hypothesis="terminal Sela omitted in PSA 3:2, 3:4, 3:8",
                  independent_model_reports=evidence, requires_listening_review=True))
    return result

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("audio_dir", type=Path)
    p.add_argument("review_dir", type=Path)
    p.add_argument("--renumbered-audio", type=Path, required=True)
    p.add_argument("--renumbered-review", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--text", type=Path,
                   default=Path(__file__).resolve().parent/"inputs/epo_vpl.txt")
    a = p.parse_args()
    root, prior, staged, pilot, out = [x.resolve() for x in
        (a.audio_dir,a.review_dir,a.renumbered_audio,a.renumbered_review,a.output)]
    dirs = (root,prior,staged,pilot,out)
    if out.exists() or any(x.is_relative_to(y) or y.is_relative_to(x)
                           for i,x in enumerate(dirs) for y in dirs[i+1:]):
        p.error("Use separate directories and a new output")
    summary = read(prior/"review-summary.json")
    proposed = read(pilot/"review-summary.json")
    if summary["mode"] != "all" or proposed["mode"] != "all":
        raise ValueError("Expected complete summaries")
    text_hash = sha(a.text)
    canonical = {}
    for line in a.text.read_text(encoding="utf-8-sig").splitlines():
        b,cv,t = line.split(" ",2); canonical[f"{b} {cv}"] = t
    staged_rows = {r["source"]:r for r in proposed["clips"]}
    rejected = {r["path"]:r for r in summary["rejected"]}
    prior_paths = {r["source"] for r in summary["clips"]}
    tasks = []
    for rel, name in MAPPINGS.items():
        if rel not in rejected or rel in prior_paths:
            raise ValueError(f"Expected rejected filename: {rel}")
        src = safe(root,rel)
        staged_src = safe(staged,name)
        report_path = safe(pilot,staged_rows[name]["report"])
        report = read(report_path)
        ident = report["identity"]
        if (ident["source"],ident["audio_sha256"],ident["text_sha256"]) != (name,sha(src),text_hash) or sha(staged_src)!=sha(src):
            raise ValueError(f"Source or text changed: {rel}")
        ch,first,last,note = PROVISIONAL[Path(rel).name]
        expected = [f"{ch}:{n}" for n in range(first,last+1)]
        if [v["ref"] for v in report["verses"]] != expected or not set(expected)<=canonical.keys():
            raise ValueError(f"Unexpected mapped references: {rel}")
        if ch == "PSA 3":
            report = psalm_variant(src,report,canonical)
        if not report["complete_candidate"] or any(v["status"]!=CANDIDATE for v in report["verses"]):
            raise ValueError(f"Incomplete renumbered clip: {rel}")
        report["identity"] = dict(ident,source=rel)
        report["numbering_repair"] = dict(original_filename=Path(rel).name,
            proposed_filename=name, explanation=note, pilot_sha256=sha(report_path))
        row = dict(source=rel,report="clips/"+rel+".json",complete_candidate=True)
        tasks.append((row,report))
        print(f"{rel}: {len(expected)}/{len(expected)} aligned candidates",flush=True)
    # Recompute coverage from actual reports, preserving pre-existing overlap exclusions.
    coverage, mapped = Counter(), defaultdict(list)
    rows, unresolved = [], []
    def count(row, report):
        if (report["identity"]["source"],report["identity"]["text_sha256"]) != (row["source"],text_hash):
            raise ValueError(f"Stale report: {row['source']}")
        for v in report["verses"]:
            if v["ref"] not in canonical:
                raise ValueError(f"Invalid reference: {v['ref']}")
            mapped[v["ref"]].append(row["source"])
            if v["status"] == CANDIDATE:
                coverage[v["ref"]] += 1
            else:
                unresolved.append(dict(source=row["source"], ref=v["ref"],
                    reasons=v.get("anchored_failure",{}).get("why",v["reasons"])))
        rows.append(row)
    for row in summary["clips"]:
        count(row,read(safe(prior,row["report"])))
    for row,report in tasks:
        count(row,report)
    overlaps = dict(summary["overlapping_refs"])
    overlaps.update({ref:sources for ref,sources in mapped.items() if len(sources)>1})
    unique = set(coverage)-set(overlaps)
    if len(unique) != summary["candidates"]+27:
        raise ValueError("Unexpected coverage change or overlap")
    variants = [dict(ref=v["ref"],source=row["source"],**v["recorded_text_variant"])
                for row,r in tasks for v in r["verses"] if "recorded_text_variant" in v]
    updated = dict(summary, clips=rows, candidates=len(unique),
        completed=len(rows), files=len(rows)+len(summary["errors"]),
        candidate_occurrences=sum(coverage.values()), missing_candidate_refs=sorted(set(canonical)-unique),
        overlapping_refs=overlaps, unresolved=unresolved,
        rejected=[r for r in summary["rejected"] if r["path"] not in MAPPINGS],
        recorded_text_variants=variants, numbering_repairs=[r["numbering_repair"] for _,r in tasks])
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as td:
        tmp = Path(td)
        for row in summary["clips"]:
            dest = safe(tmp,row["report"]); dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(safe(prior,row["report"]),dest)
        for row,r in tasks:
            write_json(safe(tmp,row["report"]),r)
        write_json(tmp/"review-summary.json",updated)
        tmp.rename(out)
    print(f"{len(unique)}/{len(canonical)} unique candidates; {len(unresolved)} unresolved mappings; "
          f"{len(updated['rejected'])} rejected sources; {len(variants)} documented apparent text omissions.")
    print("Original filenames, audio, Bible text, and prior reports unchanged. All results provisional.")

if __name__ == "__main__":
    main()
