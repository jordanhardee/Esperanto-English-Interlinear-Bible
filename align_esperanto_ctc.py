#!/usr/bin/env python3
"""GPU pilot: force exact Esperanto text onto acoustic CTC scores, with independent checks.

Outputs a diagnostic report only, not a production index or audio files.
"""
import argparse
import difflib
import hashlib
import json
import math
import subprocess
import time
from pathlib import Path

import numpy as np

from align_esperanto import words
from align_esperanto_batch import pause, sha
from audio_index import chapters, parse, PROVISIONAL, write_json

MODEL = "mrm8488/wav2vec2-large-xlsr-53-esperanto"
RATE = 16000
STRIDE = 320
RECEPTIVE = 400

def ctc_path(logp, targets, blank):
    """Exact CTC Viterbi alignment; repeated letters require an intervening blank."""
    n, v = logp.shape
    targets = np.asarray(targets, dtype=np.int64)
    if not len(targets) or np.any(targets == blank):
        raise ValueError("Invalid empty/blank target")
    if n < len(targets) + int(np.sum(targets[1:] == targets[:-1])):
        raise ValueError("Not enough acoustic frames for transcript")
    states = np.full(2 * len(targets) + 1, blank, dtype=np.int64)
    states[1::2] = targets
    if n * len(states) > 150_000_000:
        raise ValueError("Clip too long for pilot dynamic-programming budget")
    skip = np.zeros(len(states), dtype=bool)
    skip[3::2] = targets[1:] != targets[:-1]
    score = np.full(len(states), -np.inf, dtype=np.float32)
    score[0] = 0
    back = np.zeros((n, len(states)), dtype=np.uint8)
    for i, frame in enumerate(logp):
        stay = score
        step = np.r_[-np.inf, score[:-1]].astype(np.float32)
        jump = np.r_[-np.inf, -np.inf, score[:-2]].astype(np.float32)
        jump[~skip] = -np.inf
        best = np.maximum(stay, step)
        action = (step > stay).astype(np.uint8)
        action[jump > best] = 2
        score = np.maximum(best, jump) + frame[states]
        back[i] = action
    state = len(states) - (1 if score[-1] >= score[-2] else 2)
    if not np.isfinite(score[state]):
        raise ValueError("No feasible CTC path")
    path = np.empty(n, dtype=np.int32)
    for i in range(n-1, -1, -1):
        path[i] = state
        state -= int(back[i, state])
    positions = np.flatnonzero(path % 2)
    token_idxs = path[positions] // 2
    first = np.full(len(targets), n, dtype=np.int32)
    last = np.full(len(targets), -1, dtype=np.int32)
    confidence = np.full(len(targets), -np.inf, dtype=np.float32)
    np.minimum.at(first, token_idxs, positions)
    np.maximum.at(last, token_idxs, positions)
    np.maximum.at(confidence, token_idxs, logp[positions, targets[token_idxs]])
    if np.any(last < first):
        raise ValueError("Incomplete CTC path")
    return first, last, np.exp(confidence)

def greedy(logp, blank):
    ids = np.argmax(logp, axis=1)
    keep = np.r_[True, ids[1:] != ids[:-1]]
    return ids[keep & (ids != blank)].tolist()

def tokenize(expected, tokenizer):
    vocab = tokenizer.get_vocab()
    delim = tokenizer.word_delimiter_token_id
    if delim is None:
        raise ValueError("Model has no word delimiter token")
    targets, bounds = [], []
    for ref, text in expected:
        ws = words(text)
        if not ws:
            raise ValueError(f"Empty verse {ref}")
        if targets:
            targets.append(delim)
        begin = len(targets)
        spans = []
        for w in ws:
            if spans:
                targets.append(delim)
            start = len(targets)
            for c in w:
                # Apostrophe is an elision marker, not a separate audible phone.
                if c == "'":
                    continue
                if c not in vocab and c.upper() not in vocab:
                    raise ValueError(f"{ref}: unsupported spoken character {c!r}")
                targets.append(vocab[c] if c in vocab else vocab[c.upper()])
            if len(targets) == start:
                raise ValueError(f"{ref}: empty normalized word")
            spans.append((start, len(targets)))
        bounds.append((ref, begin, len(targets), spans))
    return targets, bounds

