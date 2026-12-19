#!/usr/bin/env python3
"""Recover verse intervals in continuous speech, with two independent isolated checks.

Never invent a boundary or move an established cut. A cut without a quiet valley
must lie inside the intersection of two acoustic word gaps, at a zero crossing.
After proposing intervals, re-decode the actual isolated PCM with both models.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import shutil
import tempfile

import numpy as np
from align_esperanto_batch import sha
from align_esperanto_ctc import MODEL as PRIMARY, RATE, STRIDE
from audio_index import write_json
from recover_esperanto_anchored import regions, decode_source, clip_samples, inspect_region, interval_check
from recover_esperanto_ctc import quiet_valley, text_ok
from recover_esperanto_ctc_batch import safe, merge
from recover_esperanto_second_model import MODEL as SECONDARY, edge_matches, short_valley
from pilot_esperanto_mms import MODEL as MMS, load_mms, inspect_mms

CANDIDATE="candidate_listen_required"
MODEL_PAIRS={
    "primary-secondary":(PRIMARY,SECONDARY),
    "primary-mms":(PRIMARY,MMS),
    "secondary-mms":(SECONDARY,MMS),
}

def read(p):
    return json.loads(p.read_text(encoding="utf-8"))

def zero_cross(samples,lo,hi):
    """Choose a low-discontinuity sample inside a real shared acoustic gap."""
    a=max(0,math.ceil(lo*RATE))
    b=min(len(samples)-1,math.floor(hi*RATE))
    if b-a<round(.015*RATE):return None
    segment=samples[a:b+1]
    crossings=np.flatnonzero((segment[:-1]<=0)&(segment[1:]>=0) | (segment[:-1]>=0)&(segment[1:]<=0))
    if not len(crossings):return None
    target=(a+b)/2
    samples_indices=a+crossings
    # Prefer the crossing nearest the gap midpoint; never search beyond the gap.
    for i in sorted(samples_indices,key=lambda x:abs(x-target)):
        cut=round(float(i)/RATE,6)
        if lo<=cut<=hi:return cut
    return None

def propose_region(r,samples,evs):
    refs=r["refs"];rows=[ev["verses"] for ev in evs]
    if any([v["ref"] for v in row]!=refs for row in rows):raise ValueError("Wrong region references")
    cuts=[0.0];details=[]
    for i in range(len(refs)-1):
        left=[row[i]["forced_end"] for row in rows]
        right=[row[i+1]["forced_start"] for row in rows]
        lo,hi=max(left),min(right)
        # Each side of the joint must be independently recognized by at least
        # one model, and all four verse hypotheses must have acoustic support.
        edge_ok=(any(edge_matches(row[i],"right") for row in rows) and
                 any(edge_matches(row[i+1],"left") for row in rows))
        neighbors=all(text_ok(row[i]) and text_ok(row[i+1]) for row in rows)
        timing=max(left)-min(left)<=.12 and max(right)-min(right)<=.12
        cut=None;reason="no jointly supported acoustic interval"
        if timing and edge_ok and neighbors and hi>=lo:
            valley=quiet_valley(samples,lo,hi) or short_valley(samples,lo,hi)
            if valley:
                cut=valley["cut_seconds"];reason="dual-model quiet gap"
            else:
                cut=zero_cross(samples,lo,hi)
                if cut is not None:reason="dual-model continuous-speech cut"
        if cut is not None and not lo<=cut<=hi:cut=None
        cuts.append(cut)
        details.append(dict(after=refs[i],before=refs[i+1],
            cut_seconds=None if cut is None else round(r["start"]+cut,6),
            reason=reason,common_gap_seconds=round(hi-lo,3),timing_agrees=bool(timing),
            edge_agrees=bool(edge_ok),neighbor_text_ok=bool(neighbors)))
    cuts.append(r["end"]-r["start"])
    proposed=[]
    for i,ref in enumerate(refs):
        a,b=cuts[i:i+2]
        if a is None or b is None or b<=a:continue
        preliminary=[interval_check(ev,i,a,b) for ev in evs]
        if not all(text_ok(row[i]) for row in rows) or not all(c["ratio"]>=.85 for c in preliminary) or not any(c["edge_exact"] for c in preliminary):
            continue
        start,end=round(r["start"]+a,6),round(r["start"]+b,6)
        v=dict(rows[1][i],start=start,end=end,proposed_checks=preliminary)
        for key in ("forced_start","forced_end"):v[key]=round(v[key]+r["start"],3)
        proposed.append(dict(index=r["i"]+i,region_index=i,verse=v,
            boundary_indices=[r["i"]+j for j in (i-1,i) if 0<=j<len(details)]))
    return proposed,details

def isolated_supported(checks):
    return (len(checks)==2 and all(c.get("text_ok") and c.get("ratio",0)>=.90 for c in checks)
            and max(c["ratio"] for c in checks)>=.95 and any(c["edge_exact"] for c in checks))

def load_model(model_id):
    if model_id==MMS:return load_mms(offline=True)
    import torch,transformers
    from transformers import AutoModelForCTC,AutoProcessor
    model=AutoModelForCTC.from_pretrained(model_id,local_files_only=True,trust_remote_code=False).eval().cuda()
    revision=model.config._commit_hash
    if not revision:raise ValueError("Unknown model revision")
    processor=AutoProcessor.from_pretrained(model_id,revision=revision,local_files_only=True,trust_remote_code=False)
    blank=model.config.pad_token_id
    if blank!=processor.tokenizer.pad_token_id or model.config.inputs_to_logits_ratio!=STRIDE:
        raise ValueError("Unexpected model blank/stride")
    meta=dict(model=model_id,revision=revision,chunk_seconds=15,torch=str(torch.__version__),transformers=transformers.__version__)
    return model,processor,blank,meta

def inspect_for_model(model_id,samples,expected,processor,model,blank):
    if model_id==MMS:
        _,evidence=inspect_mms(samples,expected,model,processor,blank)
        return evidence
    return inspect_region(samples,expected,processor,model,blank,15)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("audio_dir",type=Path);p.add_argument("review_dir",type=Path)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--text",type=Path,default=Path(__file__).resolve().parent/"inputs/epo_vpl.txt")
    p.add_argument("--book",help="Restrict to one reference book code, e.g. MAT")
    p.add_argument("--pair",choices=tuple(MODEL_PAIRS),default="primary-secondary",help="MMS pairs are for noncommercial use only; require cached FP32 model")
    choice=p.add_mutually_exclusive_group(required=True)
    choice.add_argument("--limit",type=int);choice.add_argument("--all",action="store_true")
    a=p.parse_args()
    pair=MODEL_PAIRS[a.pair]
    root,review,out=[x.resolve() for x in (a.audio_dir,a.review_dir,a.output)]
    dirs=(root,review,out)
    if out.exists() or any(x.is_relative_to(y) or y.is_relative_to(x) for i,x in enumerate(dirs) for y in dirs[i+1:]):
        p.error("Separate new output required")
    if a.limit is not None and a.limit<1:p.error("Positive limit required")
    summary=read(review/"review-summary.json")
    if summary["mode"]!="all":raise ValueError("Full previous review required")
    corpus={}
    for line in a.text.read_text(encoding="utf-8-sig").splitlines():
        b,cv,t=line.split(" ",2);corpus[f"{b} {cv}"]=t
    text_hash=sha(a.text)
    tasks=[]
    for row in summary["clips"]:
        if row["complete_candidate"]:continue
        path=safe(review,row["report"]);old=read(path)
        if (old["identity"]["source"],old["identity"]["text_sha256"])!=(row["source"],text_hash):
            raise ValueError(f"Stale report: {row['source']}")
        rs=list(regions(old))
        if a.book:rs=[r for r in rs if all(ref.split()[0]==a.book for ref in r["refs"])]
        # Target regions with at least one known transcript match.
        if MMS not in pair:
            rs=[r for r in rs if any(v.get("greedy_similarity",0)>=.85 for v in old["verses"][r["i"]:r["j"]])]
        if not rs:continue
        tasks.append(dict(row=row,old=old,report_sha256=sha(path),regions=rs))
    if a.limit is not None and len(tasks)>a.limit:
        tasks=[tasks[i] for i in np.linspace(0,len(tasks)-1,a.limit,dtype=int)]
    if not tasks:p.error("No eligible unresolved regions")
    for t in tasks:
        if sha(safe(root,t["row"]["source"]))!=t["old"]["identity"]["audio_sha256"]:
            raise ValueError(f"Changed audio: {t['row']['source']}")
    print(f"{len(tasks)} recordings; {sum(len(t['regions']) for t in tasks)} targeted regions",flush=True)
    import torch
    if not torch.cuda.is_available():p.error("CUDA unavailable")
    evidence={};models=[];errors=[]
    for mid in pair:
        model,processor,blank,meta=load_model(mid);models.append(meta)
        ev={}
        for j,t in enumerate(tasks,1):
            source=t["row"]["source"]
            try:
                samples=decode_source(safe(root,source))
                for r in t["regions"]:
                    key=(source,r["i"],r["j"])
                    try:
                        ev[key]=inspect_for_model(mid,clip_samples(samples,r),[(ref,corpus[ref]) for ref in r["refs"]],processor,model,blank)
                    except Exception as exc:
                        errors.append(dict(source=source,region=r["refs"],model=mid,stage="regional",error=str(exc)))
                        torch.cuda.empty_cache()
            except Exception as exc:errors.append(dict(source=source,model=mid,stage="decode",error=str(exc)))
            print(f"[regional {len(models)} {j}/{len(tasks)}] {Path(source).name}",flush=True)
        evidence[mid]=ev
        del model,processor
        torch.cuda.empty_cache()
    grouped={};boundary_sets={}
    for t in tasks:
        source=t["row"]["source"];samples=decode_source(safe(root,source));items=[];bd={}
        for r in t["regions"]:
            key=(source,r["i"],r["j"])
            if any(key not in evidence[mid] for mid in pair):continue
            candidates,details=propose_region(r,clip_samples(samples,r),[evidence[mid][key] for mid in pair])
            for i,b in enumerate(details,r["i"]):bd[i]=b
            for candidate in candidates:
                candidate["checks"]=[];items.append(candidate)
        if items:grouped[source]=items;boundary_sets[source]=bd
    evidence.clear()
    print(f"{sum(map(len,grouped.values()))} proposed intervals; now independently re-decoding each isolated slice",flush=True)
    if grouped:
        for mid,expected_meta in zip(pair,models):
            model,processor,blank,meta=load_model(mid)
            if meta!=expected_meta:raise ValueError("Model changed between passes")
            for j,(source,items) in enumerate(grouped.items(),1):
                try:
                    samples=decode_source(safe(root,source))
                    for item in items:
                        v=item["verse"];ref=v["ref"]
                        try:
                            clip=samples[round(v["start"]*RATE):min(len(samples),round(v["end"]*RATE))]
                            if not len(clip):raise ValueError("Empty interval")
                            ev=inspect_for_model(mid,clip,[(ref,corpus[ref])],processor,model,blank)
                            isolated=ev["verses"][0]
                            c=interval_check(ev,0,0,len(clip)/RATE)
                            c.update(model=mid,text_ok=bool(text_ok(isolated)),recognized=isolated["recognized"])
                            item["checks"].append(c)
                        except Exception as exc:
                            item["checks"].append(dict(model=mid,error=str(exc)))
                            errors.append(dict(source=source,ref=ref,model=mid,stage="isolated",error=str(exc)))
                            torch.cuda.empty_cache()
                except Exception as exc:errors.append(dict(source=source,model=mid,stage="decode isolated",error=str(exc)))
                print(f"[isolated {mid.rsplit('/',1)[-1]} {j}/{len(grouped)}] {Path(source).name}",flush=True)
            del model,processor
            torch.cuda.empty_cache()
    changed={};counts=Counter()
    for t in tasks:
        source=t["row"]["source"];old=t["old"]
        vs=[v.copy() for v in old["verses"]];bs=[b.copy() for b in old["boundaries"]]
        chosen=[];used_cuts=set()
        for item in grouped.get(source,[]):
            if not isolated_supported(item["checks"]):continue
            i=item["index"]
            v=dict(item["verse"],status=CANDIDATE,reasons=[],recovery="dual-model continuous speech with isolated checks",
                   isolated_checks=item["checks"])
            vs[i]=v;chosen.append(v["ref"]);used_cuts.update(item["boundary_indices"])
        if chosen:
            for i in used_cuts:
                detail=boundary_sets[source][i]
                if detail["cut_seconds"] is None:raise ValueError("Accepted interval has missing cut")
                bs[i].update(detail)
                counts[detail["reason"]]+=1
            counts["recovered_mappings"]+=len(chosen)
            changed[source]=merge(old,dict(verses=vs,boundaries=bs),
                dict(algorithm="continuous-dual-isolated-v1",models=models,prior_report_sha256=t["report_sha256"],recovered=chosen))
        print(f"{Path(source).name}: {len(chosen)} recovered",flush=True)
    coverage=Counter();unresolved=[];reasons=Counter();rows=[]
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as td:
        tmp=Path(td)
        for row in summary["clips"]:
            src=safe(review,row["report"]);dest=safe(tmp,row["report"])
            report=changed.get(row["source"]) or read(src)
            if row["source"] in changed:write_json(dest,report)
            else:
                dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dest)
            rows.append(dict(row,complete_candidate=report["complete_candidate"]))
            for v in report["verses"]:
                if v["status"]==CANDIDATE:coverage[v["ref"]]+=1
                else:
                    why=v.get("anchored_failure",{}).get("why",v["reasons"])
                    unresolved.append(dict(source=row["source"],ref=v["ref"],reasons=why))
                    reasons.update(why if isinstance(why,list) else [why])
        unique=set(coverage)-set(summary["overlapping_refs"])
        missing=sorted(set(corpus)-unique)
        if not set(missing)<=set(summary["missing_candidate_refs"]):raise ValueError("Prior coverage lost")
        updated=dict(summary,clips=rows,candidates=len(unique),candidate_occurrences=sum(coverage.values()),
                     missing_candidate_refs=missing,unresolved=unresolved,unresolved_reasons=dict(reasons),
                     continuous_recovery=dict(models=models,pair=a.pair,counts=dict(counts),errors=errors,book=a.book,limit=a.limit))
        write_json(tmp/"continuous-evidence.json",dict(models=models,proposals=grouped,boundaries=boundary_sets,requires_listening_review=True))
        write_json(tmp/"review-summary.json",updated)
        tmp.rename(out)
    print(f"{len(unique)}/{len(corpus)} candidates; {len(unique)-summary['candidates']} additional unique references; {len(errors)} inference errors.")
    print("Recovery counts:",dict(counts))
    print("Old audio, established cuts, and prior reports unchanged. Results provisional, not human-certified.")
    if errors:raise SystemExit(1)

if __name__=="__main__":
    main()
