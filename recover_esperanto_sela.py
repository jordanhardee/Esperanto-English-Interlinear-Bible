#!/usr/bin/env python3
"""Targeted dual-model recovery of unresolved regions with a possible omitted terminal Sela."""
import argparse
from collections import Counter
from itertools import combinations
import json
from pathlib import Path
import re
import shutil
import tempfile

import numpy as np
from align_esperanto import words
from align_esperanto_batch import sha
from align_esperanto_ctc import MODEL as PRIMARY, RATE, STRIDE, acoustic_scores, analyze, tokenize
from audio_index import write_json
from recover_esperanto_anchored import regions, decode_source, clip_samples, interval_check
from recover_esperanto_ctc import quiet_valley, text_ok
from recover_esperanto_ctc_batch import safe, merge
from recover_esperanto_second_model import MODEL as SECONDARY, edge_matches, short_valley

CANDIDATE = "candidate_listen_required"
TERMINAL = re.compile(r"\s+Sela\.?$", re.I)

def read(p):
    return json.loads(p.read_text(encoding="utf-8"))

def hypotheses(refs, text):
    options = [ref for ref in refs if TERMINAL.search(text[ref])]
    if not options or len(options)>4:
        return []
    return [tuple(s) for n in range(1,len(options)+1) for s in combinations(options,n)]

def variant_text(refs,text,omitted):
    return [(ref,TERMINAL.sub("",text[ref]) if ref in omitted else text[ref]) for ref in refs]

def evaluate(samples,refs,text,variants,processor,model,blank):
    lp,centers=acoustic_scores(samples,processor,model,"cuda",15)
    tok=processor.tokenizer
    frames=np.argmax(lp,axis=1).tolist()
    result={}
    for omitted in [()]+variants:
        try:
            expected=variant_text(refs,text,omitted)
            aligned=analyze(expected,samples,lp,centers,tok,blank)
            targets,bounds=tokenize(expected,tok)
            result[omitted]=dict(verses=aligned["verses"],blank=blank,delimiter=tok.word_delimiter_token_id,
                targets=[targets[s:e] for _,s,e,_ in bounds],
                edge_targets=[(targets[spans[0][0]:spans[0][1]],targets[spans[-1][0]:spans[-1][1]]) for _,_,_,spans in bounds],
                frames=frames,center0=float(centers[0]),step=STRIDE/RATE)
        except (ValueError,RuntimeError):
            # An infeasible target is not evidence that a word was omitted.
            continue
    return result

def omission_supported(full,alt):
    # Require evidence from the exact-text alignment AND a better alternative.
    return ("sela" not in words(full["recognized"]) and "sela" not in words(alt["recognized"])
            and text_ok(alt) and alt["greedy_similarity"] >= full["greedy_similarity"]+.005)

