#!/usr/bin/env python3
"""Resolve duplicate verse references using independent whole-interval acoustic checks."""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import shutil
import tempfile

from align_esperanto_batch import sha
from align_esperanto_ctc import MODEL as PRIMARY, RATE, STRIDE
from audio_index import write_json
from recover_esperanto_anchored import decode_source, inspect_region, interval_check
from recover_esperanto_ctc import text_ok
from recover_esperanto_second_model import MODEL as SECONDARY

CANDIDATE = "candidate_listen_required"

def safe(root, rel):
    p = root / rel
    if not p.resolve().is_relative_to(root) or p.is_symlink():
        raise ValueError(f"Unsafe path: {p}")
    return p

def read(p):
    return json.loads(p.read_text(encoding="utf-8"))

def supported(checks):
    """A whole-verse decode must agree in both models, with intact edge words."""
    return (len(checks)==2 and all(c.get("text_ok") and c.get("ratio",0)>=.90 for c in checks)
            and max(c["ratio"] for c in checks)>=.95 and any(c["edge_exact"] for c in checks))

def rank(evidence):
    checks = evidence["checks"]
    # Stable tie break: prefer the better worst-case decode, then both exact edges,
    # then the combined similarity, and finally the source name.
    return (-min(c["ratio"] for c in checks),-sum(c["edge_exact"] for c in checks),
            -sum(c["ratio"] for c in checks),evidence["source"])

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("audio_dir",type=Path)
    p.add_argument("review_dir",type=Path)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--text",type=Path,default=Path(__file__).resolve().parent/"inputs/epo_vpl.txt")
    a = p.parse_args()
    root,review,out = [x.resolve() for x in (a.audio_dir,a.review_dir,a.output)]
    dirs = (root,review,out)
    if out.exists() or any(x.is_relative_to(y) or y.is_relative_to(x) for i,x in enumerate(dirs) for y in dirs[i+1:]):
        p.error("Use a separate new output directory")
    summary = read(review/"review-summary.json")
    if summary["mode"]!="all":raise ValueError("Complete previous review required")
    overlaps = summary["overlapping_refs"]
    if not overlaps:raise ValueError("No unresolved overlaps")
    text_hash=sha(a.text)
    corpus={}
    for line in a.text.read_text(encoding="utf-8-sig").splitlines():
        b,cv,t=line.split(" ",2);corpus[f"{b} {cv}"]=t
    by_source=defaultdict(list)
    evidence_by_ref=defaultdict(list)
    for row in summary["clips"]:
        source=row["source"]
        report_path=safe(review,row["report"])
        report=read(report_path)
        ident=report["identity"]
        if (ident["source"],ident["text_sha256"])!=(source,text_hash):
            raise ValueError(f"Stale report: {source}")
        interested=[v for v in report["verses"] if v["ref"] in overlaps and source in overlaps[v["ref"]]]
        if not interested:continue
        src=safe(root,source)
        if sha(src)!=ident["audio_sha256"]:raise ValueError(f"Changed audio: {source}")
        for v in interested:
            evidence=dict(source=source,ref=v["ref"],report=row["report"],
                          report_sha256=sha(report_path),audio_sha256=ident["audio_sha256"],
                          original_status=v["status"],checks=[])
            evidence_by_ref[v["ref"]].append(evidence)
            if v["status"]!=CANDIDATE:continue
            start,end=v["start"],v["end"]
            if not (all(isinstance(x,(int,float)) and math.isfinite(x) for x in (start,end))
                    and 0<=start<end<=report["duration_seconds"]):
                raise ValueError(f"Invalid candidate interval: {v['ref']}")
            evidence.update(start=start,end=end)
            if v.get("recorded_text_variant"):
                evidence["excluded_reason"]="known wording variant"
                continue
            by_source[source].append(evidence)
    print(f"{len(overlaps)} overlapping references; {sum(map(len,by_source.values()))} candidate intervals to check",flush=True)
    if not by_source:raise ValueError("No eligible candidate intervals")
    import torch
    import transformers
    from transformers import AutoProcessor,AutoModelForCTC
    if not torch.cuda.is_available():raise ValueError("CUDA unavailable")
    models=[]
    for model_id in (PRIMARY,SECONDARY):
        print(f"Loading cached model {model_id}",flush=True)
        model=AutoModelForCTC.from_pretrained(model_id,local_files_only=True,
                                               trust_remote_code=False).eval().cuda()
        revision=model.config._commit_hash
        if not revision:raise ValueError("Unknown model revision")
        processor=AutoProcessor.from_pretrained(model_id,revision=revision,
                                               local_files_only=True,trust_remote_code=False)
        blank=model.config.pad_token_id
        if blank!=processor.tokenizer.pad_token_id or model.config.inputs_to_logits_ratio!=STRIDE:
            raise ValueError("Unexpected model blank or stride")
        models.append(dict(model=model_id,revision=revision,chunk_seconds=15,
                           torch=str(torch.__version__),transformers=transformers.__version__))
        for i,(source,items) in enumerate(by_source.items(),1):
            try:
                samples=decode_source(safe(root,source))
                for e in items:
                    try:
                        a0,b0=round(e["start"]*RATE),min(len(samples),round(e["end"]*RATE))
                        if b0<=a0:raise ValueError("Empty interval")
                        clip=samples[a0:b0]
                        ev=inspect_region(clip,[(e["ref"],corpus[e["ref"]])],processor,model,blank,15)
                        check=interval_check(ev,0,0,len(clip)/RATE)
                        row=ev["verses"][0]
                        check.update(model=model_id,text_ok=bool(text_ok(row)),
                                     recognized=row["recognized"],expected=row["expected"])
                        e["checks"].append(check)
                    except Exception as exc:
                        e["checks"].append(dict(model=model_id,error=str(exc)))
                        torch.cuda.empty_cache()
            except Exception as exc:
                for e in items:e["checks"].append(dict(model=model_id,error=str(exc)))
            print(f"[{i}/{len(by_source)}] {Path(source).name}: {len(items)} intervals",flush=True)
        del model,processor
        torch.cuda.empty_cache()
    selected={};remaining={}
    for ref,sources in overlaps.items():
        candidates=[e for e in evidence_by_ref[ref] if supported(e["checks"])]
        if not candidates:
            remaining[ref]=sources
            print(f"{ref}: unresolved",flush=True)
            continue
        chosen=min(candidates,key=rank)
        selected[ref]=chosen
        print(f"{ref}: {Path(chosen['source']).name} "
              f"({', '.join(str(c['ratio']) for c in chosen['checks'])})",flush=True)
    previous=summary.get("resolved_overlaps",{})
    if set(previous)&set(selected):raise ValueError("Overlap already resolved")
    if not set(selected)<=set(summary["missing_candidate_refs"]):
        raise ValueError("Resolved overlap was not previously excluded")
    updated=dict(summary,overlapping_refs=remaining,
                 resolved_overlaps=dict(previous,**selected),
                 candidates=summary["candidates"]+len(selected),
                 missing_candidate_refs=sorted(set(summary["missing_candidate_refs"])-set(selected)),
                 overlap_resolution_models=models)
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as td:
        tmp=Path(td)
        for row in summary["clips"]:
            dest=safe(tmp,row["report"]);dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(safe(review,row["report"]),dest)
        write_json(tmp/"overlap-evidence.json",dict(models=models,evidence=dict(evidence_by_ref),
                                                   requires_listening_review=True))
        write_json(tmp/"review-summary.json",updated)
        tmp.rename(out)
    print(f"{updated['candidates']}/{len(corpus)} unique candidates; "
          f"{len(selected)}/{len(overlaps)} overlaps resolved; {len(remaining)} remain.")
    print("Prior intervals and audio unchanged; one selected source per resolved overlap. All provisional.")

if __name__=="__main__":
    main()
