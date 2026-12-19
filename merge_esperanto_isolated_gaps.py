#!/usr/bin/env python3
"""Integrate supported isolated-gap diagnostics without disturbing previous candidates."""
import argparse
from collections import Counter, defaultdict
import math
from pathlib import Path
import shutil
import tempfile

from align_esperanto_batch import sha
from audio_index import write_json
from pilot_esperanto_isolated_gaps import (
    PRIMARY, SECONDARY, CANDIDATE, read, safe, supported, propose_cut
)
from pilot_esperanto_compact_decode import MODEL_IDS, supported as compact_supported
from recover_esperanto_anchored import decode_source
from recover_esperanto_ctc_batch import merge


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("audio_dir",type=Path)
    p.add_argument("review_dir",type=Path)
    p.add_argument("diagnostic",type=Path)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--text",type=Path,default=Path(__file__).resolve().parent/"inputs/epo_vpl.txt")
    a=p.parse_args()
    root,prior,out=(x.resolve() for x in (a.audio_dir,a.review_dir,a.output))
    if out.exists() or not all(x.is_dir() for x in (root,prior)) or any(
        x.is_relative_to(y) or y.is_relative_to(x)
        for x,y in ((root,prior),(root,out),(prior,out))
    ):
        p.error("Use separate input directories and a new output")
    summary=read(prior/"review-summary.json")
    diagnostic=read(a.diagnostic)
    algorithm=diagnostic["algorithm"]
    compact=algorithm=="compact-decode-diagnostic-v1"
    if not compact and algorithm!="isolated-gap-diagnostic-v1":
        raise ValueError("Unknown diagnostic algorithm")
    model_ids=[m["model"] for m in diagnostic["models"]]
    allowed=[list(MODEL_IDS[:2]),list(MODEL_IDS)] if compact else [[PRIMARY,SECONDARY]]
    if summary["mode"]!="all" or diagnostic["errors"] or model_ids not in allowed:
        raise ValueError("Unexpected or failed diagnostic")
    accept=compact_supported if compact else supported
    recovery_name="exact compact dual-model sequence check" if compact else "isolated-gap dual-model exact-edge check"
    text_hash=sha(a.text)
    corpus={f"{b} {cv}" for b,cv,_ in (
        line.split(" ",2) for line in a.text.read_text(encoding="utf-8-sig").splitlines())}
    missing=set(summary["missing_candidate_refs"])-set(summary["overlapping_refs"])
    selected=defaultdict(list);added=set()
    for item in diagnostic["proposals"]:
        if item["supported"]!=accept(item["checks"]):
            raise ValueError("Diagnostic support decision mismatch")
        if not item["supported"]:continue
        ref=item["ref"]
        if ref not in missing or ref in added or [c["model"] for c in item["checks"]]!=model_ids[:len(item["checks"])]:
            raise ValueError(f"Unexpected supported proposal: {ref}")
        added.add(ref)
        selected[item["source"]].append(item)
    if not added or len(added)!=diagnostic["supported"]:
        raise ValueError("No supported proposals or inconsistent count")
    rows_by_source={r["source"]:r for r in summary["clips"]}
    if not set(selected)<=set(rows_by_source):
        raise ValueError("Unsupported source path")
    changed={}
    for source,items in selected.items():
        rp=safe(prior,rows_by_source[source]["report"])
        old=read(rp)
        src=safe(root,source)
        if (old["identity"]["source"],old["identity"]["audio_sha256"],old["identity"]["text_sha256"])!=(source,sha(src),text_hash):
            raise ValueError(f"Stale alignment or source: {source}")
        old_sha=sha(rp)
        if any(item["prior_report_sha256"]!=old_sha or (compact and item.get("audio_sha256")!=old["identity"]["audio_sha256"]) for item in items):
            raise ValueError(f"Diagnostic not based on current prior report: {source}")
        samples=decode_source(src)
        verses=[dict(v) for v in old["verses"]]
        boundaries=[dict(b) for b in old["boundaries"]]
        for item in items:
            i=item["index"]
            v=verses[i]
            if v["ref"]!=item["ref"] or v["status"]==CANDIDATE or v.get("greedy_similarity",0)<.95:
                raise ValueError(f"Proposal reference/status mismatch: {item['ref']}")
            for j,key,basis in ((i,"start","start_basis"),(i+1,"end","end_basis")):
                cut,why=propose_cut(old,samples,j)
                if cut!=item[key] or why!=item[basis]:
                    raise ValueError(f"Proposed cut cannot be reproduced: {item['ref']} {key}")
                if 0<j<len(verses):
                    b=boundaries[j-1]
                    if b["cut_seconds"] is not None and b["cut_seconds"]!=cut:
                        raise ValueError("Conflicting shared cut")
                    if b["cut_seconds"] is None:
                        b.update(cut_seconds=cut,reason="independently isolated dual-model gap",
                                 cut_basis=why)
            start,end=item["start"],item["end"]
            if not all(isinstance(t,(int,float)) and math.isfinite(t) for t in (start,end)) or not 0<=start<end<=old["duration_seconds"]:
                raise ValueError(f"Invalid proposal: {item['ref']}")
            verses[i]=dict(v,status=CANDIDATE,start=start,end=end,reasons=[],
                           recovery=recovery_name,
                           isolated_checks=item["checks"])
            verses[i].pop("anchored_failure",None)
        previous_end=0
        for v in verses:
            if v["status"]==CANDIDATE:
                if not previous_end<=v["start"]<v["end"]<=old["duration_seconds"]:
                    raise ValueError(f"Overlapping candidate intervals: {source}")
                previous_end=v["end"]
        changed[source]=merge(old,dict(verses=verses,boundaries=boundaries),
            dict(algorithm="compact-decode-merge-v1" if compact else "isolated-gap-merge-v1",models=diagnostic["models"],
                 prior_report_sha256=old_sha,diagnostic_sha256=sha(a.diagnostic),
                 recovered=[v["ref"] for v in items],requires_listening_review=True))
    before,after,reasons=Counter(),Counter(),Counter()
    rows=[];unresolved=[]
    for row in summary["clips"]:
        original=read(safe(prior,row["report"]))
        if (original["identity"]["source"],original["identity"]["text_sha256"])!=(row["source"],text_hash):
            raise ValueError(f"Stale report: {row['source']}")
        report=changed.get(row["source"],original)
        before.update(v["ref"] for v in original["verses"] if v["status"]==CANDIDATE)
        rows.append(dict(row,complete_candidate=report["complete_candidate"]))
        for v in report["verses"]:
            if v["status"]==CANDIDATE:after[v["ref"]]+=1
            else:
                why=v.get("anchored_failure",{}).get("why",v["reasons"])
                unresolved.append(dict(source=row["source"],ref=v["ref"],reasons=why))
                reasons.update(why if isinstance(why,list) else [why])
    overlaps=set(summary["overlapping_refs"])
    previous,unique=set(before)-overlaps,set(after)-overlaps
    if len(previous)!=summary["candidates"] or corpus-previous!=set(summary["missing_candidate_refs"]) or unique-previous!=added or not previous<=unique:
        raise ValueError("Coverage changed unexpectedly")
    updated=dict(summary,clips=rows,candidates=len(unique),candidate_occurrences=sum(after.values()),
        missing_candidate_refs=sorted(corpus-unique),unresolved=unresolved,unresolved_reasons=dict(reasons))
    updated["compact_decode_recovery" if compact else "isolated_gap_recovery"]=dict(
        models=diagnostic["models"],added=sorted(added),proposals=len(diagnostic["proposals"]),
        diagnostic_sha256=sha(a.diagnostic),requires_listening_review=True)
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as td:
        temp=Path(td)/"merged"
        shutil.copytree(prior,temp)
        for source,report in changed.items():
            write_json(safe(temp,rows_by_source[source]["report"]),report)
        shutil.copy2(a.diagnostic,temp/("compact-decode-evidence.json" if compact else "isolated-gap-evidence.json"))
        write_json(temp/"review-summary.json",updated)
        temp.rename(out)
    print(f"{len(unique)}/{len(corpus)} unique candidates; {len(added)} added; {len(corpus-unique)} missing.")
    print("Prior candidate intervals and source audio unchanged. All results provisional.")

if __name__=="__main__":
    main()