def attempt(r,samples,full,alts,omitted,text):
    refs=r["refs"]
    rows=[ev["verses"] for ev in alts]
    for i,ref in enumerate(refs):
        if ref in omitted and not all(omission_supported(f["verses"][i],a["verses"][i]) for f,a in zip(full,alts)):
            return None
    # No established cut is moved: each region is bracketed by prior cuts.
    cuts=[0.0];newcuts=[]
    for i in range(len(refs)-1):
        lo=max(row[i]["forced_end"] for row in rows)
        hi=min(row[i+1]["forced_start"] for row in rows)
        supported=all(text_ok(row[i]) and text_ok(row[i+1]) for row in rows)
        valley=quiet_valley(samples,lo,hi) if supported and hi>=lo else None
        if valley is None and supported and hi>=lo and all(edge_matches(row[i],"right") and edge_matches(row[i+1],"left") for row in rows):
            if max(row[i]["forced_end"] for row in rows)-min(row[i]["forced_end"] for row in rows)<=.15 and max(row[i+1]["forced_start"] for row in rows)-min(row[i+1]["forced_start"] for row in rows)<=.15:
                valley=short_valley(samples,lo,hi)
        cut=valley["cut_seconds"] if valley else None
        cuts.append(cut)
        detail=dict(after=refs[i],before=refs[i+1],cut_seconds=None if cut is None else round(r["start"]+cut,3),
                    reason="Sela variant common quiet gap" if valley else "Sela variant boundary unresolved",
                    mutual_gap_seconds=round(hi-lo,3))
        if valley:detail.update(quiet_ms=valley["quiet_ms"],relative_db=valley["relative_db"])
        newcuts.append(detail)
    cuts.append(r["end"]-r["start"])
    recovered={}
    for i,ref in enumerate(refs):
        a,b=cuts[i:i+2]
        if a is None or b is None or b<=a:continue
        checks=[interval_check(ev,i,a,b) for ev in alts]
        floor=.90 if ref in omitted else .85
        if not all(text_ok(row[i]) for row in rows) or not all(c["ratio"]>=floor for c in checks) or not any(c["edge_exact"] for c in checks):
            continue
        v=dict(rows[1][i],start=round(r["start"]+a,3),end=round(r["start"]+b,3),
               status=CANDIDATE,reasons=[],recovery="anchored dual-model Sela variant",
               anchored_checks=checks)
        for key in ("forced_start","forced_end"):v[key]=round(v[key]+r["start"],3)
        if ref in omitted:
            v["recorded_text_variant"]=dict(kind="apparent omitted terminal word",omitted_word="Sela",
                canonical_text=text[ref],modeled_recording_text=TERMINAL.sub("",text[ref]),
                independently_recognized=[row[i]["recognized"] for row in rows],
                exact_wording_match=False,requires_listening_review=True)
        recovered[i]=v
    # Do not choose a hypothetical omission unless at least one omitted verse passed all checks.
    if not any(refs[i] in omitted for i in recovered):
        return None
    return dict(omitted=omitted,recovered=recovered,boundaries=newcuts)

