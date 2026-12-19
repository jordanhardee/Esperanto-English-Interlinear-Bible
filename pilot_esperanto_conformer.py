#!/usr/bin/env python3
"""Review isolated rejected verses using two local Esperanto ONNX Conformer models."""
import argparse
import difflib
import gc
import hashlib
import importlib.metadata
import json
import math
from pathlib import Path
import subprocess
import tempfile
import unicodedata
import wave

CTC_MODEL = "OpenVoiceOS-Model-Exports/nvidia-eo-conformer-ctc-large-onnx"
RNNT_MODEL = "OpenVoiceOS/nvidia-eo-conformer-transducer-large-onnx"
MODELS = (CTC_MODEL, RNNT_MODEL)
RATE = 16000
CANDIDATE = "candidate_listen_required"


def normalize(text):
    # Ignore spacing and punctuation only. Preserve letters, diacritics and numerals.
    return "".join(c for c in unicodedata.normalize("NFC", text.lower()) if c.isalnum())


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def safe(root, rel):
    path = root / rel
    if Path(rel).is_absolute() or not path.resolve().is_relative_to(root) or path.is_symlink():
        raise ValueError(f"Unsafe path: {path}")
    return path


def allowed_interval(report, index, start, end):
    if not all(isinstance(t,(int,float)) and math.isfinite(t) for t in (start,end)):
        return False
    if not 0 <= start < end <= report["duration_seconds"]:
        return False
    vs=report["verses"]
    for j,cut in ((index,start),(index+1,end)):
        if j==0:
            if cut!=0:return False
        elif j==len(vs):
            if cut!=report["duration_seconds"]:return False
        else:
            existing=report["boundaries"][j-1]["cut_seconds"]
            if existing is not None:
                if cut!=existing:return False
            else:
                lo,hi=vs[j-1].get("forced_end"),vs[j].get("forced_start")
                if not all(isinstance(t,(int,float)) and math.isfinite(t) for t in (lo,hi)) or not lo<=cut<=hi:
                    return False
    return not any(v["status"]==CANDIDATE and max(start,v["start"])<min(end,v["end"]) for v in vs)


def supported(checks):
    return len(checks)==2 and [c["model"] for c in checks]==list(MODELS) and all(c["exact"] for c in checks)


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
        p.error("Use a new diagnostic JSON file and limit 1–300")
    summary=read(review/"review-summary.json")
    previous=read(a.previous_diagnostic)
    if summary["mode"]!="all" or previous["algorithm"]!="compact-decode-diagnostic-v1":
        raise ValueError("Unexpected input summaries")
    text={}
    for line in a.text.read_text(encoding="utf-8-sig").splitlines():
        b,cv,t=line.split(" ",2)
        text[f"{b} {cv}"]=t
    text_hash=sha(a.text)
    missing=set(summary["missing_candidate_refs"])-set(summary["overlapping_refs"])
    rows={r["source"]:r for r in summary["clips"]}
    tasks=[];seen=set()
    for item in previous["proposals"]:
        ref=item["ref"]
        if item["supported"] or ref not in missing or ref in seen:continue
        src=safe(root,item["source"])
        rp=safe(review,rows[item["source"]]["report"])
        old=read(rp)
        if (old["identity"]["source"],old["identity"]["audio_sha256"],old["identity"]["text_sha256"])!=(item["source"],sha(src),text_hash) or item["audio_sha256"]!=old["identity"]["audio_sha256"]:
            raise ValueError(f"Stale source: {item['source']}")
        i=item["index"]
        if old["verses"][i]["ref"]!=ref or old["verses"][i]["status"]==CANDIDATE:
            raise ValueError(f"Changed reference/status: {ref}")
        if not allowed_interval(old,i,item["start"],item["end"]):continue
        tasks.append(dict(source=item["source"],ref=ref,index=i,start=item["start"],end=item["end"],
            expected=text[ref],audio_sha256=old["identity"]["audio_sha256"],
            prior_report_sha256=sha(rp),checks=[]))
        seen.add(ref)
        if len(tasks)>=a.limit:break
    print(f"{len(tasks)} eligible previously rejected intervals.",flush=True)
    errors=[];model_meta=[]
    import onnx_asr
    with tempfile.TemporaryDirectory() as td:
        files={}
        for j,t in enumerate(tasks):
            pcm=subprocess.check_output(["ffmpeg","-nostdin","-v","error","-i",str(safe(root,t["source"])),
                "-map","0:a:0","-ac","1","-ar",str(RATE),"-f","s16le","pipe:1"])
            clip=pcm[2*round(t["start"]*RATE):2*round(t["end"]*RATE)]
            if not clip:raise ValueError(f"Empty slice: {t['ref']}")
            path=Path(td)/f"{j}.wav"
            with wave.open(str(path),"wb") as f:
                f.setnchannels(1);f.setsampwidth(2);f.setframerate(RATE);f.writeframes(clip)
            files[t["ref"]]=path
        for mid in MODELS:
            selected=tasks if mid==CTC_MODEL else [t for t in tasks if len(t["checks"])==1 and t["checks"][0]["exact"]]
            if not selected:continue
            model=onnx_asr.load_model(mid)
            model_meta.append(dict(model=mid,license="CC BY 4.0",runtime="onnx-asr",
                version=importlib.metadata.version("onnx-asr"),precision="default fp32"))
            for j,t in enumerate(selected,1):
                try:
                    heard=model.recognize(str(files[t["ref"]]))
                    if not isinstance(heard,str):raise ValueError("Unexpected recognition result")
                    h,e=normalize(heard),normalize(t["expected"])
                    exact=bool(e and h==e)
                    ratio=difflib.SequenceMatcher(None,e,h,autojunk=False).ratio()
                    t["checks"].append(dict(model=mid,recognized=heard,exact=exact,similarity=round(ratio,4)))
                    print(f"{j}/{len(selected)} {t['ref']}: {ratio:.2%} {'exact' if exact else ''}",flush=True)
                except Exception as exc:
                    errors.append(dict(ref=t["ref"],model=mid,error=str(exc)))
            del model
            gc.collect()
    for t in tasks:t["supported"]=supported(t["checks"])
    count=sum(t["supported"] for t in tasks)
    out.parent.mkdir(parents=True,exist_ok=True)
    with out.open("x",encoding="utf-8") as f:
        json.dump(dict(algorithm="conformer-exact-diagnostic-v1",models=model_meta,
            proposals=tasks,supported=count,errors=errors,requires_listening_review=True),f,ensure_ascii=False,indent=2)
    print(f"{count}/{len(tasks)} supported by both Conformer models; {len(errors)} errors. No prior results changed.")

if __name__=="__main__":
    main()
