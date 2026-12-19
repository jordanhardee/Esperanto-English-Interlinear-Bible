#!/usr/bin/env python3
"""Pilot recovery of unresolved CTC intervals without changing any original cut."""
import argparse
from collections import Counter
import json
import math
import subprocess
import time
from pathlib import Path
import numpy as np
from align_esperanto_ctc import MODEL, RATE, acoustic_scores, analyze
from align_esperanto_batch import sha
from audio_index import write_json

def text_ok(v):
    return (v["greedy_similarity"]>=.80 and v["mean_char_peak"]>=.55
            and v["low_char_fraction"]<=.12 and v["edge_mean"]>=.50)

def quiet_valley(samples,lo,hi):
    """Find a 40–60 ms low-energy run inside a mutually supported word gap."""
    step=RATE//100
    a=max(0,math.ceil(lo*RATE/step));b=min(len(samples)//step,math.floor(hi*RATE/step))
    if b-a<4:return None
    # The old local median could represent background silence rather than speech.
    # Use the louder nearby frames as a conservative speech-level reference.
    before=samples[max(0,(a-60)*step):a*step]
    after=samples[b*step:min(len(samples),(b+60)*step)]
    def rms(x):
        x=x[:len(x)//step*step]
        return np.sqrt(np.mean(x.reshape(-1,step)**2,axis=1)) if len(x) else np.array([])
    fl,fr=rms(before),rms(after)
    if not len(fl) or not len(fr):return None
    reference=min(float(np.quantile(fl,.8)),float(np.quantile(fr,.8)))
    if reference<=1e-5:return None
    energy=rms(samples[a*step:b*step])
    n=6 if len(energy)>=6 else 4
    # Require every 10-ms window within the proposed run below -10 dB.
    threshold=reference*10**(-10/20)
    candidates=[]
    for i in range(len(energy)-n+1):
        arr=energy[i:i+n]
        if np.max(arr)<=threshold:
            candidates.append((float(np.mean(arr)),i))
    if not candidates:return None
    mean,i=min(candidates)
    return dict(cut_seconds=round((a+i+n/2)*step/RATE,3),
                quiet_ms=n*10,relative_db=round(20*math.log10(max(mean,1e-9)/reference),2))

def recover(original,variants,samples):
    old=original["verses"]
    rows=[v["verses"] for v in variants]
    if any([x["ref"] for x in r]!=[x["ref"] for x in old] for r in rows):
        raise ValueError("Mismatching verse sequence")
    cuts=[0.0];evidence=[]
    for i,b in enumerate(original["boundaries"]):
        oldcut=b["cut_seconds"]
        left=[r[i]["forced_end"] for r in rows]
        right=[r[i+1]["forced_start"] for r in rows]
        overlap_lo=max(left);overlap_hi=min(right)
        timing_agrees=(max(left)-min(left)<=.15 and max(right)-min(right)<=.15)
        voices_ok=all(text_ok(r[i]) and text_ok(r[i+1]) for r in rows)
        compatible=(timing_agrees and overlap_hi>=overlap_lo and voices_ok)
        diagnostics=dict(timing_agrees=bool(timing_agrees),neighbor_text_ok=bool(voices_ok),mutual_gap_seconds=round(overlap_hi-overlap_lo,3))
        if oldcut is not None:
            # Preserve all original cuts; never move an accepted boundary.
            cuts.append(oldcut)
            evidence.append(dict(after=b["after"],before=b["before"],cut_seconds=oldcut,
                                 reason="original cut",compatible=bool(compatible and overlap_lo<=oldcut<=overlap_hi),**diagnostics))
            continue
        valley=quiet_valley(samples,overlap_lo,overlap_hi) if compatible else None
        cuts.append(valley["cut_seconds"] if valley else None)
        evidence.append(dict(after=b["after"],before=b["before"],
                             reason="agreed acoustic valley" if valley else "no agreed acoustic valley",
                             compatible=bool(valley),**diagnostics,**(valley or {"cut_seconds":None})))
    cuts.append(original["duration_seconds"])
    results=[]
    for i,v in enumerate(old):
        if v["status"]=="candidate_listen_required":
            results.append(dict(v,recovery="original"));continue
        a,b=cuts[i:i+2]
        left_ok=i==0 or evidence[i-1]["compatible"]
        right_ok=i==len(old)-1 or evidence[i]["compatible"]
        supported=all(text_ok(r[i]) for r in rows)
        valid=(supported and left_ok and right_ok and a is not None and b is not None and b>a)
        if valid:
            results.append(dict(rows[0][i],start=a,end=b,status="candidate_listen_required",
                                reasons=[],recovery="two-window acoustic agreement",
                                original_reasons=v["reasons"]))
        else:
            results.append(dict(v,recovery="still unresolved"))
    return dict(verses=results,boundaries=evidence,duration_seconds=original["duration_seconds"])

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("audio_dir",type=Path)
    p.add_argument("review_dir",type=Path)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--text",type=Path,default=Path(__file__).resolve().parent/"inputs/epo_vpl.txt")
    p.add_argument("--limit",type=int,default=30)
    a=p.parse_args()
    if not 1<=a.limit<=100:p.error("Pilot limit 1–100")
    root,review,out=a.audio_dir.resolve(),a.review_dir.resolve(),a.output.resolve()
    if out.exists() or out.is_relative_to(root) or out.is_relative_to(review):
        p.error("Use a new report outside original audio and review directories")
    summary=json.loads((review/"review-summary.json").read_text())
    text={}
    for line in a.text.read_text(encoding="utf-8-sig").splitlines():
        b,cv,t=line.split(" ",2);text[b+" "+cv]=t
    text_hash=sha(a.text)
    rows=[r for r in summary["clips"] if not r["complete_candidate"]]
    # Evenly spread over the entire affected corpus, not just Genesis.
    if len(rows)>a.limit:rows=[rows[i] for i in np.linspace(0,len(rows)-1,a.limit,dtype=int)]
    if not rows:p.error("No unresolved recordings")
    import torch
    from transformers import AutoProcessor,AutoModelForCTC
    if not torch.cuda.is_available():p.error("CUDA unavailable")
    model=AutoModelForCTC.from_pretrained(MODEL,local_files_only=True,trust_remote_code=False).eval().to("cuda")
    revision=model.config._commit_hash
    processor=AutoProcessor.from_pretrained(MODEL,revision=revision,local_files_only=True,trust_remote_code=False)
    blank=model.config.pad_token_id
    counts=Counter(); reports=[];errors=[];started=time.monotonic()
    def save():
        write_json(out,dict(provisional=True,model=MODEL,model_revision=revision,
                            counts=dict(counts),clips=reports,errors=errors,elapsed=round(time.monotonic()-started,2)))
    for i,row in enumerate(rows,1):
        try:
            original=json.loads((review/row["report"]).read_text())
            ident=original["identity"];src=root/row["source"]
            if not src.resolve().is_relative_to(root) or ident["source"]!=row["source"]:
                raise ValueError("Unsafe source path")
            if ident["model_revision"]!=revision or ident["text_sha256"]!=text_hash or ident["audio_sha256"]!=sha(src):
                raise ValueError("Audio, text or model changed")
            expected=[(v["ref"],text[v["ref"]]) for v in original["verses"]]
            pcm=subprocess.check_output(["ffmpeg","-nostdin","-v","error","-i",str(src),"-map","0:a:0","-ac","1",
                                         "-ar",str(RATE),"-f","s16le","pipe:1"])
            samples=np.frombuffer(pcm,dtype="<i2").astype(np.float32)/32768
            variants=[]
            for seconds in (10,20):
                lp,centers=acoustic_scores(samples,processor,model,"cuda",seconds)
                variants.append(analyze(expected,samples,lp,centers,processor.tokenizer,blank))
            result=recover(original,variants,samples)
            n=sum(v["recovery"]=="two-window acoustic agreement" for v in result["verses"])
            failed=sum(v["status"]!="candidate_listen_required" for v in result["verses"])
            counts["recovered"]+=n;counts["still_unresolved"]+=failed;counts["original_unresolved"]+=n+failed
            reports.append(dict(source=row["source"],source_sha256=ident["audio_sha256"],**result))
            print(f"[{i}/{len(rows)}] {src.name}: {n}/{n+failed} recovered",flush=True)
        except Exception as exc:
            errors.append(dict(source=row["source"],error=str(exc)))
            print(f"ERROR {row['source']}: {exc}",flush=True)
            torch.cuda.empty_cache()
        save()
    print(dict(counts),f"failed recordings: {len(errors)}. All results provisional.")
    if errors:raise SystemExit(1)

if __name__=="__main__":
    main()
