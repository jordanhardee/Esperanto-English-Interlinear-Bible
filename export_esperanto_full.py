#!/usr/bin/env python3
"""Resumable private export: one actual MP3 per Bible verse, no publication."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
from html import escape
import json
import math
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import tempfile

from export_esperanto_candidates import encode_interval
from listen_esperanto_pilot import collect, safe, sha

VOICE = "Spomenka"
RATE = 24000
BITRATE = 48
FORMAT = "biblio-verse-export-v1"


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            json.dump(value, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def plan_for(root, review, text, conformer, expected_total, expected_human):
    verses, candidates, recovered = collect(root, review, text, conformer)
    human = dict(candidates)
    for v in recovered:
        if v["ref"] in human:
            raise ValueError("Duplicate recovered reference")
        human[v["ref"]] = v
    total = len(verses)
    print(f"Plan: {len(human):,} human candidates ({len(recovered)} Conformer), "
          f"{total-len(human):,} synthetic replacements, {total:,} total.", flush=True)
    if total != expected_total or len(human) != expected_human:
        raise ValueError("Coverage differs from expected counts; inspect the actual counts before proceeding.")
    books = list(dict.fromkeys(ref.split()[0] for ref in verses))
    rows = []
    for ref, content in verses.items():
        m = re.fullmatch(r"([A-Z0-9]+) (\d+):(\d+)", ref)
        if not m:
            raise ValueError(f"Bad reference {ref}")
        book, c, n = m.groups()
        c, n = int(c), int(n)
        folder = f"{books.index(book)+1:02d}-{book}"
        rel = f"audio/{folder}/{c:03d}/{folder}-{c:03d}-{n:03d}.mp3"
        row = dict(ref=ref, k=f"{book} {c}", start=n, end=n, src=rel,
                   expected=content, narration="human" if ref in human else "synthetic")
        if ref in human:
            h = human[ref]
            row.update(source=h["source"], source_sha256=h["source_sha256"],
                       cut_start=h["start"], cut_end=h["end"],
                       alignment=h["status"], recorded_text_variant=h["recorded_text_variant"])
        else:
            row.update(engine="RHVoice", voice=VOICE)
        rows.append(row)
    if len({r["src"] for r in rows}) != total:
        raise ValueError("Duplicate output filenames")
    return rows


def verify_sources(root, rows):
    sources = {}
    for row in rows:
        if row["narration"] == "human":
            src = row["source"]
            if src in sources and sources[src] != row["source_sha256"]:
                raise ValueError(f"Conflicting source hash: {src}")
            sources[src] = row["source_sha256"]
    for i,(src,digest) in enumerate(sources.items(),1):
        p = safe(root, src)
        if not p.is_file() or sha(p) != digest:
            raise ValueError(f"Missing or changed original recording: {src}")
        if i % 500 == 0:
            print(f"Verified {i}/{len(sources)} source checksums",flush=True)
    print(f"Verified all {len(sources)} selected original source files.",flush=True)


def get_engine_identity():
    rh = Path(shutil.which("RHVoice-test") or "")
    ffmpeg = shutil.which("ffmpeg")
    if not rh.is_file() or not ffmpeg:
        raise RuntimeError("Install rhvoice, rhvoice-esperanto and ffmpeg first.")
    pkgs = subprocess.check_output(["dpkg-query","-W","-f=${Package}=${Version}\n",
                                   "rhvoice","rhvoice-esperanto"],text=True).splitlines()
    # On Debian these packages include the engine and Esperanto voice files.
    return dict(rhvoice_exe_sha256=sha(rh.resolve()),packages=pkgs,
                ffmpeg=subprocess.check_output([ffmpeg,"-version"],text=True).splitlines()[0])


def decode_duration(path):
    pcm = subprocess.check_output(["ffmpeg","-nostdin","-v","error","-xerror","-i",str(path),
                                   "-map","0:a:0","-ac","1","-ar",str(RATE),"-f","s16le","pipe:1"])
    if not pcm or len(pcm)%2:
        raise ValueError(f"Empty or invalid decoded audio: {path}")
    duration = len(pcm)/(2*RATE)
    if not math.isfinite(duration) or duration <= 0.05:
        raise ValueError(f"Implausibly short audio: {path}")
    return duration


def make_synthetic(text, dest, wav):
    subprocess.run(["RHVoice-test","-p",VOICE,"-o",str(wav)],
                   input=(text+"\n").encode("utf-8"),check=True)
    if not wav.is_file() or wav.stat().st_size <= 44:
        raise ValueError("RHVoice gave no usable audio.")
    subprocess.run(["ffmpeg","-nostdin","-v","error","-n","-i",str(wav),
                    "-map","0:a:0","-map_metadata","-1","-ac","1","-ar",str(RATE),
                    "-c:a","libmp3lame","-b:a",f"{BITRATE}k",str(dest)],check=True)


def row_key(row):
    return hashlib.sha256(json.dumps(row,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def export_one(root, out, row):
    dest = safe(out,row["src"])
    checkpoint = safe(out, "audit/"+row["src"][len("audio/"):-4]+".json")
    key = row_key(row)
    # A previously fully decoded, hash-identical file needs no re-encoding.
    if checkpoint.is_file() and dest.is_file():
        done=read(checkpoint)
        if done.get("row_key")==key and done.get("mp3_sha256")==sha(dest):
            return done
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent,prefix=".verse-") as td:
        temp=Path(td)/"verse.mp3"
        if row["narration"]=="human":
            encode_interval(safe(root,row["source"]),temp,row["cut_start"],row["cut_end"],BITRATE)
        else:
            make_synthetic(row["expected"],temp,Path(td)/"speech.wav")
        duration=decode_duration(temp)
        if row["narration"]=="human" and abs(duration-(row["cut_end"]-row["cut_start"]))>0.15:
            raise ValueError(f"Cut duration mismatch for {row['ref']}: {duration:.3f}s")
        result=dict(ref=row["ref"],narration=row["narration"],src=row["src"],row_key=key,
                    mp3_sha256=sha(temp),duration_seconds=round(duration,5),bytes=temp.stat().st_size)
        os.replace(temp,dest)
        atomic_json(checkpoint,result)
    return result


def synthetic_preview(out, rows):
    if not rows:
        return
    # Preview of actual production-format synthetic files, not a second inference run.
    choices=sorted(rows,key=lambda r:(len(r["expected"]),r["ref"]))
    rng=random.Random(2026)
    picked=[]
    for i in range(3):
        group=choices[i*len(choices)//3:(i+1)*len(choices)//3]
        picked.extend(rng.sample(group,min(3,len(group))))
    with tempfile.TemporaryDirectory(dir=out,prefix=".synthetic-preview-") as td:
        stage=Path(td)/"preview"
        stage.mkdir()
        cards=[]
        for i,row in enumerate(picked,1):
            name=f"{i:02d}.mp3"
            shutil.copyfile(out/row["src"],stage/name)
            cards.append(f'<section><h2>{escape(row["ref"])}</h2><p lang="eo">{escape(row["expected"])}</p><audio controls preload="none" src="{name}"></audio></section>')
        (stage/"index.html").write_text('''<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Biblio synthetic narration samples</title><style>body{font:18px/1.55 Georgia,serif;background:#f7f0e6;color:#30241e;max-width:760px;margin:auto;padding:20px}section{background:white;border:1px solid #dfd2bf;border-radius:8px;padding:16px;margin:14px 0}audio{width:100%}h1,h2{color:#651e31}</style><h1>Synthetic narration</h1><p>Actual exported verse MP3s. Voice: RHVoice Spomenka. Private listening review; pronunciation is not yet verified.</p>'''+''.join(cards),encoding="utf-8")
        z=Path(shutil.make_archive(str(Path(td)/"samples"),"zip",root_dir=stage))
        z.chmod(0o600)
        os.replace(z,out/"synthetic-listening-samples.zip")
    print(f"Listen to synthetic samples now: {out/'synthetic-listening-samples.zip'}",flush=True)


def run(root, out, plan, jobs, synthetic_only):
    rows=plan["rows"]
    planpath=out/"export-plan.json"
    if out.exists():
        if not planpath.is_file() or read(planpath)!=plan:
            raise ValueError("Output exists with no matching immutable export plan. Use a new directory.")
    else:
        out.mkdir(mode=0o700,parents=True)
        atomic_json(planpath,plan)
    synthetic=[v for v in rows if v["narration"]=="synthetic"]
    human=[v for v in rows if v["narration"]=="human"]
    results={}
    total=len(rows)
    # Do the small synthetic set first so the user can listen before the long export completes.
    for label, batch in [("synthetic",synthetic),("human",[] if synthetic_only else human)]:
        if not batch:
            continue
        # RHVoice is run serially; FFmpeg cuts use bounded parallel batches.
        workers=1 if label=="synthetic" else jobs
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for offset in range(0,len(batch),128):
                chunk=batch[offset:offset+128]
                for result in pool.map(lambda row:export_one(root,out,row),chunk):
                    if result["ref"] in results:
                        raise ValueError("Duplicate result")
                    results[result["ref"]]=result
                print(f"{label}: {min(offset+len(chunk),len(batch)):,}/{len(batch):,} verified",flush=True)
        if label=="synthetic":
            synthetic_preview(out,synthetic)
    if synthetic_only:
        print("Synthetic generation complete; run again without --synthetic-only for all human verses.",flush=True)
        return
    if len(results)!=total or set(results)!={r["ref"] for r in rows}:
        raise ValueError("Coverage incomplete; no ready-to-stage manifest written.")
    actual_paths={p.relative_to(out).as_posix() for p in (out/"audio").rglob("*.mp3")}
    if actual_paths!={r["src"] for r in rows}:
        raise ValueError("Unexpected files in export directory; no manifest written.")
    # Compatible with the existing Biblio loader: raw relative audio/ URLs and one-verse ranges.
    tracks=[dict(k=r["k"],start=r["start"],end=r["end"],src=r["src"],
                 narration=r["narration"],provisional=True) for r in rows]
    atomic_json(out/"audio-index.json",dict(version=1,tracks=tracks,coverage={
        "total":total,"human":len(human),"synthetic":len(synthetic)},
        status="complete_files_pending_spot_review"))
    atomic_json(out/"export-report.json",dict(status="complete_files_pending_spot_review",
        total=total,human=len(human),synthetic=len(synthetic),bytes=sum(r["bytes"] for r in results.values()),
        duration_seconds=round(sum(r["duration_seconds"] for r in results.values()),3),
        checks="Each encoded MP3 decoded successfully; per-file SHA-256 recorded. Not human-verified in full.",
        files=[results[r["ref"]] for r in rows]))
    print(f"Complete local export: {total:,} playable files ({len(human):,} human; {len(synthetic):,} synthetic).")
    print(f"Staging manifest: {out/'audio-index.json'}")
    print("No files have been deployed. Keep export-plan.json and audit private.")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("audio_dir",type=Path)
    p.add_argument("review_dir",type=Path)
    p.add_argument("--conformer",type=Path,required=True)
    p.add_argument("--text",type=Path,default=Path(__file__).resolve().parent/"inputs/epo_vpl.txt")
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--jobs",type=int,default=4)
    p.add_argument("--expect-total",type=int,default=31102)
    p.add_argument("--expect-human",type=int,default=30850)
    p.add_argument("--synthetic-only",action="store_true",help="Generate synthetic clips first for a listening review; resume later.")
    a=p.parse_args()
    root,review,out=[x.resolve() for x in (a.audio_dir,a.review_dir,a.output)]
    if not 1<=a.jobs<=12 or any(x.is_relative_to(out) or out.is_relative_to(x) for x in (root,review)):
        p.error("Choose a separate output directory and 1–12 workers.")
    rows=plan_for(root,review,a.text,a.conformer,a.expect_total,a.expect_human)
    verify_sources(root,rows)
    plan=dict(format=FORMAT,text_sha256=sha(a.text),bitrate_kbps=BITRATE,sample_rate=RATE,
              encoder=get_engine_identity(),rows=rows)
    run(root,out,plan,a.jobs,a.synthetic_only)


if __name__=="__main__":
    main()
