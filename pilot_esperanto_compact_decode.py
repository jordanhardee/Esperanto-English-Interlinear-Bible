#!/usr/bin/env python3
"""Diagnostic: exact complete character sequences, ignoring only word delimiters."""
import argparse
import difflib
from pathlib import Path

from align_esperanto_batch import sha
from align_esperanto_ctc import RATE
from audio_index import write_json
from pilot_esperanto_isolated_gaps import read, safe, propose_cut, CANDIDATE
from recover_esperanto_anchored import decode_source
from recover_esperanto_continuous import PRIMARY, SECONDARY, MMS, load_model, inspect_for_model
from recover_esperanto_ctc import text_ok

MODEL_IDS=(PRIMARY,SECONDARY,MMS)

def whole_decode(ev, tokenizer):
    """Collapse the ENTIRE independent CTC frame stream, with no forced-span trimming."""
    raw=[]
    last=None
    for token in ev["frames"]:
        if token!=last and token!=ev["blank"]:
            raw.append(token)
        last=token
    delim=ev["delimiter"]
    heard=[i for i in raw if i!=delim]
    target=[i for i in ev["targets"][0] if i!=delim]
    return dict(compact_exact=bool(target and heard==target),
                compact_similarity=round(difflib.SequenceMatcher(None,target,heard,autojunk=False).ratio(),4),
                whole_recognized=tokenizer.decode(raw,group_tokens=False),
                text_ok=bool(text_ok(ev["verses"][0])))

def vote(c):
    return c.get("compact_exact") is True and c.get("text_ok") is True

def supported(checks):
    return len({c["model"] for c in checks if vote(c)})>=2

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("audio_dir",type=Path)
    p.add_argument("review_dir",type=Path)
    p.add_argument("previous_diagnostic",type=Path)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--limit",type=int,default=300)
    p.add_argument("--text",type=Path,default=Path(__file__).resolve().parent/"inputs/epo_vpl.txt")
    a=p.parse_args()
    root,review,out=[x.resolve() for x in (a.audio_dir,a.review_dir,a.output)]
    if out.exists() or out.is_relative_to(root) or out.is_relative_to(review) or not 1<=a.limit<=300:
        p.error("Use a new diagnostic path and a limit of 1–300")
    summary=read(review/"review-summary.json")
    previous=read(a.previous_diagnostic)
    if previous["algorithm"]!="isolated-gap-diagnostic-v1":raise ValueError("Unexpected diagnostic")
    text={}
    for line in a.text.read_text(encoding="utf-8-sig").splitlines():
        b,cv,t=line.split(" ",2)
        text[f"{b} {cv}"]=t
    digest=sha(a.text)
    missing=set(summary["missing_candidate_refs"])-set(summary["overlapping_refs"])
    rows={r["source"]:r for r in summary["clips"]}
    tasks=[];samples_by_source={}
    for item in previous["proposals"]:
        if item["ref"] not in missing or item["supported"]:continue
        src= safe(root,item["source"])
        rp=safe(review,rows[item["source"]]["report"])
        old=read(rp)
        if (old["identity"]["source"],old["identity"]["audio_sha256"],old["identity"]["text_sha256"])!=(item["source"],sha(src),digest):
            raise ValueError(f"Stale source report: {item['source']}")
        i=item["index"];v=old["verses"][i]
        if v["ref"]!=item["ref"] or v["status"]==CANDIDATE:continue
        if item["source"] not in samples_by_source:
            samples_by_source[item["source"]]=decode_source(src)
        samples=samples_by_source[item["source"]]
        start,why_start=propose_cut(old,samples,i)
        end,why_end=propose_cut(old,samples,i+1)
        if start is None or end is None or not 0<=start<end<=old["duration_seconds"]:continue
        if any(v["status"]==CANDIDATE and max(start,v["start"])<min(end,v["end"]) for v in old["verses"]):continue
        tasks.append(dict(source=item["source"],ref=item["ref"],index=i,start=start,end=end,
            start_basis=why_start,end_basis=why_end,prior_report_sha256=sha(rp),
            audio_sha256=old["identity"]["audio_sha256"],checks=[]))
        if len(tasks)>=a.limit:break
    print(f"{len(tasks)} previous rejected proposals to recheck.",flush=True)
    import torch
    if not torch.cuda.is_available():p.error("CUDA unavailable")
    models=[];errors=[]
    for mid in MODEL_IDS:
        # MMS is useful only as a tiebreaker when exactly one earlier model agrees.
        selected=tasks if mid!=MMS else [
            t for t in tasks if sum(vote(c) for c in t["checks"])==1]
        if not selected:continue
        model,processor,blank,meta=load_model(mid)
        models.append(meta)
        for t in selected:
            try:
                samples=samples_by_source[t["source"]]
                clip=samples[round(t["start"]*RATE):round(t["end"]*RATE)]
                ev=inspect_for_model(mid,clip,[(t["ref"],text[t["ref"]])],processor,model,blank)
                t["checks"].append(dict(model=mid,**whole_decode(ev,processor.tokenizer)))
            except Exception as exc:
                errors.append(dict(source=t["source"],ref=t["ref"],model=mid,error=str(exc)))
                torch.cuda.empty_cache()
        del model,processor
        torch.cuda.empty_cache()
        print(f"{mid}: {len(selected)} intervals checked",flush=True)
    for t in tasks:
        t["supported"]=supported(t["checks"])
        print(t["ref"],"PROPOSED" if t["supported"] else "unresolved",
              [(c["compact_similarity"],c["compact_exact"]) for c in t["checks"]],flush=True)
    total=sum(t["supported"] for t in tasks)
    write_json(out,dict(algorithm="compact-decode-diagnostic-v1",models=models,
                        proposals=tasks,supported=total,errors=errors,requires_listening_review=True))
    print(f"{total}/{len(tasks)} supported; {len(errors)} errors. No prior results changed.")

if __name__=="__main__":
    main()
