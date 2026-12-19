#!/usr/bin/env python3
"""Diagnostic: independently verify isolated high-text-match verses at CTC speech gaps."""
import argparse
import json
import math
from pathlib import Path

from align_esperanto_batch import sha
from align_esperanto_ctc import RATE
from audio_index import write_json
from recover_esperanto_anchored import decode_source, interval_check
from recover_esperanto_continuous import (
    PRIMARY, SECONDARY, load_model, inspect_for_model, zero_cross
)
from recover_esperanto_ctc import text_ok, quiet_valley
from recover_esperanto_second_model import short_valley

CANDIDATE = "candidate_listen_required"


def safe(root, rel):
    p = root / rel
    if Path(rel).is_absolute() or not p.resolve().is_relative_to(root) or p.is_symlink():
        raise ValueError(f"Unsafe path: {p}")
    return p


def read(p):
    return json.loads(p.read_text(encoding="utf-8"))


def propose_cut(report, samples, index):
    """Choose only a known cut or a cut within the original adjacent-word gap."""
    vs = report["verses"]
    if index == 0:
        return 0.0, "recording start"
    if index == len(vs):
        return report["duration_seconds"], "recording end"
    prior = report["boundaries"][index-1]["cut_seconds"]
    if prior is not None:
        return prior, "existing cut"
    if vs[index-1]["status"] == CANDIDATE or vs[index]["status"] == CANDIDATE:
        return None, "cannot alter established interval"
    lo, hi = vs[index-1].get("forced_end"), vs[index].get("forced_start")
    if not all(isinstance(t,(float,int)) and math.isfinite(t) for t in (lo,hi)) or not 0 <= lo <= hi <= report["duration_seconds"]:
        return None, "no original acoustic gap"
    valley = quiet_valley(samples,lo,hi) or short_valley(samples,lo,hi)
    if valley is not None and lo <= valley["cut_seconds"] <= hi:
        return valley["cut_seconds"], "original acoustic valley"
    return zero_cross(samples,lo,hi), "original word gap zero crossing"


def supported(checks):
    # Both entirely isolated decodes must recognize both edge words exactly.
    return (len(checks)==2 and all(c.get("text_ok") and c.get("edge_exact")
                and c.get("ratio",0)>=.95 for c in checks)
                and max(c["ratio"] for c in checks)>=.97)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("audio_dir",type=Path)
    p.add_argument("review_dir",type=Path)
    p.add_argument("--output",required=True,type=Path)
    p.add_argument("--limit",type=int,default=20)
    p.add_argument("--text",type=Path,default=Path(__file__).resolve().parent/"inputs/epo_vpl.txt")
    a=p.parse_args()
    root,review,out=[x.resolve() for x in (a.audio_dir,a.review_dir,a.output)]
    if not 1<=a.limit<=300 or out.exists() or out.is_relative_to(root) or out.is_relative_to(review):
        p.error("Choose a new diagnostic JSON path and limit 1–300")
    summary=read(review/"review-summary.json")
    missing=set(summary["missing_candidate_refs"])-set(summary["overlapping_refs"])
    text={}
    for line in a.text.read_text(encoding="utf-8-sig").splitlines():
        book,cv,t=line.split(" ",2)
        text[f"{book} {cv}"]=t
    digest=sha(a.text)
    candidates=[]
    for row in summary["clips"]:
        report_path=safe(review,row["report"])
        report=read(report_path)
        if report["identity"]["source"]!=row["source"] or report["identity"]["text_sha256"]!=digest:
            raise ValueError(f"Stale report: {row['source']}")
        for i,v in enumerate(report["verses"]):
            if v["ref"] in missing and v["status"]!=CANDIDATE and v.get("greedy_similarity",0)>=.95:
                candidates.append((v["greedy_similarity"],row["source"],i,report,report_path))
    tasks=[]; picked=set()
    for sim,source,i,report,rp in sorted(candidates,key=lambda t:(-t[0],t[1],t[2])):
        ref=report["verses"][i]["ref"]
        if ref in picked:continue
        src=safe(root,source)
        if sha(src)!=report["identity"]["audio_sha256"]:
            raise ValueError(f"Changed original recording: {source}")
        samples=decode_source(src)
        start,why_start=propose_cut(report,samples,i)
        end,why_end=propose_cut(report,samples,i+1)
        if start is None or end is None or not 0<=start<end<=report["duration_seconds"]:continue
        # Do not overlap any previous accepted verse.
        if any(v["status"]==CANDIDATE and max(start,v["start"])<min(end,v["end"]) for v in report["verses"]):continue
        tasks.append(dict(source=source,ref=ref,index=i,start=start,end=end,
                          start_basis=why_start,end_basis=why_end,
                          original_similarity=sim,prior_report_sha256=sha(rp),checks=[]))
        picked.add(ref)
        if len(tasks)>=a.limit:break
    print(f"{len(candidates)} high-similarity mappings; {len(tasks)} eligible isolated proposals.",flush=True)
    models=[];errors=[]
    if tasks:
        import torch
        if not torch.cuda.is_available():p.error("CUDA unavailable")
        for mid in (PRIMARY,SECONDARY):
            model,processor,blank,meta=load_model(mid)
            models.append(meta)
            for item in tasks:
                try:
                    samples=decode_source(safe(root,item["source"]))
                    clip=samples[round(item["start"]*RATE):round(item["end"]*RATE)]
                    ev=inspect_for_model(mid,clip,[(item["ref"],text[item["ref"]])],processor,model,blank)
                    check=interval_check(ev,0,0,len(clip)/RATE)
                    check.update(model=mid,text_ok=bool(text_ok(ev["verses"][0])),recognized=ev["verses"][0]["recognized"])
                    item["checks"].append(check)
                except Exception as exc:
                    errors.append(dict(source=item["source"],ref=item["ref"],model=mid,error=str(exc)))
                    torch.cuda.empty_cache()
            del model,processor
            torch.cuda.empty_cache()
    for item in tasks:
        item["supported"]=supported(item["checks"])
        print(item["ref"],"PROPOSED" if item["supported"] else "unresolved",
              [(c.get("ratio"),c.get("edge_exact")) for c in item["checks"]],flush=True)
    total=sum(t["supported"] for t in tasks)
    write_json(out,dict(algorithm="isolated-gap-diagnostic-v1",models=models,proposals=tasks,
        supported=total,errors=errors,requires_listening_review=True))
    print(f"{total}/{len(tasks)} proposals supported; {len(errors)} errors. Diagnostic only; no coverage updated.")

if __name__=="__main__":
    main()
