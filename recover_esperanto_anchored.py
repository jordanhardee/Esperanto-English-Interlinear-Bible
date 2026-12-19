#!/usr/bin/env python3
"""Local-region recovery between established cuts using both cached Esperanto models."""
import argparse
from collections import Counter
import difflib
import json
import math
from pathlib import Path
import subprocess
import time
import numpy as np

from align_esperanto_ctc import MODEL as PRIMARY, RATE, STRIDE, acoustic_scores, analyze, tokenize
from align_esperanto_batch import sha
from audio_index import write_json
from recover_esperanto_ctc import quiet_valley, text_ok
from recover_esperanto_second_model import MODEL as SECONDARY, edge_matches, short_valley
from recover_esperanto_ctc_batch import merge, safe

ALGORITHM="anchored-two-model-v1"

def regions(report):
    """Partition unresolved runs by EVERY existing cut, without moving any."""
    verses=report["verses"]
    cuts=[0.0]+[b["cut_seconds"] for b in report["boundaries"]]+[report["duration_seconds"]]
    if len(cuts)!=len(verses)+1:raise ValueError("Invalid boundary count")
    known=[i for i,x in enumerate(cuts) if x is not None]
    for a,b in zip(known,known[1:]):
        if not 0<=cuts[a]<cuts[b]<=report["duration_seconds"]:raise ValueError("Invalid cuts")
        rows=verses[a:b]
        if all(v["status"]=="candidate_listen_required" for v in rows):continue
        if any(v["status"]=="candidate_listen_required" for v in rows):
            raise ValueError("Existing candidate unexpectedly spans unknown cut")
        yield dict(i=a,j=b,start=cuts[a],end=cuts[b],refs=[v["ref"] for v in rows])

def decode_source(src):
    pcm=subprocess.check_output(["ffmpeg","-nostdin","-v","error","-i",str(src),"-map","0:a:0",
                                 "-ac","1","-ar",str(RATE),"-f","s16le","pipe:1"])
    return np.frombuffer(pcm,dtype="<i2").astype(np.float32)/32768

def clip_samples(samples,region):
    a=round(region["start"]*RATE);b=min(len(samples),round(region["end"]*RATE))
    if b<=a:raise ValueError("Empty region")
    return samples[a:b]

def inspect_region(samples,expected,processor,model,blank,seconds):
    lp,centers=acoustic_scores(samples,processor,model,"cuda",seconds)
    result=analyze(expected,samples,lp,centers,processor.tokenizer,blank)
    targets,bounds=tokenize(expected,processor.tokenizer)
    return dict(verses=result["verses"],blank=blank,
                delimiter=processor.tokenizer.word_delimiter_token_id,
                targets=[targets[s:e] for _,s,e,_ in bounds],
                edge_targets=[(targets[spans[0][0]:spans[0][1]],targets[spans[-1][0]:spans[-1][1]]) for _,_,_,spans in bounds],
                frames=np.argmax(lp,axis=1).tolist(),center0=float(centers[0]),step=STRIDE/RATE)

def model_pass(model_id,seconds,rows,root,review,out,text,text_hash):
    import torch,transformers
    from transformers import AutoModelForCTC,AutoProcessor
    print(f"Loading {model_id}",flush=True)
    model=AutoModelForCTC.from_pretrained(model_id,local_files_only=True,trust_remote_code=False).eval().to("cuda")
    revision=model.config._commit_hash
    if not revision:raise RuntimeError("Unknown model revision")
    processor=AutoProcessor.from_pretrained(model_id,revision=revision,local_files_only=True,trust_remote_code=False)
    blank=model.config.pad_token_id
    if blank!=processor.tokenizer.pad_token_id or model.config.inputs_to_logits_ratio!=STRIDE:
        raise ValueError("Unexpected model blank or stride")
    model_key="primary" if model_id==PRIMARY else "secondary"
    meta=dict(algorithm=ALGORITHM,model=model_id,model_revision=revision,text_sha256=text_hash,
              chunk_seconds=seconds,torch=str(torch.__version__),transformers=transformers.__version__)
    for i,row in enumerate(rows,1):
        src=safe(root,row["source"]);prior=safe(review,row["report"]);dest=safe(out/"evidence"/model_key,row["report"])
        original=json.loads(prior.read_text())
        if original["identity"]["source"]!=row["source"] or original["identity"]["audio_sha256"]!=sha(src) or original["identity"]["text_sha256"]!=text_hash:
            raise ValueError(f"Stale report: {src}")
        ident=dict(**meta,prior_report_sha256=sha(prior),audio_sha256=original["identity"]["audio_sha256"])
        cached=json.loads(dest.read_text()) if dest.exists() else {}
        if cached.get("identity")==ident and not cached.get("errors"):
            print(f"[{model_key} {i}/{len(rows)}] {src.name} (cached)",flush=True);continue
        data=dict(identity=ident,regions={},errors=[])
        try:
            samples=decode_source(src)
            for r in regions(original):
                key=f'{r["i"]}:{r["j"]}'
                try:
                    expected=[(ref,text[ref]) for ref in r["refs"]]
                    data["regions"][key]=inspect_region(clip_samples(samples,r),expected,processor,model,blank,seconds)
                except Exception as exc:
                    data["errors"].append(dict(region=key,error=str(exc)))
                    torch.cuda.empty_cache()
        except Exception as exc:
            data["errors"].append(dict(error=str(exc)))
        write_json(dest,data)
        print(f"[{model_key} {i}/{len(rows)}] {src.name}: {len(data['regions'])} regions; {len(data['errors'])} errors",flush=True)
    del model,processor
    torch.cuda.empty_cache()
    return meta

