#!/usr/bin/env python3
"""Deduplicate Biblio verse words and produce resumable OmniVoice pronunciation clips."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
from html import escape
import importlib.metadata
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import time
import unicodedata
import zipfile

MODEL = "k2-fsa/OmniVoice"
REFERENCE_TEXT = "En la komenco Dio kreis la ĉielon kaj la teron."
RATE = 24000


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def atomic_json(path, value):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, path)


def clean(token):
    token = unicodedata.normalize("NFC", token)
    while token and not token[0].isalpha():
        token = token[1:]
    while token and not token[-1].isalpha():
        token = token[:-1]
    return token


def inventory(plan):
    counts = Counter()
    spellings = defaultdict(Counter)
    refs = {}
    rows = plan["rows"]
    if len(rows) != 31102 or len({r["ref"] for r in rows}) != len(rows):
        raise ValueError("Expected the complete 31,102-verse export plan.")
    for r in rows:
        for token in r["expected"].split():
            word = clean(token)
            if not word:
                continue
            key = word.lower()
            counts[key] += 1
            spellings[key][word] += 1
            refs.setdefault(key, r["ref"])
    return [{"key":k, "word":spellings[k].most_common(1)[0][0], "count":n,
             "example":refs[k]} for k,n in sorted(counts.items(),key=lambda x:(-x[1],x[0]))]


def filename(key):
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
    return f"word-audio/{digest[:2]}/{digest}.mp3"


def pilot_order(rows):
    bykey = {r["key"]:r for r in rows}
    picked = {}
    def add(key):
        if key in bykey:
            picked[key] = bykey[key]
    for key in ("kaj", "la", "mi", "ne", "dio", "homo", "homoj", "homojn", "estas", "estis",
                "ĉar", "ĝi", "ŝi", "ĵus", "ĝuste", "aŭ", "aŭskultu", "ĥoro", "jesuo", "jerusalem",
                "izrael", "nebukadnecar", "abraham", "ĉielo", "ĉielon", "fariĝis", "malbonfarantoj"):
        add(key)
    for ch in "ĉĝĥĵŝŭ":
        for r in rows:
            if ch in r["key"] and r["key"] not in picked:
                add(r["key"])
                break
    for r in sorted(rows, key=lambda r: (-len(r["key"]), r["key"]))[:6]:
        add(r["key"])
    for r in sorted((r for r in rows if r["count"] == 1 and len(r["key"]) >= 5),
                    key=lambda r: hashlib.sha256(r["key"].encode()).hexdigest())[:8]:
        add(r["key"])
    for r in rows:
        if len(picked) >= 48:
            break
        add(r["key"])
    first = list(picked.values())[:48]
    firstkeys = {r["key"] for r in first}
    return first + [r for r in rows if r["key"] not in firstkeys]


def encode(wav, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as td:
        tmp = Path(td)/"clip.mp3"
        subprocess.run(["ffmpeg","-nostdin","-v","error","-i",str(wav),"-ac","1","-ar",str(RATE),
                        "-c:a","libmp3lame","-b:a","32k",str(tmp)],check=True)
        pcm = subprocess.check_output(["ffmpeg","-nostdin","-v","error","-xerror","-i",str(tmp),
                                       "-ac","1","-ar",str(RATE),"-f","s16le","pipe:1"])
        duration = len(pcm)/(2*RATE)
        if not 0.12 <= duration <= 15 or not any(pcm):
            raise ValueError(f"Unexpected silent/short/long pronunciation: {dest} ({duration:.2f}s)")
        digest = sha(tmp)
        os.replace(tmp,dest)
    return digest, duration


def make_preview(out, rows, db):
    tmp = out/".word-preview.zip"
    page = ['<!doctype html><meta charset="utf-8"><title>Biblio pronunciation pilot</title>',
            '<style>body{font:19px/1.5 Georgia;max-width:700px;margin:auto;padding:20px}audio{width:100%}</style>',
            '<h1>Esperanto pronunciation pilot</h1><p>Actual production MP3s. Listen for missing syllables, stress and extra words.</p>']
    with zipfile.ZipFile(tmp,"w") as z:
        for i,r in enumerate(rows,1):
            if not db.execute("SELECT 1 FROM clips WHERE word=?",(r["key"],)).fetchone():
                continue
            name=f"{i:02d}.mp3"
            z.write(out/filename(r["key"]),name)
            page.append(f'<h2 lang="eo">{escape(r["word"])}</h2><p>{r["count"]} occurrences · {escape(r["example"])}</p><audio controls preload="none" src="{name}"></audio>')
        z.writestr("index.html","".join(page))
    os.replace(tmp,out/"word-listening-samples.zip")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--plan",type=Path,required=True,help="Private verse export-plan.json")
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--reference",type=Path)
    p.add_argument("--device",default="cuda:0")
    p.add_argument("--batch",type=int,default=4)
    p.add_argument("--steps",type=int,default=32)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--list-only",action="store_true")
    mode.add_argument("--all",action="store_true",help="Generate entire inventory (default: 48-word pilot)")
    a=p.parse_args()
    if not 1<=a.batch<=32 or not 1<=a.steps<=64:
        p.error("Invalid batch or decoding steps")
    rows=inventory(json.loads(a.plan.read_text(encoding="utf-8")))
    out=a.output.resolve()
    out.mkdir(mode=0o700,parents=True,exist_ok=True)
    with (out/"words.tsv").open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=["key","word","count","example"],delimiter="\t")
        w.writeheader();w.writerows(rows)
    print(f"{sum(r['count'] for r in rows):,} word occurrences; {len(rows):,} unique word forms; "
          f"{sum(r['count']==1 for r in rows):,} occur exactly once.",flush=True)
    if a.list_only:
        return
    if not a.reference or not a.reference.is_file():
        p.error("Provide --reference with the approved OmniVoice sample WAV")
    from omnivoice import OmniVoice
    import torch
    import soundfile as sf
    identity=dict(model=MODEL,reference_sha256=sha(a.reference),reference_text=REFERENCE_TEXT,
                  corpus_sha256=hashlib.sha256(json.dumps(rows,ensure_ascii=False).encode()).hexdigest(),
                  omnivoice=importlib.metadata.version("omnivoice"),steps=a.steps,
                  method="isolated-word-plus-period-v1",rate=RATE,bitrate=32)
    ident=out/"word-export-plan.json"
    if ident.exists() and json.loads(ident.read_text())!=identity:
        raise ValueError("Different generation plan; choose a separate output directory")
    atomic_json(ident,identity)
    db=sqlite3.connect(out/"word-audit.sqlite")
    db.execute("CREATE TABLE IF NOT EXISTS clips(word TEXT PRIMARY KEY, sha TEXT, seconds REAL)")
    db.commit()
    ordered=pilot_order(rows)
    targets=ordered if a.all else ordered[:48]
    pending=[]
    valid={}
    for r in ordered:
        k=r["key"]; path=out/filename(k)
        prev=db.execute("SELECT sha, seconds FROM clips WHERE word=?",(k,)).fetchone()
        if prev and path.is_file() and sha(path)==prev[0]:
            valid[k]=filename(k)
    pending=[r for r in targets if r["key"] not in valid]
    print(f"{len(valid):,} verified existing clips; {len(pending):,} new clips to generate",flush=True)
    if pending:
        model=OmniVoice.from_pretrained(MODEL,device_map=a.device,
                    dtype=torch.float16 if a.device.startswith("cuda") else torch.float32)
        prompt=model.create_voice_clone_prompt(ref_audio=str(a.reference),ref_text=REFERENCE_TEXT)
        start=time.monotonic()
        i=0; batch=a.batch
        while i<len(pending):
            group=pending[i:i+batch]
            try:
                with torch.inference_mode():
                    audios=model.generate(text=[r["word"]+"." for r in group],language="eo",
                            voice_clone_prompt=[prompt]*len(group),num_step=a.steps)
            except torch.cuda.OutOfMemoryError:
                if batch==1: raise
                batch=max(1,batch//2)
                torch.cuda.empty_cache()
                print(f"GPU memory limit: reducing batch to {batch}",flush=True)
                continue
            if len(audios)!=len(group):
                raise RuntimeError("Unexpected batch result length")
            with tempfile.TemporaryDirectory() as tmp:
                for j,(r,signal) in enumerate(zip(group,audios)):
                    k=r["key"]; dest=out/filename(k); wav=Path(tmp)/f"{j}.wav"
                    if hasattr(signal,"detach"):
                        signal=signal.detach().float().cpu().numpy()
                    sf.write(str(wav),signal,RATE)
                    digest,duration=encode(wav,dest)
                    db.execute("INSERT OR REPLACE INTO clips VALUES(?,?,?)",(k,digest,duration))
                    db.commit()
                    valid[k]=filename(k)
            i+=len(group)
            elapsed=time.monotonic()-start
            per=elapsed/i
            print(f"{i}/{len(pending)} new | {per:.2f}s/word | "
                  f"estimated full inventory remaining {(len(rows)-len(valid))*per/3600:.1f}h",flush=True)
    make_preview(out,ordered[:48],db)
    atomic_json(out/"word-audio-index.json",dict(version=1,complete=len(valid)==len(rows),
                count=len(valid),total=len(rows),words=valid))
    db.close()
    print(f"{len(valid):,}/{len(rows):,} playable clips, {out/'word-listening-samples.zip'}")
    print("No audio deployed. Keep word-export-plan.json and word-audit.sqlite private.")


if __name__=="__main__":
    main()
