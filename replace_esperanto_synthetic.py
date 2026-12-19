#!/usr/bin/env python3
"""Replace only synthetic Biblio verse recordings using a generated reference voice."""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import zipfile
from html import escape

REFERENCE_TEXT = "En la komenco Dio kreis la ĉielon kaj la teron."
MODEL = "k2-fsa/OmniVoice"
TOTAL, HUMAN, SYNTHETIC = 31102, 30850, 252
RATE = 24000


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    os.replace(tmp, path)


def row_key(row):
    return hashlib.sha256(json.dumps(row, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def decoded_duration(path):
    pcm = subprocess.check_output(["ffmpeg", "-nostdin", "-v", "error", "-xerror",
        "-i", str(path), "-map", "0:a:0", "-ac", "1", "-ar", str(RATE), "-f", "s16le", "pipe:1"])
    require(len(pcm) > 2400 and len(pcm) % 2 == 0 and any(pcm), f"Empty or silent audio: {path}")
    return round(len(pcm) / (RATE * 2), 5)


def verify_export(source, total=TOTAL, human=HUMAN, synthetic=SYNTHETIC):
    plan, report, index = [read(source / name) for name in
        ("export-plan.json", "export-report.json", "audio-index.json")]
    rows = plan["rows"]
    results = {r["ref"]: r for r in report["files"]}
    tracks = {r["src"]: r for r in index["tracks"]}
    require(plan["format"] == "biblio-verse-export-v1" and plan["sample_rate"] == RATE
            and plan["bitrate_kbps"] == 48, "Unexpected source export format")
    require(len(rows) == len(results) == len(tracks) == len(report["files"]) == len(index["tracks"]) == total,
            "Incomplete/duplicate export records")
    require(len({r["ref"] for r in rows}) == len({r["src"] for r in rows}) == total, "Duplicate plan")
    require(sum(r["narration"] == "human" for r in rows) == human
            and sum(r["narration"] == "synthetic" for r in rows) == synthetic, "Unexpected narration counts")
    for r in rows:
        path = r["src"]
        require(re.fullmatch(r"audio/\d{2}-[A-Z0-9]+/\d{3}/\d{2}-[A-Z0-9]+-\d{3}-\d{3}\.mp3", path), f"Unsafe path: {path}")
        old = results[r["ref"]]
        track = tracks[path]
        require(old["row_key"] == row_key(r) and old["src"] == path
                and old["narration"] == r["narration"], f"Inconsistent report: {r['ref']}")
        require(all(track[k] == r[k] for k in ("k", "start", "end", "src", "narration")), f"Inconsistent index: {r['ref']}")
    return plan, results, index


def synthesize(row, dest, synth):
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as td:
        wav, mp3 = Path(td) / "voice.wav", Path(td) / "voice.mp3"
        synth(row["expected"], wav)
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-n", "-i", str(wav),
            "-map", "0:a:0", "-map_metadata", "-1", "-ac", "1", "-ar", str(RATE),
            "-c:a", "libmp3lame", "-b:a", "48k", str(mp3)], check=True)
        duration = decoded_duration(mp3)
        result = dict(ref=row["ref"], narration="synthetic", src=row["src"],
                      row_key=row_key(row), mp3_sha256=sha(mp3),
                      duration_seconds=duration, bytes=mp3.stat().st_size)
        os.replace(mp3, dest)
    return result