def interval_check(ev,i,a,b):
    """Decode the ENTIRE proposed clip, not just the forced target span."""
    ids=np.asarray(ev["frames"],dtype=np.int64)
    centers=ev["center0"]+np.arange(len(ids))*ev["step"]
    selected=ids[(centers>=a)&(centers<b)]
    if not len(selected):return dict(ratio=0.0,edge_exact=False)
    keep=np.r_[True,selected[1:]!=selected[:-1]]
    raw=selected[keep&(selected!=ev["blank"])].tolist()
    delimiter=ev["delimiter"]
    while raw and raw[0]==delimiter:raw.pop(0)
    while raw and raw[-1]==delimiter:raw.pop()
    target=ev["targets"][i]
    left,right=ev["edge_targets"][i]
    edge=bool(left and right and raw[:len(left)]==left and raw[-len(right):]==right
              and (len(raw)==len(left) or len(raw)>len(left) and raw[len(left)]==delimiter)
              and (len(raw)==len(right) or len(raw)>len(right) and raw[-len(right)-1]==delimiter))
    return dict(ratio=round(difflib.SequenceMatcher(None,target,raw,autojunk=False).ratio(),3),edge_exact=edge)

def decide_region(r,samples,evs):
    """Accept internal cuts only with two-model agreement and acoustic evidence."""
    rows=[ev["verses"] for ev in evs]
    if any([v["ref"] for v in row]!=r["refs"] for row in rows):raise ValueError("Unexpected refs")
    duration=r["end"]-r["start"]
    cuts=[0.0];boundaries=[]
    for i in range(len(r["refs"])-1):
        left=[row[i]["forced_end"] for row in rows]
        right=[row[i+1]["forced_start"] for row in rows]
        lo,hi=max(left),min(right)
        agrees=max(left)-min(left)<=.15 and max(right)-min(right)<=.15 and lo<=hi
        edges=all(edge_matches(row[i],"right") and edge_matches(row[i+1],"left") for row in rows)
        valley=None
        if agrees and edges:
            valley=quiet_valley(samples,lo,hi) or short_valley(samples,lo,hi)
        cut=valley["cut_seconds"] if valley else None
        cuts.append(cut)
        detail=dict(after=r["refs"][i],before=r["refs"][i+1],cut_seconds=None if cut is None else round(r["start"]+cut,3),
                    reason="anchored two-model valley" if valley else "unresolved anchored boundary",
                    timing_agrees=bool(agrees),edge_agrees=bool(edges),mutual_gap_seconds=round(hi-lo,3))
        if valley:detail.update(quiet_ms=valley["quiet_ms"],relative_db=valley["relative_db"])
        boundaries.append(detail)
    cuts.append(duration)
    result=[]
    for i,ref in enumerate(r["refs"]):
        a,b=cuts[i:i+2]
        if a is None or b is None or b<=a:
            result.append(dict(ref=ref,recovered=False,why="anchored boundary unresolved"));continue
        checks=[interval_check(ev,i,a,b) for ev in evs]
        support=[text_ok(row[i]) for row in rows]
        # Both independent fine-tunings must recognize the complete proposed interval.
        if not all(support) or not all(c["ratio"]>=.80 for c in checks) or not any(c["edge_exact"] for c in checks):
            result.append(dict(ref=ref,recovered=False,why="isolated text check failed",checks=checks,support=support));continue
        v=dict(rows[1][i],start=round(r["start"]+a,3),end=round(r["start"]+b,3),
               status="candidate_listen_required",reasons=[],recovery="anchored two-model",
               anchored_checks=checks)
        v["forced_start"]=round(v["forced_start"]+r["start"],3)
        v["forced_end"]=round(v["forced_end"]+r["start"],3)
        result.append(dict(ref=ref,recovered=True,verse=v))
    return result,boundaries

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("audio_dir",type=Path);p.add_argument("review_dir",type=Path)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--text",type=Path,default=Path(__file__).resolve().parent/"inputs/epo_vpl.txt")
    choice=p.add_mutually_exclusive_group(required=True)
    choice.add_argument("--limit",type=int);choice.add_argument("--all",action="store_true")
    a=p.parse_args()
    root,review,out=(x.resolve() for x in (a.audio_dir,a.review_dir,a.output))
    if any(out.is_relative_to(x) or x.is_relative_to(out) for x in (root,review)):p.error("Separate output required")
    if a.limit is not None and a.limit<1:p.error("Positive limit required")
    summary=json.loads((review/"review-summary.json").read_text())
    if summary["mode"]!="all":p.error("Full previous summary required")
    text={}
    for line in a.text.read_text(encoding="utf-8-sig").splitlines():
        b,cv,t=line.split(" ",2);text[b+" "+cv]=t
    text_hash=sha(a.text);started=time.monotonic()
    targets=[r for r in summary["clips"] if not r["complete_candidate"]]
    if a.limit is not None and len(targets)>a.limit:
        targets=[targets[i] for i in np.linspace(0,len(targets)-1,a.limit,dtype=int)]
    import torch
    if not torch.cuda.is_available():p.error("CUDA unavailable")
    if not targets:p.error("No unresolved tracks")
    meta=[model_pass(mid,seconds,targets,root,review,out,text,text_hash) for mid,seconds in ((PRIMARY,10),(SECONDARY,15))]
    selected={r["source"] for r in targets}
    stats=Counter();errors=[];reasons=Counter();coverage=Counter();unresolved=[];records=[]
    collection=summary["clips"] if a.all else targets
    for row in collection:
        report=safe(review,row["report"]);original=json.loads(report.read_text());result=original
        if row["source"] in selected:
            verses=[v.copy() for v in original["verses"]]
            boundaries=[b.copy() for b in original["boundaries"]]
            evs=[json.loads(safe(out/"evidence"/k,row["report"]).read_text()) for k in ("primary","secondary")]
            try:
                samples=decode_source(safe(root,row["source"]))
                for ev in evs:
                    if ev.get("errors"):errors.append(dict(source=row["source"],errors=ev["errors"]))
                for r in regions(original):
                    n=r["j"]-r["i"];stats["original_unresolved"]+=n
                    key=f'{r["i"]}:{r["j"]}'
                    if any(key not in ev["regions"] for ev in evs):
                        stats["still_unresolved"]+=n;reasons["model inference error"]+=n;continue
                    items,newcuts=decide_region(r,clip_samples(samples,r),[ev["regions"][key] for ev in evs])
                    for i,item in enumerate(items,r["i"]):
                        if item["recovered"]:
                            verses[i]=item["verse"];stats["recovered"]+=1
                            stats["recovered_single" if n==1 else "recovered_multiverse"]+=1
                        else:
                            stats["still_unresolved"]+=1;reasons[item["why"]]+=1
                            verses[i]["anchored_failure"]=item
                    for i,b in enumerate(newcuts,r["i"]):
                        boundaries[i].update(b)
                result=merge(original,dict(verses=verses,boundaries=boundaries,duration_seconds=original["duration_seconds"]),
                             dict(algorithm=ALGORITHM,models=meta,original_report_sha256=sha(report)))
            except Exception as exc:
                errors.append(dict(source=row["source"],error=str(exc)))
                # Do not write partial inconsistent intervals.
                result=original
        dest=safe(out,row["report"]);write_json(dest,result)
        records.append(dict(row,complete_candidate=result["complete_candidate"]))
        for v in result["verses"]:
            if v["status"]=="candidate_listen_required":coverage[v["ref"]]+=1
            else:unresolved.append(dict(source=row["source"],ref=v["ref"],reasons=v.get("anchored_failure",{}).get("why",v["reasons"])))
    print("Anchored results:",dict(stats))
    print("Remaining reasons:",dict(reasons))
    print(f"Errors: {len(errors)}. All candidates provisional. Prior cuts and audio unchanged.")
    detail=dict(anchored_recovery_counts=dict(stats),anchored_remaining_reasons=dict(reasons),anchored_errors=errors,
                elapsed_anchored_seconds=round(time.monotonic()-started,2))
    if a.all:
        unique=set(coverage)-set(summary["overlapping_refs"])
        updated=dict(summary,**detail);updated.update(clips=records,candidates=len(unique),candidate_occurrences=sum(coverage.values()),
                     missing_candidate_refs=sorted(set(text)-unique),unresolved=unresolved)
        write_json(out/"review-summary.json",updated)
        print(f"{len(unique)}/{len(text)} unique candidates; {len(unresolved)} unresolved mappings.")
    else:
        write_json(out/"anchored-pilot-summary.json",dict(detail,mode="pilot",clips=records,requires_listening_review=True))
    if errors:raise SystemExit(1)

if __name__=="__main__":
    main()