def choose(r,samples,results,text):
    if any(() not in m for m in results):return None
    choices=[]
    for omitted in results[0]:
        if not omitted or omitted not in results[1]:continue
        res=attempt(r,samples,[m[()] for m in results],[m[omitted] for m in results],omitted,text)
        if res:choices.append(res)
    if not choices:return None
    return min(choices,key=lambda c:(-len(c["recovered"]),len(c["omitted"]),c["omitted"]))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("audio_dir",type=Path);p.add_argument("review_dir",type=Path)
    p.add_argument("--output",required=True,type=Path)
    p.add_argument("--text",type=Path,default=Path(__file__).resolve().parent/"inputs/epo_vpl.txt")
    a=p.parse_args()
    root,review,out=[x.resolve() for x in (a.audio_dir,a.review_dir,a.output)]
    dirs=(root,review,out)
    if out.exists() or any(x.is_relative_to(y) or y.is_relative_to(x) for i,x in enumerate(dirs) for y in dirs[i+1:]):
        p.error("Separate new output required")
    summary=read(review/"review-summary.json")
    if summary["mode"]!="all":raise ValueError("Full previous review required")
    canonical={}
    for line in a.text.read_text(encoding="utf-8-sig").splitlines():
        b,cv,t=line.split(" ",2);canonical[f"{b} {cv}"]=t
    text_hash=sha(a.text)
    tasks=[]
    for row in summary["clips"]:
        if row["complete_candidate"]:continue
        path=safe(review,row["report"]);original=read(path)
        if (original["identity"]["source"],original["identity"]["text_sha256"])!=(row["source"],text_hash):
            raise ValueError(f"Stale report: {row['source']}")
        rs=[r for r in regions(original) if hypotheses(r["refs"],canonical)]
        if not rs:continue
        src=safe(root,row["source"])
        if sha(src)!=original["identity"]["audio_sha256"]:raise ValueError(f"Changed audio: {src}")
        tasks.append(dict(row=row,original=original,report_sha256=sha(path),regions=rs))
    print(f"{len(tasks)} targeted recordings; {sum(len(t['regions']) for t in tasks)} unresolved Sela regions",flush=True)
    if not tasks:p.error("No eligible regions")
    import torch,transformers
    from transformers import AutoModelForCTC,AutoProcessor
    if not torch.cuda.is_available():p.error("CUDA unavailable")
    models=[];errors=[]
    all_evidence={}
    for model_id in (PRIMARY,SECONDARY):
        print(f"Loading cached model {model_id}",flush=True)
        model=AutoModelForCTC.from_pretrained(model_id,local_files_only=True,trust_remote_code=False).eval().cuda()
        revision=model.config._commit_hash
        if not revision:raise ValueError("Unknown model revision")
        processor=AutoProcessor.from_pretrained(model_id,revision=revision,local_files_only=True,trust_remote_code=False)
        blank=model.config.pad_token_id
        if blank!=processor.tokenizer.pad_token_id or model.config.inputs_to_logits_ratio!=STRIDE:raise ValueError("Unexpected model blank/stride")
        models.append(dict(model=model_id,revision=revision,chunk_seconds=15,torch=str(torch.__version__),transformers=transformers.__version__))
        evs={}
        for j,t in enumerate(tasks,1):
            src=safe(root,t["row"]["source"])
            try:
                samples=decode_source(src)
                for r in t["regions"]:
                    key=(t["row"]["source"],r["i"],r["j"])
                    try:
                        evs[key]=evaluate(clip_samples(samples,r),r["refs"],canonical,
                                          hypotheses(r["refs"],canonical),processor,model,blank)
                    except Exception as exc:
                        errors.append(dict(source=t["row"]["source"],region=r["refs"],model=model_id,error=str(exc)))
                        torch.cuda.empty_cache()
            except Exception as exc:
                errors.append(dict(source=t["row"]["source"],model=model_id,error=str(exc)))
            print(f"[{j}/{len(tasks)}] {src.name}",flush=True)
        all_evidence[model_id]=evs
        del model,processor
        torch.cuda.empty_cache()

    changed={};variants=list(summary.get("recorded_text_variants",[]));recovered_count=0
    for t in tasks:
        source=t["row"]["source"];old=t["original"]
        verses=[v.copy() for v in old["verses"]];boundaries=[b.copy() for b in old["boundaries"]]
        samples=decode_source(safe(root,source))
        audit=[];count=0
        for r in t["regions"]:
            key=(source,r["i"],r["j"])
            results=[all_evidence[mid].get(key,{}) for mid in (PRIMARY,SECONDARY)]
            chosen=choose(r,clip_samples(samples,r),results,canonical)
            if not chosen:continue
            for i,v in chosen["recovered"].items():
                verses[r["i"]+i]=v
                count+=1
                if "recorded_text_variant" in v:variants.append(dict(ref=v["ref"],source=source,**v["recorded_text_variant"]))
            for i,b in enumerate(chosen["boundaries"],r["i"]):
                if b["cut_seconds"] is not None:boundaries[i].update(b)
            audit.append(dict(region=r["refs"],omitted_hypothesis=chosen["omitted"],
                              recovered=[v["ref"] for v in chosen["recovered"].values()]))
        if count:
            changed[source]=merge(old,dict(verses=verses,boundaries=boundaries),
                dict(algorithm="anchored-Sela-variant-v1",models=models,prior_report_sha256=t["report_sha256"],regions=audit))
            recovered_count+=count
        print(f"{Path(source).name}: {count} recovered",flush=True)
    rows=[];coverage=Counter();unresolved=[];reasons=Counter()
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
        missing=sorted(set(canonical)-unique)
        if not set(missing)<=set(summary["missing_candidate_refs"]):raise ValueError("Prior coverage lost")
        updated=dict(summary,clips=rows,candidates=len(unique),candidate_occurrences=sum(coverage.values()),
                     missing_candidate_refs=missing,unresolved=unresolved,unresolved_reasons=dict(reasons),
                     recorded_text_variants=variants,sela_recovery=dict(models=models,recovered_mappings=recovered_count,errors=errors))
        write_json(tmp/"review-summary.json",updated)
        tmp.rename(out)
    print(f"{len(unique)}/{len(canonical)} candidates; {len(unique)-summary['candidates']} additional unique references; "
          f"{len(variants)-len(summary.get('recorded_text_variants',[]))} documented new apparent Sela omissions; {len(errors)} inference errors.")
    print("Matthew missing by chapter:",dict(sorted(Counter(ref.split(':')[0] for ref in missing if ref.startswith('MAT ')).items(),key=lambda item:int(item[0].split()[1]))))
    print("Original audio, Bible text, existing candidate intervals and prior reports unchanged. All results provisional.")
    if errors:raise SystemExit(1)

if __name__=="__main__":
    main()
