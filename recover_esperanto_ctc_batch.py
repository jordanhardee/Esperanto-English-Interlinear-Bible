#!/usr/bin/env python3
"""Resume acoustic recovery over unresolved CTC reports; build a separate merged report."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import time
import numpy as np

from align_esperanto_ctc import MODEL, RATE, acoustic_scores, analyze
from align_esperanto_batch import sha
from audio_index import write_json
from recover_esperanto_ctc import recover

VERSION="ctc-two-window-recovery-v1"

def safe(root, rel):
    p=root/rel
    if not p.resolve().is_relative_to(root) or p.is_symlink():
        raise ValueError("Unsafe path")
    return p

def merge(original, recovery, identity):
    rows=recovery["verses"]
    if len(rows)!=len(original["verses"]):raise ValueError("Incomplete recovery report")
    for a,b in zip(original["verses"],rows):
        if a["ref"]!=b["ref"]:raise ValueError("Reference changed")
        if a["status"]=="candidate_listen_required" and (a["start"],a["end"],a["status"])!=(b["start"],b["end"],b["status"]):
            raise ValueError("Existing accepted interval changed")
    boundaries=[]
    for a,b in zip(original["boundaries"],recovery["boundaries"]):
        if a["after"]!=b["after"] or a["before"]!=b["before"]:raise ValueError("Boundary reference changed")
        if a["cut_seconds"] is not None and a["cut_seconds"]!=b["cut_seconds"]:raise ValueError("Existing cut changed")
        boundaries.append(dict(a,**b))
    if len(boundaries)!=len(original["boundaries"]):raise ValueError("Incomplete boundary list")
    return dict(original,verses=rows,boundaries=boundaries,recovery_identity=identity,
                complete_candidate=all(v["status"]=="candidate_listen_required" for v in rows))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("audio_dir",type=Path);p.add_argument("review_dir",type=Path)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--text",type=Path,default=Path(__file__).resolve().parent/"inputs/epo_vpl.txt")
    p.add_argument("--all",action="store_true",required=True)
    a=p.parse_args()
    root,review,out=(x.resolve() for x in (a.audio_dir,a.review_dir,a.output))
    if any(out.is_relative_to(x) or x.is_relative_to(out) for x in (root,review)):
        p.error("Output must be a separate directory")
    summary=json.loads((review/"review-summary.json").read_text())
    if summary["mode"]!="all":p.error("Full original corpus summary required")
    text={}
    for line in a.text.read_text(encoding="utf-8-sig").splitlines():
        b,cv,t=line.split(" ",2);text[b+" "+cv]=t
    text_hash=sha(a.text)
    import torch
    from transformers import AutoModelForCTC,AutoProcessor
    if not torch.cuda.is_available():p.error("CUDA unavailable")
    model=AutoModelForCTC.from_pretrained(MODEL,local_files_only=True,trust_remote_code=False).eval().to("cuda")
    revision=model.config._commit_hash
    processor=AutoProcessor.from_pretrained(MODEL,revision=revision,local_files_only=True,trust_remote_code=False)
    blank=model.config.pad_token_id
    import transformers
    meta=dict(algorithm=VERSION,model_revision=revision,text_sha256=text_hash,
              torch=str(torch.__version__),transformers=transformers.__version__)
    records=[];recovery_errors=[];unresolved=[];coverage=Counter();reasons=Counter();stats=Counter()
    boundary_reasons=Counter()
    total=sum(not r["complete_candidate"] for r in summary["clips"]);num=0
    started=time.monotonic()
    for row in summary["clips"]:
        src=safe(root,row["source"]);report=safe(review,row["report"])
        original=json.loads(report.read_text())
        dest=out/row["report"]
        if original["identity"]["source"]!=row["source"] or original["identity"]["text_sha256"]!=text_hash:
            raise ValueError("Stale source or text report")
        result=original
        if not row["complete_candidate"]:
            num+=1
            try:
                ident=original["identity"]
                if ident["model_revision"]!=revision or ident["audio_sha256"]!=sha(src):raise ValueError("Source or model changed")
                rident=dict(**meta,original_report_sha256=sha(report),audio_sha256=ident["audio_sha256"])
                cached=json.loads(dest.read_text()) if dest.exists() else {}
                if cached.get("recovery_identity")==rident:
                    # Revalidate preservation of original accepted intervals.
                    result=merge(original,cached,rident)
                    reused=True
                else:
                    expected=[(v["ref"],text[v["ref"]]) for v in original["verses"]]
                    pcm=subprocess.check_output(["ffmpeg","-nostdin","-v","error","-i",str(src),"-map","0:a:0",
                                                 "-ac","1","-ar",str(RATE),"-f","s16le","pipe:1"])
                    samples=np.frombuffer(pcm,dtype="<i2").astype(np.float32)/32768
                    variants=[]
                    for seconds in (10,20):
                        lp,centers=acoustic_scores(samples,processor,model,"cuda",seconds)
                        variants.append(analyze(expected,samples,lp,centers,processor.tokenizer,blank))
                    result=merge(original,recover(original,variants,samples),rident)
                    reused=False
                n=sum(v.get("recovery")=="two-window acoustic agreement" for v in result["verses"])
                before=sum(v["status"]!="candidate_listen_required" for v in original["verses"])
                stats["recovered"]+=n;stats["original_unresolved"]+=before
                for b in result["boundaries"]:
                    if b.get("cut_seconds") is not None:continue
                    if not b.get("timing_agrees"):boundary_reasons["timing disagreement"]+=1
                    elif not b.get("neighbor_text_ok"):boundary_reasons["weak neighbor text"]+=1
                    elif b.get("mutual_gap_seconds",0)<.04:boundary_reasons["common gap shorter than 40ms"]+=1
                    else:boundary_reasons["no adequately quiet valley"]+=1
                print(f"[{num}/{total}] {src.name}: {n}/{before} recovered"+(" (cached)" if reused else ""),flush=True)
            except Exception as exc:
                recovery_errors.append(dict(source=row["source"],error=str(exc)))
                print(f"ERROR {src.name}: {exc}",flush=True)
                torch.cuda.empty_cache()
        write_json(dest,result)
        records.append(dict(row,complete_candidate=result["complete_candidate"]))
        for v in result["verses"]:
            if v["status"]=="candidate_listen_required":coverage[v["ref"]]+=1
            else:
                unresolved.append(dict(source=row["source"],ref=v["ref"],reasons=v["reasons"]))
                reasons.update(v["reasons"])
    unique=set(coverage)-set(summary["overlapping_refs"])
    updated=dict(summary,clips=records,candidates=len(unique),candidate_occurrences=sum(coverage.values()),
                 missing_candidate_refs=sorted(set(text)-unique),unresolved=unresolved,unresolved_reasons=dict(reasons),
                 recovery_counts=dict(stats),recovery_boundary_reasons=dict(boundary_reasons),recovery_errors=recovery_errors,
                 elapsed_recovery_seconds=round(time.monotonic()-started,2))
    write_json(out/"review-summary.json",updated)
    print(f'{len(unique)}/{len(text)} unique candidates; {stats["recovered"]} additional candidates; '
          f'{len(unresolved)} remaining unresolved mappings; {len(recovery_errors)} recovery errors.')
    print("Original alignment and source audio unchanged. All results provisional.")
    if recovery_errors:raise SystemExit(1)

if __name__=="__main__":
    main()