def acoustic_scores(samples, processor, model, device, chunk_seconds):
    import torch
    chunks = []
    core = int(chunk_seconds * RATE) // STRIDE * STRIDE
    pad = 2 * RATE
    centers = []
    for start in range(0, len(samples), core):
        end = min(start + core, len(samples))
        lo, hi = max(0, start-pad), min(len(samples), end+pad)
        if hi-lo < RECEPTIVE:
            continue
        values = processor(samples[lo:hi], sampling_rate=RATE, return_tensors="pt").input_values.to(device)
        with torch.inference_mode():
            logits = model(values).logits[0].float()
            lp = logits.log_softmax(-1).cpu().numpy()
        ct = lo + np.arange(len(lp)) * STRIDE + RECEPTIVE / 2
        keep = (ct >= start) & (ct < end)
        chunks.append(lp[keep]); centers.extend(ct[keep])
    if not chunks:
        raise ValueError("No model emissions")
    centers = np.asarray(centers)
    if len(centers) > 1 and not np.all(np.diff(centers) == STRIDE):
        raise ValueError("Non-contiguous acoustic frames")
    return np.concatenate(chunks), centers / RATE

def analyze(expected, samples, logp, centers, tokenizer, blank):
    targets, bounds = tokenize(expected, tokenizer)
    first, last, prob = ctc_path(logp, targets, blank)
    # Peak posterior per character is not calibrated confidence. Also compare
    # independently decoded text, and test for a real acoustic pause.
    stats = []
    duration = len(samples) / RATE
    rms = [float(np.sqrt(np.mean(x*x))) * 32768 for x in
           (samples[i:i+STRIDE] for i in range(0,len(samples),STRIDE))]
    delim = tokenizer.word_delimiter_token_id
    for ref, s, e, spans in bounds:
        speech = [j for j in range(s,e) if targets[j]!=delim]
        p = prob[speech]
        raw = greedy(logp[first[s]:last[e-1]+1], blank)
        ratio = difflib.SequenceMatcher(None, targets[s:e],raw,autojunk=False).ratio()
        left, right = spans[0], spans[-1]
        edge = min(float(np.mean(prob[left[0]:left[1]])),float(np.mean(prob[right[0]:right[1]])))
        stats.append(dict(ref=ref,forced_start=round(max(0,float(centers[first[s]])-.01),3),
                          forced_end=round(min(duration,float(centers[last[e-1]])+.01),3),
                          greedy_similarity=round(ratio,3),mean_char_peak=round(float(np.mean(p)),3),
                          low_char_fraction=round(float(np.mean(p<.1)),3),edge_mean=round(edge,3),
                          expected=tokenizer.decode(targets[s:e],group_tokens=False),
                          recognized=tokenizer.decode(raw,group_tokens=False)))
    cuts=[0.0]; boundaries=[]
    for left,right in zip(stats,stats[1:]):
        a,b=left["forced_end"],right["forced_start"]
        cut=pause(rms,a,b)
        boundaries.append(dict(after=left["ref"],before=right["ref"],gap_seconds=round(b-a,3),
                               cut_seconds=cut,reason="quiet gap" if cut is not None else "no quiet gap"))
        cuts.append(cut)
    cuts.append(round(duration,3))
    for i, row in enumerate(stats):
        # Pilot thresholds only; report all scores separately, even on failure.
        reasons=[]
        if row["greedy_similarity"]<.80:reasons.append("independent decode mismatch")
        if row["mean_char_peak"]<.55 or row["low_char_fraction"]>.12:reasons.append("weak acoustic support")
        if row["edge_mean"]<.50:reasons.append("weak boundary word")
        a,b=cuts[i:i+2]
        if a is None or b is None or b<=a:reasons.append("uncertain acoustic cut")
        row.update(status="candidate_listen_required" if not reasons else "unresolved",
                   reasons=reasons,start=a if not reasons else None,end=b if not reasons else None)
    return dict(duration_seconds=round(duration,3),verses=stats,boundaries=boundaries)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("audio_dir",type=Path)
    p.add_argument("--text",type=Path,default=Path(__file__).resolve().parent/"inputs/epo_vpl.txt")
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--limit",type=int,default=10)
    p.add_argument("--chunk-seconds",type=int,default=15,choices=[5,10,15,20])
    p.add_argument("--device",choices=["cuda","cpu"],default="cuda")
    args=p.parse_args()
    if not 1<=args.limit<=30:p.error("Pilot limited to 1–30 clips")
    root=args.audio_dir.resolve()
    if not root.is_dir():p.error("Audio directory missing")
    if args.output.exists() or args.output.resolve().is_relative_to(root):
        p.error("Choose a new report path outside the audio directory")
    books, groups=chapters(args.text)
    corpus={}
    for line in args.text.read_text(encoding="utf-8-sig").splitlines():
        book,cv,t=line.split(" ",2);corpus[f"{book} {cv}"]=t
    files=[]
    for path in sorted(root.rglob("*.mp3")):
        if path.is_symlink() or path.name.lower() in PROVISIONAL:continue
        m=parse(path.name,books,groups)
        if m:files.append((path,m))
    files=files[:args.limit]
    if not files:p.error("No matching recordings")
    import torch
    from transformers import AutoProcessor, AutoModelForCTC
    if args.device=="cuda" and not torch.cuda.is_available():p.error("CUDA unavailable")
    print(f"Device: {torch.cuda.get_device_name(0) if args.device=='cuda' else 'CPU'}",flush=True)
    print(f"Loading {MODEL}",flush=True)
    processor=AutoProcessor.from_pretrained(MODEL,trust_remote_code=False)
    model=AutoModelForCTC.from_pretrained(MODEL,trust_remote_code=False).eval().to(args.device)
    blank=model.config.pad_token_id
    if blank!=processor.tokenizer.pad_token_id or model.config.inputs_to_logits_ratio!=STRIDE:
        raise ValueError("Unexpected CTC blank/stride")
    report=dict(model=MODEL,model_revision=getattr(model.config,"_commit_hash",None),
                text_sha256=sha(args.text),device=args.device,provisional=True,clips=[],errors=[])
    began=time.monotonic()
    for i,(f,(k,s,e)) in enumerate(files,1):
        try:
            expected=[(f"{k}:{n}",corpus[f"{k}:{n}"]) for n in range(s,e+1)]
            pcm=subprocess.check_output(["ffmpeg","-nostdin","-v","error","-i",str(f),"-map","0:a:0",
                                         "-ac","1","-ar",str(RATE),"-f","s16le","pipe:1"])
            samples=np.frombuffer(pcm,dtype="<i2").astype(np.float32)/32768
            logp,centers=acoustic_scores(samples,processor,model,args.device,args.chunk_seconds)
            result=analyze(expected,samples,logp,centers,processor.tokenizer,blank)
            report["clips"].append(dict(source=str(f.relative_to(root)),source_sha256=sha(f),**result))
            count=sum(v["status"]=="candidate_listen_required" for v in result["verses"])
            print(f"[{i}/{len(files)}] {f.name} — {count}/{len(expected)} candidates",flush=True)
        except Exception as exc:
            report["errors"].append(dict(source=str(f.relative_to(root)),error=str(exc)))
            print(f"ERROR {f.name}: {exc}",flush=True)
            if args.device=="cuda":torch.cuda.empty_cache()
        write_json(args.output,report)
    allv=[v for clip in report["clips"] for v in clip["verses"]]
    report.update(elapsed_seconds=round(time.monotonic()-began,2),expected_verses=sum(e-s+1 for _,(_,s,e) in files),
                  candidates=sum(v["status"]=="candidate_listen_required" for v in allv))
    write_json(args.output,report)
    print(f'{report["candidates"]}/{report["expected_verses"]} candidates; {len(report["errors"])} failed clips; {report["elapsed_seconds"]} seconds. None certified.')
    if report["errors"]:raise SystemExit(1)

if __name__=="__main__":
    main()
