#!/usr/bin/env python3
"""Optional noncommercial MMS Esperanto diagnostic; never alters prior audio or reports.

Model: https://huggingface.co/facebook/mms-1b-all (CC BY-NC 4.0).
The first run downloads the checkpoint and only the Esperanto (epo) adapter.
All speech processing is local. Single-model results are NOT merged or verified.
"""
import argparse
import json
from pathlib import Path

import numpy as np
from align_esperanto_batch import sha
from align_esperanto_ctc import RATE, STRIDE, acoustic_scores, analyze, tokenize
from audio_index import write_json
from recover_esperanto_anchored import regions, decode_source, clip_samples, interval_check
from recover_esperanto_ctc_batch import safe
from recover_esperanto_ctc import text_ok

MODEL="facebook/mms-1b-all"
LANGUAGE="epo"
CHUNK_SECONDS=5
CANDIDATE="candidate_listen_required"

class DtypeModel:
    """Keep the existing acoustic window code; only cast inputs for the larger model."""
    def __init__(self,model):
        self.model=model
    def __call__(self,values):
        return self.model(values.to(dtype=self.model.dtype))

def load_mms(offline=False,device="cuda"):
    import torch,transformers
    from transformers import AutoProcessor,Wav2Vec2ForCTC
    if device=="cuda" and not torch.cuda.is_available():raise ValueError("CUDA unavailable")
    opts=dict(target_lang=LANGUAGE,local_files_only=offline,trust_remote_code=False)
    model=Wav2Vec2ForCTC.from_pretrained(MODEL,**opts,ignore_mismatched_sizes=True,
                                        use_safetensors=True,dtype=torch.float32).eval().to(device)
    revision=model.config._commit_hash
    if not revision:raise ValueError("Unknown model revision")
    processor=AutoProcessor.from_pretrained(MODEL,revision=revision,**opts)
    tok=processor.tokenizer
    if getattr(tok,"target_lang",None)!=LANGUAGE or getattr(model,"target_lang",None)!=LANGUAGE:
        raise ValueError("Esperanto adapter not active")
    blank=model.config.pad_token_id
    if blank!=tok.pad_token_id or model.config.inputs_to_logits_ratio!=STRIDE:
        raise ValueError("Unexpected blank/stride")
    # Catch adapters/tokenizers with a different output alphabet before alignment.
    vocab=tok.get_vocab()
    if max(vocab.values())>=model.lm_head.out_features:
        raise ValueError("Tokenizer and model head disagree")
    print("Active language:",tok.target_lang,"vocab:",len(vocab),
          "device:",model.device,"dtype:",model.dtype,flush=True)
    return DtypeModel(model),processor,blank,dict(model=MODEL,language=LANGUAGE,revision=revision,
              license="CC BY-NC 4.0",chunk_seconds=CHUNK_SECONDS,dtype=str(model.dtype),device=device,
              torch=str(torch.__version__),transformers=transformers.__version__)

