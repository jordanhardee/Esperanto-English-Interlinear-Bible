#!/usr/bin/env python3
"""Cross-check stubborn Esperanto verse boundaries with a second acoustic model.

Pilot only: preserve all accepted intervals and never modify source reports/audio.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import subprocess
import time
import numpy as np

from align_esperanto import words
from align_esperanto_ctc import RATE, STRIDE, acoustic_scores, analyze
from align_esperanto_batch import sha
from audio_index import write_json
from recover_esperanto_ctc import quiet_valley, text_ok
from recover_esperanto_ctc_batch import safe, merge

MODEL = "xekri/wav2vec2-common_voice_13_0-eo-10"
ALGORITHM = "second-model-crosscheck-pilot-v1"

def edge_matches(v, side):
    # Require the actual greedy-decoded edge word, not merely a forced token.
    expected=[w.replace("'","") for w in words(v["expected"])]
    heard=[w.replace("'","") for w in words(v["recognized"])]
    i=0 if side=="left" else -1
    return bool(expected and heard and expected[i]==heard[i] and v["edge_mean"]>=.50)

def short_valley(samples,lo,hi):
    """20ms low-energy cut with margins, used only with cross-model agreement."""
    step=RATE//200 # 5ms
    a=max(0,math.ceil((lo+.01)*RATE/step))
    b=min(len(samples)//step,math.floor((hi-.01)*RATE/step))
    if b-a<4:return None
    def rms(x):
        x=x[:len(x)//step*step]
        return np.sqrt(np.mean(x.reshape(-1,step)**2,axis=1)) if len(x) else np.array([])
    l=rms(samples[max(0,(a-120)*step):a*step])
    r=rms(samples[b*step:min(len(samples),(b+120)*step)])
    if not len(l) or not len(r):return None
    reference=min(float(np.quantile(l,.8)),float(np.quantile(r,.8)))
    if reference<=1e-5:return None
    e=rms(samples[a*step:b*step]);candidates=[]
    # An altered criterion requires stronger evidence from a second model.
    limit=reference*10**(-6/20)
    for i in range(len(e)-3):
        if float(np.max(e[i:i+4]))<=limit:
            candidates.append((float(np.mean(e[i:i+4])),i))
    if not candidates:return None
    energy,i=min(candidates)
    return dict(cut_seconds=round((a+i+2)*step/RATE,3),
                quiet_ms=20,relative_db=round(20*math.log10(max(energy,1e-9)/reference),2))

def crosscheck(original, variants, samples):
    old=original["verses"]
    rows=[r["verses"] for r in variants]
    if len(rows)!=2 or any([v["ref"] for v in r]!=[v["ref"] for v in old] for r in rows):
        raise ValueError("Verse sequences differ")
    if len(original["boundaries"])!=len(old)-1:raise ValueError("Incomplete source cuts")
    cuts=[0.0];evidence=[]
    for i,prior in enumerate(original["boundaries"]):
        left=[r[i]["forced_end"] for r in rows]
        right=[r[i+1]["forced_start"] for r in rows]
        lo,hi=max(left),min(right)
        align_agrees=(max(left)-min(left)<=.15 and max(right)-min(right)<=.15 and lo<=hi)
        # Do not reject a good neighboring edge solely for unrelated mid-verse mistakes.
        edges=all(edge_matches(r[i],"right") and edge_matches(r[i+1],"left") for r in rows)
        strong_neighbors=all(text_ok(r[i]) and text_ok(r[i+1]) for r in rows)
        old_left,old_right=old[i]["forced_end"],old[i+1]["forced_start"]
        cross=(align_agrees and edges and edge_matches(old[i],"right") and edge_matches(old[i+1],"left")
               and max(left+[old_left])-min(left+[old_left])<=.15
               and max(right+[old_right])-min(right+[old_right])<=.15)
        cl,ch=max(lo,old_left),min(hi,old_right)
        fixed=prior["cut_seconds"]
        detail=dict(after=prior["after"],before=prior["before"],timing_agrees=bool(align_agrees),
                    alternative_edge_words=bool(edges),cross_model_agreement=bool(cross),
                    mutual_gap_seconds=round(hi-lo,3))
        if fixed is not None:
            # Accepted cut cannot move. Validate it for any newly recovered neighbor.
            compatible=align_agrees and (edges or strong_neighbors) and lo<=fixed<=hi
            value=fixed
            detail.update(cut_seconds=value,compatible=bool(compatible),reason="preserved prior cut")
        else:
            valley=quiet_valley(samples,lo,hi) if align_agrees and (edges or strong_neighbors) else None
            reason="second model quiet valley"
            if valley is None and cross:
                valley=short_valley(samples,cl,ch)
                reason="cross-model agreed short valley"
            value=valley["cut_seconds"] if valley else None
            if valley:detail.update(valley)
            detail.update(cut_seconds=value,compatible=bool(valley),reason=reason if valley else "no supported valley")
        cuts.append(value);evidence.append(detail)
    cuts.append(original["duration_seconds"])
    items=[]
    for i,v in enumerate(old):
        if v["status"]=="candidate_listen_required":
            items.append(v.copy());continue
        a,b=cuts[i:i+2]
        left_ok=i==0 or evidence[i-1]["compatible"]
        right_ok=i==len(old)-1 or evidence[i]["compatible"]
        supported=all(text_ok(r[i]) for r in rows)
        if supported and left_ok and right_ok and a is not None and b is not None and b>a:
            items.append(dict(rows[0][i],start=a,end=b,status="candidate_listen_required",reasons=[],
                              recovery="second acoustic model",original_reasons=v["reasons"]))
        else:
            why=[]
            if not supported:why.append("second model text confidence")
            if not left_ok or not right_ok:why.append("unsupported second model boundary")
            items.append(dict(v,recovery="still unresolved",second_model_reasons=why))
    return dict(verses=items,boundaries=evidence,duration_seconds=original["duration_seconds"])

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("audio_dir",type=Path);p.add_argument("review_dir",type=Path)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--text",type=Path,default=Path(__file__).resolve().parent/"inputs/epo_vpl.txt")
    p.add_argument("--limit",type=int,default=40)
    a=p.parse_args()
    if not 1<=a.limit<=100:p.error("Pilot limit must be 1–100")
    root,review,out=(x.resolve() for x in (a.audio_dir,a.review_dir,a.output))
    if out.exists() or out.is_relative_to(root) or out.is_relative_to(review):p.error("New report path required")
    summary=json.loads((review/"review-summary.json").read_text())
    print("Previous remaining boundary reasons:",summary.get("recovery_boundary_reasons",{}),flush=True)
    text={}
    for line in a.text.read_text(encoding="utf-8-sig").splitlines():
        b,cv,t=line.split(" ",2);text[b+" "+cv]=t
    text_hash=sha(a.text)
    rows=[r for r in summary["clips"] if not r["complete_candidate"]]
    if len(rows)>a.limit:rows=[rows[i] for i in np.linspace(0,len(rows)-1,a.limit,dtype=int)]
    if not rows:p.error("No unresolved recordings")
    import torch
    from transformers import AutoModelForCTC,AutoProcessor
    if not torch.cuda.is_available():p.error("CUDA unavailable")
    print(f"Loading alternative model: {MODEL}",flush=True)
    model=AutoModelForCTC.from_pretrained(MODEL,trust_remote_code=False).eval().to("cuda")
    revision=model.config._commit_hash
    if not revision:raise RuntimeError("Unidentified model revision")
    processor=AutoProcessor.from_pretrained(MODEL,revision=revision,trust_remote_code=False)
    blank=model.config.pad_token_id
    if blank!=processor.tokenizer.pad_token_id or model.config.inputs_to_logits_ratio!=STRIDE:
        raise ValueError("Unexpected CTC blank or stride")
    counts=Counter();failures=Counter();reports=[];errors=[];started=time.monotonic()
    def save():
        write_json(out,dict(provisional=True,model=MODEL,model_revision=revision,
                            algorithm=ALGORITHM,text_sha256=text_hash,counts=dict(counts),
                            remaining_reasons=dict(failures),clips=reports,errors=errors,
                            elapsed_seconds=round(time.monotonic()-started,2)))
    for i,row in enumerate(rows,1):
        try:
            report=safe(review,row["report"]);original=json.loads(report.read_text());src=safe(root,row["source"])
            ident=original["identity"]
            if ident["source"]!=row["source"] or ident["text_sha256"]!=text_hash or ident["audio_sha256"]!=sha(src):
                raise ValueError("Source or text changed")
            expected=[(v["ref"],text[v["ref"]]) for v in original["verses"]]
            pcm=subprocess.check_output(["ffmpeg","-nostdin","-v","error","-i",str(src),"-map","0:a:0",
                                         "-ac","1","-ar",str(RATE),"-f","s16le","pipe:1"])
            samples=np.frombuffer(pcm,dtype="<i2").astype(np.float32)/32768
            variants=[]
            for seconds in (10,20):
                lp,centers=acoustic_scores(samples,processor,model,"cuda",seconds)
                variants.append(analyze(expected,samples,lp,centers,processor.tokenizer,blank))
            result=crosscheck(original,variants,samples)
            # Validate that prior accepted intervals and cuts are immutable.
            checked=merge(original,result,dict(algorithm=ALGORITHM,alternative_model=MODEL,
                           alternative_revision=revision,original_report_sha256=sha(report),text_sha256=text_hash))
            before=sum(v["status"]!="candidate_listen_required" for v in original["verses"])
            after=sum(v["status"]!="candidate_listen_required" for v in checked["verses"])
            counts.update(original_unresolved=before,recovered=before-after,still_unresolved=after)
            for v in checked["verses"]:
                if v["status"]!="candidate_listen_required":failures.update(v.get("second_model_reasons",[]))
            reports.append(dict(source=row["source"],report=checked))
            print(f"[{i}/{len(rows)}] {src.name}: {before-after}/{before} recovered",flush=True)
        except Exception as exc:
            errors.append(dict(source=row["source"],error=str(exc)))
            print(f"ERROR {row['source']}: {exc}",flush=True)
            torch.cuda.empty_cache()
        save()
    print(dict(counts),f"failed recordings: {len(errors)}. All results provisional.")
    print("Remaining reasons:",dict(failures))
    if errors:raise SystemExit(1)

if __name__=="__main__":
    main()
