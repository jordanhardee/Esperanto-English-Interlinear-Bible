#!/usr/bin/env python3
"""Resumable local CTC corpus alignment; only provisional candidates are emitted."""
import argparse
import json
import subprocess
import time
from collections import defaultdict, Counter
from pathlib import Path
import numpy as np
from align_esperanto_ctc import MODEL, RATE, STRIDE, acoustic_scores, analyze
from align_esperanto_batch import sha
from audio_index import chapters, parse, PROVISIONAL, write_json

ALGORITHM = "ctc-viterbi-pause-v1"

def discover(root, books, groups):
    files, rejected = [], []
    for path in sorted(root.rglob("*")):
        if path.suffix.lower() != ".mp3" or not path.is_file():continue
        rel=path.relative_to(root)
        if any(p.startswith(".") for p in rel.parts):continue
        m=parse(path.name,books,groups)
        if path.is_symlink() or any(p.is_symlink() for p in path.parents if root in p.parents and p!=root):
            rejected.append(dict(path=str(rel),reason="symlink"));continue
        if not m or path.name.lower() in PROVISIONAL or path.stat().st_size==0:
            rejected.append(dict(path=str(rel),reason="filename mapping requires review or empty file"));continue
        files.append((path,m))
    return files,rejected

def summarize(corpus,mapped,records,unresolved,covered,rejected,errors,mode,elapsed,reason_counts):
    overlapping={k:v for k,v in mapped.items() if len(v)>1}
    unique=set(covered)-set(overlapping)
    return dict(mode=mode,files=len(records)+len(errors),completed=len(records),
                candidates=len(unique),candidate_occurrences=sum(covered.values()),
                corpus_references=len(corpus),missing_candidate_refs=sorted(set(corpus)-unique),
                overlapping_refs=overlapping,requires_listening_review=True,clips=records,
                unresolved=unresolved,rejected=rejected,errors=errors,
                unresolved_reasons=dict(reason_counts),elapsed_seconds=round(elapsed,2))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("audio_dir",type=Path)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--text",type=Path,default=Path(__file__).resolve().parent/"inputs/epo_vpl.txt")
    choice=p.add_mutually_exclusive_group(required=True)
    choice.add_argument("--limit",type=int)
    choice.add_argument("--all",action="store_true")
    p.add_argument("--chunk-seconds",type=int,default=15,choices=[5,10,15,20])
    p.add_argument("--device",choices=["cuda","cpu"],default="cuda")
    p.add_argument("--offline",action="store_true",help="Use cached model only")
    a=p.parse_args()
    root,out=a.audio_dir.resolve(),a.output.resolve()
    if not root.is_dir() or out==root or root in out.parents or out in root.parents:
        p.error("Separate audio and output directories required")
    if a.limit is not None and a.limit<1:p.error("Positive limit required")
    books,groups=chapters(a.text)
    corpus={}
    for line in a.text.read_text(encoding="utf-8-sig").splitlines():
        b,cv,t=line.split(" ",2);corpus[b+" "+cv]=t
    files,rejected=discover(root,books,groups)
    if a.limit is not None:files=files[:a.limit]
    if not files:p.error("No eligible MP3s")
    mapped=defaultdict(list)
    for f,(k,s,e) in files:
        for n in range(s,e+1):mapped[f"{k}:{n}"].append(str(f.relative_to(root)))
    import torch, transformers
    from transformers import AutoProcessor,AutoModelForCTC
    if a.device=="cuda" and not torch.cuda.is_available():p.error("CUDA unavailable")
    print("Loading local Esperanto model",flush=True)
    opts=dict(trust_remote_code=False,local_files_only=a.offline)
    model=AutoModelForCTC.from_pretrained(MODEL,**opts).eval().to(a.device)
    revision=getattr(model.config,"_commit_hash",None)
    if not revision:raise RuntimeError("Model revision not identifiable")
    processor=AutoProcessor.from_pretrained(MODEL,revision=revision,**opts)
    blank=model.config.pad_token_id
    if blank!=processor.tokenizer.pad_token_id or model.config.inputs_to_logits_ratio!=STRIDE:
        raise ValueError("Unexpected CTC blank/stride")
    meta=dict(algorithm=ALGORITHM,model=MODEL,model_revision=revision,chunk_seconds=a.chunk_seconds,
              text_sha256=sha(a.text),torch=str(torch.__version__),transformers=transformers.__version__,
              device=a.device)
    records=[]; errors=[]; unresolved=[]; covered=Counter(); reasons=Counter()
    started=time.monotonic()
    for i,(f,(k,s,e)) in enumerate(files,1):
        rel=str(f.relative_to(root))
        dest=out/"clips"/Path(rel).with_suffix(Path(rel).suffix+".json")
        try:
            identity=dict(**meta,source=rel,audio_sha256=sha(f))
            existing=json.loads(dest.read_text()) if dest.exists() else {}
            expected=[(f"{k}:{n}",corpus[f"{k}:{n}"]) for n in range(s,e+1)]
            cached=existing.get("identity")==identity and [x["ref"] for x in existing.get("verses",[])]==[x[0] for x in expected]
            if cached:
                result=existing
            else:
                pcm=subprocess.check_output(["ffmpeg","-nostdin","-v","error","-i",str(f),"-map","0:a:0",
                                             "-ac","1","-ar",str(RATE),"-f","s16le","pipe:1"])
                samples=np.frombuffer(pcm,dtype="<i2").astype(np.float32)/32768
                scores,centers=acoustic_scores(samples,processor,model,a.device,a.chunk_seconds)
                result=analyze(expected,samples,scores,centers,processor.tokenizer,blank)
                result["identity"]=identity
                result["complete_candidate"]=all(v["status"]=="candidate_listen_required" for v in result["verses"])
                write_json(dest,result)
            count=0
            for v in result["verses"]:
                if v["status"]=="candidate_listen_required":
                    count+=1;covered[v["ref"]]+=1
                else:
                    unresolved.append(dict(source=rel,ref=v["ref"],reasons=v["reasons"]))
                    reasons.update(v["reasons"])
            records.append(dict(source=rel,complete_candidate=result["complete_candidate"],
                                report=dest.relative_to(out).as_posix()))
            print(f"[{i}/{len(files)}] {rel} — {count}/{len(expected)} candidates"+(" (cached)" if cached else ""),flush=True)
        except Exception as exc:
            errors.append(dict(source=rel,error=str(exc)))
            print(f"ERROR {rel}: {exc}",flush=True)
            if a.device=="cuda":torch.cuda.empty_cache()
    summary=summarize(corpus,mapped,records,unresolved,covered,rejected,errors,"all" if a.all else "pilot",
                      time.monotonic()-started,reasons)
    write_json(out/"review-summary.json",summary)
    print(f'{summary["candidates"]}/{len(corpus)} unique non-overlapping candidate references; '
          f'{len(unresolved)} unresolved clip/verse mappings, {len(errors)} failed recordings; '
          f'{len(rejected)} rejected sources, {len(summary["overlapping_refs"])} overlapping references.')
    print("All results provisional. Original audio unchanged.")
    if errors:raise SystemExit(1)

if __name__=="__main__":
    main()