def inspect_mms(samples,expected,model,processor,blank):
    scores,centers=acoustic_scores(samples,processor,model,str(model.model.device),CHUNK_SECONDS)
    if not np.isfinite(scores).all():raise ValueError("Nonfinite acoustic scores")
    tokenizer=processor.tokenizer
    result=analyze(expected,samples,scores,centers,tokenizer,blank)
    targets,bounds=tokenize(expected,tokenizer)
    evidence=dict(verses=result["verses"],blank=blank,delimiter=tokenizer.word_delimiter_token_id,
        targets=[targets[s:e] for _,s,e,_ in bounds],
        edge_targets=[(targets[spans[0][0]:spans[0][1]],targets[spans[-1][0]:spans[-1][1]]) for _,_,_,spans in bounds],
        frames=np.argmax(scores,axis=1).tolist(),center0=float(centers[0]),step=STRIDE/RATE)
    return result,evidence

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("audio_dir",type=Path);p.add_argument("review_dir",type=Path)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--text",type=Path,default=Path(__file__).resolve().parent/"inputs/epo_vpl.txt")
    p.add_argument("--limit",type=int,default=20,help="Number of unresolved recordings")
    p.add_argument("--offline",action="store_true")
    p.add_argument("--device",choices=["cuda","cpu"],default="cuda")
    a=p.parse_args()
    root,review,out=[x.resolve() for x in (a.audio_dir,a.review_dir,a.output)]
    if out.exists() or out.is_relative_to(root) or out.is_relative_to(review):
        p.error("Choose a new diagnostic JSON file outside source directories")
    if not 1<=a.limit<=50:p.error("Pilot limit must be 1–50")
    summary=json.loads((review/"review-summary.json").read_text())
    if summary["mode"]!="all":raise ValueError("Full review required")
    corpus={}
    for line in a.text.read_text(encoding="utf-8-sig").splitlines():
        b,cv,t=line.split(" ",2);corpus[f"{b} {cv}"]=t
    text_hash=sha(a.text);missing=set(summary["missing_candidate_refs"])
    tasks=[];controls={}
    for row in summary["clips"]:
        path=safe(review,row["report"]);old=json.loads(path.read_text())
        if (old["identity"]["source"],old["identity"]["text_sha256"])!=(row["source"],text_hash):
            raise ValueError(f"Stale report: {row['source']}")
        rs=[r for r in regions(old) if any(ref in missing for ref in r["refs"])]
        if rs:tasks.append((row,old,rs))
        for v in old["verses"]:
            book=v["ref"].split()[0]
            if book in ("GEN","PSA","MAT") and book not in controls and v["status"]==CANDIDATE and not v.get("recorded_text_variant") and v.get("greedy_similarity",0)>=.97:
                controls[book]=(row,old,v)
    if not tasks:p.error("No unresolved eligible recordings")
    if len(tasks)>a.limit:tasks=[tasks[i] for i in np.linspace(0,len(tasks)-1,a.limit,dtype=int)]
    print(f"{len(tasks)} unresolved recordings and {len(controls)} high-similarity controls",flush=True)
    print("Loading FP32 MMS Esperanto adapter; using cached weights if available",flush=True)
    model,processor,blank,meta=load_mms(a.offline,a.device)
    import torch
    results=[];errors=[];control_results=[];n=0;candidate=0
    for book,(row,old,v) in controls.items():
        try:
            src=safe(root,row["source"])
            if sha(src)!=old["identity"]["audio_sha256"]:raise ValueError("Changed source")
            samples=decode_source(src)
            clip=samples[round(v["start"]*RATE):min(len(samples),round(v["end"]*RATE))]
            r,ev=inspect_mms(clip,[(v["ref"],corpus[v["ref"]])],model,processor,blank)
            check=interval_check(ev,0,0,len(clip)/RATE)
            control_results.append(dict(ref=v["ref"],source=row["source"],interval_check=check,result=r["verses"][0]))
            print(f"CONTROL {v['ref']} — whole-interval similarity {check['ratio']:.3f}; edges={check['edge_exact']}",flush=True)
        except Exception as exc:
            errors.append(dict(source=row["source"],ref=v["ref"],error=str(exc)))
            torch.cuda.empty_cache()
    if controls and not control_results:
        write_json(out,dict(model=meta,text_sha256=text_hash,controls=control_results,regions=[],
                           missing_mappings_tested=0,single_model_candidates=0,errors=errors,provisional=True))
        for err in errors:print("CONTROL ERROR:",err,flush=True)
        raise SystemExit("All controls failed; stopped before unresolved recordings")
    for j,(row,old,rs) in enumerate(tasks,1):
        src=safe(root,row["source"])
        if sha(src)!=old["identity"]["audio_sha256"]:raise ValueError(f"Changed source: {src}")
        try:
            samples=decode_source(src)
            for r in rs:
                try:
                    expected=[(ref,corpus[ref]) for ref in r["refs"]]
                    aligned,_=inspect_mms(clip_samples(samples,r),expected,model,processor,blank)
                    for v in aligned["verses"]:
                        if v["ref"] in missing:
                            n+=1;candidate+=v["status"]==CANDIDATE
                            prior=next(x for x in old["verses"] if x["ref"]==v["ref"])
                            print(f"{v['ref']}: prior {prior.get('greedy_similarity',0):.3f} — MMS {v['greedy_similarity']:.3f} — {v['status']}",flush=True)
                    results.append(dict(source=row["source"],audio_sha256=old["identity"]["audio_sha256"],
                        region=r,report=aligned))
                except Exception as exc:
                    errors.append(dict(source=row["source"],refs=r["refs"],error=str(exc)))
                    torch.cuda.empty_cache()
        except Exception as exc:errors.append(dict(source=row["source"],error=str(exc)))
        print(f"[{j}/{len(tasks)}] {src.name}",flush=True)
    write_json(out,dict(model=meta,text_sha256=text_hash,controls=control_results,regions=results,
                       missing_mappings_tested=n,single_model_candidates=candidate,errors=errors,provisional=True))
    print(f"MMS pilot: {candidate}/{n} previously missing mappings proposed; {len(errors)} errors.",flush=True)
    for err in errors[:5]:print("ERROR:",err,flush=True)
    print("Diagnostic only. No previous reports or coverage changed.",flush=True)
    if errors:raise SystemExit(1)

if __name__=="__main__":
    main()
