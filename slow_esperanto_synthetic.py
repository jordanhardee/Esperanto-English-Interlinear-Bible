#!/usr/bin/env python3
"""Loss-minimized pitch-preserving retiming of the completed synthetic verse export."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile

from replace_esperanto_synthetic import (
    TOTAL, HUMAN, SYNTHETIC, RATE, sha, read, write, row_key, require,
    decoded_duration, verify_export, preview,
)


def retime(original, dest, row, speed, old):
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as td:
        tmp = Path(td) / "verse.mp3"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(original),
                        "-map", "0:a:0", "-map_metadata", "-1",
                        "-af", f"atempo={speed}", "-ac", "1", "-ar", str(RATE),
                        "-c:a", "libmp3lame", "-b:a", "48k", str(tmp)], check=True)
        duration = decoded_duration(tmp)
        expected = old["duration_seconds"] / speed
        require(abs(duration - expected) <= max(.25, expected * .08),
                f"Unexpected retimed duration for {row['ref']}: {duration:.2f}s vs {expected:.2f}s")
        result = dict(ref=row["ref"], narration="synthetic", src=row["src"], row_key=row_key(row),
                      mp3_sha256=sha(tmp), duration_seconds=duration, bytes=tmp.stat().st_size)
        os.replace(tmp, dest)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--speed", type=float, default=.75)
    a = p.parse_args()
    source, out = a.source.resolve(), a.output.resolve()
    require(.5 <= a.speed <= 1, "Speed must be between 0.5 and 1.0")
    require(not source.is_relative_to(out) and not out.is_relative_to(source), "Independent output required")
    old_plan, old_results, index = verify_export(source)
    require(all(r.get("engine") == "OmniVoice" and "tempo_factor" not in r
                for r in old_plan["rows"] if r["narration"] == "synthetic"),
            "Use the original normal-speed OmniVoice export; don't compound retiming")
    plan = dict(old_plan)
    plan["synthetic_encoder"] = dict(old_plan["synthetic_encoder"], tempo_factor=a.speed,
                                    tempo_filter="ffmpeg atempo, pitch preserved")
    plan["rows"] = [dict(r, tempo_factor=a.speed) if r["narration"] == "synthetic" else r
                    for r in old_plan["rows"]]
    if out.exists():
        require((out/"export-plan.json").is_file() and read(out/"export-plan.json")==plan,
                "Output already exists with another plan")
    else:
        out.mkdir(mode=0o700,parents=True)
        write(out/"export-plan.json",plan)
    results = {}
    synth = [r for r in plan["rows"] if r["narration"]=="synthetic"]
    for i, row in enumerate(synth,1):
        original, dest = source/row["src"], out/row["src"]
        old = old_results[row["ref"]]
        require(original.is_file() and sha(original)==old["mp3_sha256"], f"Source changed: {row['ref']}")
        checkpoint = out/"audit"/(row["src"][6:-4]+".json")
        cached = read(checkpoint) if checkpoint.is_file() else {}
        if dest.is_file() and cached.get("row_key")==row_key(row) and cached.get("mp3_sha256")==sha(dest):
            result = cached
        else:
            result = retime(original,dest,row,a.speed,old)
            write(checkpoint,result)
        results[row["ref"]]=result
        if i%20==0 or i==len(synth):
            print(f"Synthetic slowed and verified: {i}/{len(synth)}",flush=True)
    preview(out,synth)
    print(f"Preview: {out/'synthetic-listening-samples.zip'}",flush=True)
    # Read-only shared human clips: hard links save 2.4 GB, and no source is ever edited.
    for i,row in enumerate((r for r in plan["rows"] if r["narration"]=="human"),1):
        original,dest=source/row["src"],out/row["src"]
        result=old_results[row["ref"]]
        require(original.is_file() and sha(original)==result["mp3_sha256"],f"Source changed: {row['ref']}")
        dest.parent.mkdir(parents=True,exist_ok=True)
        if not dest.exists():
            os.link(original,dest)
        require(dest.is_file() and sha(dest)==result["mp3_sha256"],f"Output differs: {row['ref']}")
        results[row["ref"]]=result
        if i%5000==0 or i==HUMAN:
            print(f"Human byte-for-byte preserved: {i:,}/{HUMAN:,}",flush=True)
    require({f.relative_to(out).as_posix() for f in (out/"audio").rglob("*.mp3")} ==
            {r["src"] for r in plan["rows"]} and len(results)==TOTAL,"Incomplete output")
    report=dict(status="complete_files_pending_spot_review",total=TOTAL,human=HUMAN,
                synthetic=SYNTHETIC,bytes=sum(r["bytes"] for r in results.values()),
                duration_seconds=round(sum(r["duration_seconds"] for r in results.values()),3),
                checks="Human SHA-256 unchanged; retimed synthetic files decoded and duration checked. Listening review pending.",
                synthetic_encoder=plan["synthetic_encoder"],files=[results[r["ref"]] for r in plan["rows"]])
    index["status"]=report["status"]
    write(out/"export-report.json",report)
    write(out/"audio-index.json",index)
    print(f"Complete: {TOTAL:,} files; {HUMAN:,} human unchanged, {SYNTHETIC} synthetic at {a.speed:.0%} tempo.")
    print("Local only. Human clips are hard-linked; never edit them in place. Keep audit, plan and report private.")


if __name__=="__main__":
    main()
