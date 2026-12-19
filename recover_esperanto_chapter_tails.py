#!/usr/bin/env python3
"""Recover short chapter endings omitted from source filenames.

This is a source-range correction, not ordinary unresolved-boundary recovery.
It may supersede a previous terminal candidate that included the unlabelled
verse(s). Original audio, filenames and reports are never changed.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import shutil
import tempfile

from align_esperanto_batch import sha
from align_esperanto_ctc import RATE
from audio_index import write_json
from recover_esperanto_anchored import decode_source, clip_samples, interval_check
from recover_esperanto_ctc import text_ok
from recover_esperanto_ctc_batch import safe
from recover_esperanto_continuous import (MODEL_PAIRS,load_model,inspect_for_model,
                                           propose_region,isolated_supported)

CANDIDATE="candidate_listen_required"

def read(p):
    return json.loads(p.read_text(encoding="utf-8"))

def discover_tails(corpus,reports,missing,max_tail=2):
    chapters=defaultdict(list)
    for ref in corpus:chapters[ref.split(":")[0]].append(ref)
    mapped={v["ref"] for _,r in reports for v in r["verses"]}
    unmapped=set(missing)-mapped
    targets=[];deferred=[]
    for ch,refs in chapters.items():
        absent=[ref for ref in refs if ref in unmapped]
        if not absent:continue
        if len(absent)>max_tail or not len(absent)<len(refs) or refs[-len(absent):]!=absent:
            deferred.extend(absent);continue
        last=refs[-len(absent)-1]
        choices=[(row,r) for row,r in reports if r["verses"][-1]["ref"]==last and row["source"]]
        if len(choices)!=1:
            deferred.extend(absent);continue
        row,old=choices[0]
        if not all(v["ref"].split(":")[0]==ch for v in old["verses"]):
            deferred.extend(absent);continue
        # Re-evaluate the last two labelled verses at minimum. Use an earlier
        # established high-similarity candidate as an anchor if available.
        cuts=[0.0]+[b["cut_seconds"] for b in old["boundaries"]]
        n=len(old["verses"]);i=0
        for j in range(1,max(0,n-2)+1):
            previous=old["verses"][j-1]
            if cuts[j] is not None and previous["status"]==CANDIDATE and previous.get("greedy_similarity",0)>=.90:
                i=j
        expanded=[v["ref"] for v in old["verses"][i:]]+absent
        targets.append(dict(row=row,old=old,added=absent,
            region=dict(i=i,j=n+len(absent),refs=expanded,start=cuts[i],end=old["duration_seconds"])))
    return targets,deferred

def accept_extension(task,proposals,details,models,old_hash,resolutions):
    old=task["old"];r=task["region"];source=task["row"]["source"]
    accepted={p["index"]:dict(p["verse"],status=CANDIDATE,reasons=[],
                   recovery="dual-model chapter-tail range correction",isolated_checks=p["checks"])
              for p in proposals if isolated_supported(p["checks"])}
    n=len(old["verses"])
    required=set(range(n,r["j"]))
    required.update(i for i,v in enumerate(old["verses"]) if i>=r["i"] and v["status"]==CANDIDATE)
    if not required<=set(accepted):return None
    for i in accepted:
        ref=accepted[i]["ref"]
        selected=resolutions.get(ref)
        if selected and selected["source"]==source:
            # Preserve previously resolved overlap intervals.
            if (accepted[i]["start"],accepted[i]["end"])!=(selected["start"],selected["end"]):
                return None
    # Every added verse and every previous candidate in the re-evaluated tail
    # passed both isolated checks. Earlier intervals remain byte-for-byte equal.
    verses=[v.copy() for v in old["verses"][:r["i"]]]
    boundaries=[b.copy() for b in old["boundaries"][:r["i"]]]
    used=set()
    for p in proposals:
        if p["index"] in accepted:used.update(p["boundary_indices"])
    for i,d in enumerate(details,r["i"]):
        boundaries.append(dict(d,cut_seconds=d["cut_seconds"] if i in used else None))
    for i in range(r["i"],r["j"]):
        if i in accepted:verses.append(accepted[i])
        elif i<n:
            v=dict(old["verses"][i],status="unresolved",start=None,end=None,
                   reasons=["expanded chapter tail not fully resolved"])
            v.pop("anchored_failure",None)
            verses.append(v)
        else:raise ValueError("Unvalidated added reference")
    if len(boundaries)!=len(verses)-1:raise ValueError("Boundary count mismatch")
    audit=dict(algorithm="chapter-tail-extension-v1",models=models,prior_report_sha256=old_hash,
               original_filename=Path(source).name,added_refs=task["added"],
               superseded_terminal_rows=old["verses"][r["i"]:],
               expanded_refs=r["refs"],anchor_seconds=r["start"],
               requires_listening_review=True)
    return dict(old,verses=verses,boundaries=boundaries,chapter_tail_repair=audit,
                complete_candidate=all(v["status"]==CANDIDATE for v in verses))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("audio_dir",type=Path);p.add_argument("review_dir",type=Path)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--text",type=Path,default=Path(__file__).resolve().parent/"inputs/epo_vpl.txt")
    p.add_argument("--pair",choices=tuple(MODEL_PAIRS),default="primary-secondary")
    a=p.parse_args()
    root,review,out=[x.resolve() for x in (a.audio_dir,a.review_dir,a.output)]
    dirs=(root,review,out)
    if out.exists() or any(x.is_relative_to(y) or y.is_relative_to(x) for i,x in enumerate(dirs) for y in dirs[i+1:]):
        p.error("Choose a new separate output directory")
    summary=read(review/"review-summary.json")
    if summary["mode"]!="all":raise ValueError("Full corpus report required")
    corpus={}
    for line in a.text.read_text(encoding="utf-8-sig").splitlines():
        b,cv,t=line.split(" ",2);corpus[f"{b} {cv}"]=t
    text_hash=sha(a.text)
    reports=[]
    for row in summary["clips"]:
        old=read(safe(review,row["report"]))
        if (old["identity"]["source"],old["identity"]["text_sha256"])!=(row["source"],text_hash):
            raise ValueError(f"Stale report: {row['source']}")
        reports.append((row,old))
    tasks,deferred=discover_tails(corpus,reports,summary["missing_candidate_refs"])
    print(f"{len(tasks)} short chapter tails, {sum(len(t['added']) for t in tasks)} unmapped references to test; {len(deferred)} deferred unmapped references",flush=True)
    if not tasks:p.error("No short unmapped chapter tails")
    for t in tasks:
        src=safe(root,t["row"]["source"])
        if sha(src)!=t["old"]["identity"]["audio_sha256"]:raise ValueError(f"Changed source: {src}")
        t["hash"]=sha(safe(review,t["row"]["report"]))
    import torch
    if not torch.cuda.is_available():p.error("CUDA unavailable")
    pair=MODEL_PAIRS[a.pair];models=[];evidence={};errors=[]
    for mid in pair:
        model,processor,blank,meta=load_model(mid);models.append(meta);ev={}
        for t in tasks:
            source=t["row"]["source"];r=t["region"]
            try:
                clip=clip_samples(decode_source(safe(root,source)),r)
                ev[source]=inspect_for_model(mid,clip,[(ref,corpus[ref]) for ref in r["refs"]],processor,model,blank)
            except Exception as exc:
                errors.append(dict(source=source,model=mid,stage="expanded",error=str(exc)))
                torch.cuda.empty_cache()
            print(f"{mid.rsplit('/',1)[-1]} | {Path(source).name} + {t['added']}",flush=True)
        evidence[mid]=ev
        del model,processor
        torch.cuda.empty_cache()
    grouped={};details={}
    for t in tasks:
        source=t["row"]["source"];r=t["region"]
        if any(source not in evidence[mid] for mid in pair):continue
        clip=clip_samples(decode_source(safe(root,source)),r)
        proposed,bds=propose_region(r,clip,[evidence[mid][source] for mid in pair])
        for item in proposed:item["checks"]=[]
        grouped[source]=proposed;details[source]=bds
    print(f"{sum(map(len,grouped.values()))} proposed expanded-tail intervals; verify isolated speech",flush=True)
    for mid,expected_meta in zip(pair,models):
        model,processor,blank,meta=load_model(mid)
        if meta!=expected_meta:raise ValueError("Model changed between passes")
        for source,items in grouped.items():
            samples=decode_source(safe(root,source))
            for item in items:
                v=item["verse"];ref=v["ref"]
                try:
                    clip=samples[round(v["start"]*RATE):min(len(samples),round(v["end"]*RATE))]
                    ev=inspect_for_model(mid,clip,[(ref,corpus[ref])],processor,model,blank)
                    c=interval_check(ev,0,0,len(clip)/RATE)
                    c.update(model=mid,text_ok=bool(text_ok(ev["verses"][0])),recognized=ev["verses"][0]["recognized"])
                    item["checks"].append(c)
                except Exception as exc:
                    item["checks"].append(dict(model=mid,error=str(exc)))
                    errors.append(dict(source=source,ref=ref,model=mid,stage="isolated",error=str(exc)))
                    torch.cuda.empty_cache()
        del model,processor
        torch.cuda.empty_cache()
    changed={};audit=[];new_refs=set()
    for t in tasks:
        source=t["row"]["source"];items=grouped.get(source,[]);r=t["region"]
        result=accept_extension(t,items,details.get(source,[]),models,t["hash"],summary.get("resolved_overlaps",{}))
        if result:
            changed[source]=result;new_refs.update(t["added"])
            print(f"ACCEPT {Path(source).name}: +{len(t['added'])} missing references",flush=True)
        else:
            proposed={p["verse"]["ref"]:p for p in items}
            print(f"UNRESOLVED {Path(source).name}: {t['added']}",flush=True)
            for ref in t["added"]:
                matching=[next((v for v in evidence[mid].get(source,{}).get("verses",[]) if v["ref"]==ref),{}) for mid in pair]
                print(" ",ref,"similarity:",[v.get("greedy_similarity") for v in matching],"isolated:",proposed.get(ref,{}).get("checks",[]),flush=True)
        audit.append(dict(source=source,added=t["added"],integrated=bool(result),region=r,proposal=items,
                          boundaries=details.get(source,[]),prior_report_sha256=t["hash"]))
    rows=[];coverage=Counter();unresolved=[];reasons=Counter()
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as td:
        tmp=Path(td)
        for row,old in reports:
            src=safe(review,row["report"]);dest=safe(tmp,row["report"])
            report=changed.get(row["source"],old)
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
            chapter_tail_recovery=dict(models=models,pair=a.pair,added_refs=sorted(new_refs),errors=errors,
                                       inherited=summary.get("chapter_tail_recovery")))
        write_json(tmp/"chapter-tail-evidence.json",dict(models=models,results=audit,errors=errors,provisional=True))
        write_json(tmp/"review-summary.json",updated)
        tmp.rename(out)
    print(f"{len(unique)}/{len(corpus)} candidates; {len(unique)-summary['candidates']} additional unique references; "
          f"{len(new_refs)} added chapter-ending references; {len(errors)} errors.")
    print("Original source files and prior reports unchanged. Corrected terminal intervals documented. All provisional.")
    if errors:raise SystemExit(1)

if __name__=="__main__":
    main()