def preview(out, rows):
    ordered = sorted(rows, key=lambda r: len(r["expected"]))
    choices = [ordered[i * (len(ordered) - 1) // 8] for i in range(9)]
    page = ['<!doctype html><meta charset="utf-8"><title>Biblio OmniVoice review</title>',
            '<style>body{font:18px/1.5 Georgia;max-width:760px;margin:30px auto;padding:12px}audio{width:100%}</style>',
            '<h1>OmniVoice verse samples</h1><p>Actual exported MP3 files, generated from the same synthetic reference voice.</p>']
    temp = out / ".synthetic-preview.zip"
    with zipfile.ZipFile(temp, "w", compression=zipfile.ZIP_STORED) as z:
        for i, row in enumerate(choices, 1):
            name = f"{i:02d}.mp3"
            z.write(out / row["src"], name)
            page.append(f'<h2>{escape(row["ref"])}</h2><p lang="eo">{escape(row["expected"])}</p><audio controls preload="none" src="{name}"></audio>')
        z.writestr("index.html", "".join(page))
    os.replace(temp, out / "synthetic-listening-samples.zip")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--reference", type=Path, required=True)
    p.add_argument("--device", default="cuda:0")
    a = p.parse_args()
    source, out, reference = (x.resolve() for x in (a.source, a.output, a.reference))
    require(not source.is_relative_to(out) and not out.is_relative_to(source),
            "Choose an independent output directory")
    require(reference.is_file(), "Reference WAV missing")
    old_plan, old_results, index = verify_export(source)
    identity = dict(model=MODEL, package=importlib.metadata.version("omnivoice"),
                    torch=importlib.metadata.version("torch"), reference_sha256=sha(reference),
                    reference_text=REFERENCE_TEXT, language="eo", device=a.device, num_step=32)
    plan = dict(old_plan)
    plan["synthetic_encoder"] = identity
    plan["rows"] = [dict(r, engine="OmniVoice", voice="generated-reference", voice_reference_sha256=identity["reference_sha256"])
                    if r["narration"] == "synthetic" else r for r in old_plan["rows"]]
    if out.exists():
        require((out / "export-plan.json").is_file() and read(out / "export-plan.json") == plan,
                "Output already exists with a different plan; choose another directory")
    else:
        out.mkdir(mode=0o700, parents=True)
        write(out / "export-plan.json", plan)
    rows = plan["rows"]
    synth_rows = [r for r in rows if r["narration"] == "synthetic"]
    results = {}
    synth = None
    for i, row in enumerate(synth_rows, 1):
        dest = out / row["src"]
        checkpoint = out / "audit" / (row["src"][6:-4]+".json")
        cached = read(checkpoint) if checkpoint.is_file() else {}
        if dest.is_file() and cached.get("row_key") == row_key(row) and cached.get("mp3_sha256") == sha(dest):
            result = cached
        else:
            if synth is None:
                import torch
                import soundfile as sf
                from omnivoice import OmniVoice
                model = OmniVoice.from_pretrained(MODEL, device_map=a.device,
                    dtype=torch.float16 if a.device.startswith("cuda") else torch.float32)
                prompt = model.create_voice_clone_prompt(ref_audio=str(reference), ref_text=REFERENCE_TEXT)
                def synth(text, wav):
                    with torch.inference_mode():
                        audio = model.generate(text=text, language="eo", voice_clone_prompt=prompt, num_step=32)[0]
                    if hasattr(audio, "detach"):
                        audio = audio.detach().float().cpu().numpy()
                    sf.write(str(wav), audio, RATE)
            result = synthesize(row, dest, synth)
            write(checkpoint, result)
        results[row["ref"]] = result
        print(f"{i}/{len(synth_rows)} OmniVoice: {row['ref']} ({result['duration_seconds']:.2f}s)", flush=True)
    preview(out, synth_rows)
    print(f"Listening samples: {out / 'synthetic-listening-samples.zip'}", flush=True)
    # Only copy verified existing human MP3s. No human clips are re-encoded.
    for i, row in enumerate((r for r in rows if r["narration"] == "human"), 1):
        original, dest = source / row["src"], out / row["src"]
        result = old_results[row["ref"]]
        require(original.is_file() and sha(original) == result["mp3_sha256"], f"Source changed: {row['ref']}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            require(sha(dest) == result["mp3_sha256"], f"Existing output differs: {row['ref']}")
        else:
            # Independent file; reflink if supported, otherwise a normal copy.
            subprocess.run(["cp", "--reflink=auto", "--", str(original), str(dest)], check=True)
            require(sha(dest) == result["mp3_sha256"], f"Copied audio differs: {row['ref']}")
        results[row["ref"]] = result
        if i % 5000 == 0 or i == HUMAN:
            print(f"Human MP3s preserved byte-for-byte: {i:,}/{HUMAN:,}", flush=True)
    actual = {f.relative_to(out).as_posix() for f in (out / "audio").rglob("*.mp3")}
    require(actual == {r["src"] for r in rows} and len(results) == TOTAL, "Incomplete output")
    report = dict(status="complete_files_pending_spot_review", total=TOTAL, human=HUMAN,
        synthetic=SYNTHETIC, bytes=sum(r["bytes"] for r in results.values()),
        duration_seconds=round(sum(r["duration_seconds"] for r in results.values()), 3),
        checks="Human files SHA-256 identical to verified source export; new synthetic MP3s decoded successfully. Pronunciation pending listening review.",
        synthetic_encoder=identity, files=[results[r["ref"]] for r in rows])
    for track in index["tracks"]:
        if track["narration"] == "synthetic":
            track["engine"] = "OmniVoice"
    index["status"] = report["status"]
    write(out / "export-report.json", report)
    write(out / "audio-index.json", index)
    print(f"Complete: {TOTAL:,} files; {HUMAN:,} unchanged human and {SYNTHETIC} OmniVoice.")
    print("Local only; nothing deployed. Keep audit, plan, and report private.")


if __name__ == "__main__":
    main()
