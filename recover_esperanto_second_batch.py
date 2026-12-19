#!/usr/bin/env python3
"""Resumable second-model rescue pass; preserves prior source reports and cuts."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import time
import numpy as np
from align_esperanto_ctc import RATE, STRIDE, acoustic_scores, analyze
from align_esperanto_batch import sha
from audio_index import write_json
from recover_esperanto_ctc_batch import safe, merge
from recover_esperanto_second_model import MODEL, ALGORITHM, crosscheck

VERSION="second-model-overlay-v1"

def reusable(candidate,original,base_identity):
    """Check pilot or cached report provenance and preserve all earlier intervals."""
    if not candidate:return False
    ident=candidate.get("recovery_identity",{})
    if any(ident.get(k)!=v for k,v in base_identity.items()):return False
    if candidate.get("identity")!=original.get("identity"):return False
    return True

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("audio_dir",type=Path)
    p.add_argument("review_dir",type=Path)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--pilot",type=Path)
    p.add_argument("--text",type=Path,default=Path(__file__).resolve().parent/"inputs/epo_vpl.txt")
    p.add_argument("--all",action="store_true",required=True)
    a=p.parse_args()
    root,review,out=(x.resolve() for x in (a.audio_dir,a.review_dir,a.output))
    if any(out.is_relative_to(x) or x.is_relative_to(out) for x in (root,review)):
        p.error("Output must be a separate directory")
    summary=json.loads((review/"review-summary.json").read_text())
    if summary["mode"]!="all":p.error("Full prior review required")
    text={}
    for line in a.text.read_text(encoding="utf-8-sig").splitlines():
        b,cv,t=line.split(" ",2);text[b+" "+cv]=t
    text_hash=sha(a.text)
    import torch, transformers
    from transformers import AutoModelForCTC, AutoProcessor
    if not torch.cuda.is_available():p.error("CUDA unavailable")
    print(f"Loading cached model {MODEL}",flush=True)
    model=AutoModelForCTC.from_pretrained(MODEL,local_files_only=True,trust_remote_code=False).eval().to("cuda")
    revision=model.config._commit_hash
    if not revision:raise RuntimeError("Unidentified model revision")
    processor=AutoProcessor.from_pretrained(MODEL,revision=revision,local_files_only=True,trust_remote_code=False)
    blank=model.config.pad_token_id
    if blank!=processor.tokenizer.pad_token_id or model.config.inputs_to_logits_ratio!=STRIDE:
        raise ValueError("Unexpected CTC blank or stride")
    pilot={}
    if a.pilot:
        data=json.loads(a.pilot.read_text())
        if (data.get("model"),data.get("model_revision"),data.get("algorithm"),data.get("text_sha256"))!=(MODEL,revision,ALGORITHM,text_hash):
            raise ValueError("Pilot model or text does not match")
        pilot={r["source"]:r["report"] for r in data["clips"]}
        print(f"{len(pilot)} pilot results available for checksum-checked reuse",flush=True)
    base=dict(algorithm=ALGORITHM,alternative_model=MODEL,alternative_revision=revision,text_sha256=text_hash)
    records=[];errors=[];unresolved=[];coverage=Counter();reasons=Counter();stats=Counter()
    target=sum(not r["complete_candidate"] for r in summary["clips"])
    num=0;started=time.monotonic()
    for row in summary["clips"]:
        src=safe(root,row["source"]);report=safe(review,row["report"]);dest=safe(out,row["report"])
        original=json.loads(report.read_text());result=original
        ident=original["identity"]
        if ident["source"]!=row["source"] or ident["text_sha256"]!=text_hash:
            raise ValueError("Stale source or text report")
        if not row["complete_candidate"]:
            num+=1
            before=sum(v["status"]!="candidate_listen_required" for v in original["verses"])
            stats["original_unresolved"]+=before
            try:
                if ident["audio_sha256"]!=sha(src):raise ValueError("Source audio changed")
                identity=dict(**base,original_report_sha256=sha(report))
                cache=json.loads(dest.read_text()) if dest.exists() else {}
                cached=reusable(cache,original,identity)
                from_pilot=reusable(pilot.get(row["source"]),original,identity)
                if cached:
                    candidate=cache;how="cached"
                elif from_pilot:
                    candidate=pilot[row["source"]];how="pilot"
                else:
                    expected=[(v["ref"],text[v["ref"]]) for v in original["verses"]]
                    pcm=subprocess.check_output(["ffmpeg","-nostdin","-v","error","-i",str(src),"-map","0:a:0",
                                                 "-ac","1","-ar",str(RATE),"-f","s16le","pipe:1"])
                    samples=np.frombuffer(pcm,dtype="<i2").astype(np.float32)/32768
                    variants=[]
                    for seconds in (10,20):
                        lp,centers=acoustic_scores(samples,processor,model,"cuda",seconds)
                        variants.append(analyze(expected,samples,lp,centers,processor.tokenizer,blank))
                    candidate=crosscheck(original,variants,samples);how="inference"
                result=merge(original,candidate,dict(**identity,overlay_version=VERSION,torch=str(torch.__version__),
                                                     transformers=transformers.__version__,reused=how))
                after=sum(v["status"]!="candidate_listen_required" for v in result["verses"])
                stats.update(recovered=before-after,still_unresolved=after)
                stats["reused_"+how]+=1
                print(f"[{num}/{target}] {src.name}: {before-after}/{before} recovered ({how})",flush=True)
            except Exception as exc:
                errors.append(dict(source=row["source"],error=str(exc)))
                stats["still_unresolved"]+=before
                print(f"ERROR {src.name}: {exc}",flush=True)
                torch.cuda.empty_cache()
        write_json(dest,result)
        records.append(dict(row,complete_candidate=result["complete_candidate"]))
        for v in result["verses"]:
            if v["status"]=="candidate_listen_required":coverage[v["ref"]]+=1
            else:
                why=v.get("second_model_reasons") or v["reasons"]
                unresolved.append(dict(source=row["source"],ref=v["ref"],reasons=why))
                reasons.update(why)
    unique=set(coverage)-set(summary["overlapping_refs"])
    updated=dict(summary,clips=records,candidates=len(unique),candidate_occurrences=sum(coverage.values()),
                 missing_candidate_refs=sorted(set(text)-unique),unresolved=unresolved,
                 second_model_recovery_counts=dict(stats),second_model_remaining_reasons=dict(reasons),
                 second_model_errors=errors,elapsed_second_model_seconds=round(time.monotonic()-started,2))
    write_json(out/"review-summary.json",updated)
    print(f"{len(unique)}/{len(text)} unique candidates; {stats['recovered']} additional candidates; "
          f"{len(unresolved)} remaining unresolved mappings; {len(errors)} second-model errors.")
    print("Remaining reasons:",dict(reasons))
    print("Original audio and prior alignment reports unchanged. All results provisional.")
    if errors:raise SystemExit(1)

if __name__=="__main__":
    main()
