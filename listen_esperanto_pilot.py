#!/usr/bin/env python3
"""Cut real, deployment-format MP3s for an offline, human listening pilot."""
import argparse
from collections import Counter, defaultdict
import hashlib
from html import escape
import json
import math
from pathlib import Path
import random
import re
import shutil
import tempfile
from urllib.parse import quote

from export_esperanto_candidates import encode_interval
from pilot_esperanto_conformer import allowed_interval, normalize, supported

CANDIDATE = "candidate_listen_required"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def safe(root, relative):
    rel = Path(relative)
    path = root / rel
    if rel.is_absolute() or not path.resolve().is_relative_to(root) or path.is_symlink():
        raise ValueError(f"Unsafe path: {relative}")
    return path


def interval(report, start, end):
    return (all(isinstance(t, (int, float)) and math.isfinite(t) for t in (start, end))
            and 0 <= start < end <= report["duration_seconds"])


def collect(root, review, text_path, conformer=None):
    verses = {}
    for line in text_path.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        b, cv, content = line.split(" ", 2)
        verses[f"{b} {cv}"] = content
    expected_hash = sha(text_path)
    summary = read(review / "review-summary.json")
    if summary["mode"] != "all":
        raise ValueError("Use the full, integrated review directory.")
    reports = {}
    counts = Counter()
    for row in summary["clips"]:
        path = safe(review, row["report"])
        r = read(path)
        if r["identity"]["source"] != row["source"] or r["identity"]["text_sha256"] != expected_hash:
            raise ValueError(f"Stale or inconsistent report: {path}")
        if row["source"] in reports:
            raise ValueError("Duplicate source in review summary")
        reports[row["source"]] = (r, path)
        counts.update(v["ref"] for v in r["verses"])
    overlaps = set(summary.get("overlapping_refs", []))
    resolutions = summary.get("resolved_overlaps", {})
    missing = set(summary["missing_candidate_refs"])
    eligible = {}
    for source, (r, _) in reports.items():
        for v in r["verses"]:
            ref = v["ref"]
            if v["status"] != CANDIDATE or ref in overlaps or ref in missing:
                continue
            chosen = resolutions.get(ref)
            if chosen:
                if source != chosen["source"]:
                    continue
                if (r["identity"]["audio_sha256"], v["start"], v["end"]) != (
                    chosen["audio_sha256"], chosen["start"], chosen["end"]):
                    raise ValueError(f"Changed overlap selection: {ref}")
            elif counts[ref] != 1:
                continue
            if ref not in verses or not interval(r, v["start"], v["end"]):
                raise ValueError(f"Invalid candidate: {ref}")
            if ref in eligible:
                raise ValueError(f"Duplicate candidate: {ref}")
            eligible[ref] = dict(ref=ref, source=source, start=v["start"], end=v["end"],
                                 expected=verses[ref], source_sha256=r["identity"]["audio_sha256"],
                                 status="alignment candidate",
                                 recorded_text_variant=v.get("recorded_text_variant"))
    recovered = []
    if conformer:
        diagnostic = read(conformer)
        if diagnostic["algorithm"] != "conformer-exact-diagnostic-v1":
            raise ValueError("Unexpected Conformer report")
        seen = set()
        for t in diagnostic["proposals"]:
            if not t["supported"]:
                continue
            ref, source, i = t["ref"], t["source"], t["index"]
            r, rp = reports[source]
            old = r["verses"][i]
            if (ref in seen or ref not in missing or ref in overlaps or ref in eligible
                or ref not in verses or old["ref"] != ref or old["status"] == CANDIDATE
                or sha(rp) != t["prior_report_sha256"]
                or r["identity"]["audio_sha256"] != t["audio_sha256"]
                or t["expected"] != verses[ref]
                or not supported(t["checks"])
                or any(normalize(c["recognized"]) != normalize(verses[ref]) for c in t["checks"])
                or not allowed_interval(r, i, t["start"], t["end"])):
                raise ValueError(f"Stale or invalid Conformer proposal: {ref}")
            if any(x["source"] == source and max(x["start"], t["start"]) < min(x["end"], t["end"])
                   for x in recovered):
                raise ValueError(f"Overlapping Conformer proposals: {ref}")
            seen.add(ref)
            recovered.append(dict(ref=ref, source=source, start=t["start"], end=t["end"],
                                  expected=verses[ref], source_sha256=t["audio_sha256"],
                                  status="Conformer candidate — not integrated",
                                  recorded_text_variant=None))
        if len(recovered) != diagnostic["supported"]:
            raise ValueError("Conformer count does not match the diagnostic")
    return verses, eligible, recovered


def adjoining(a, b):
    ab, ac, av = re.fullmatch(r"([A-Z0-9]+) (\d+):(\d+)", a["ref"]).groups()
    bb, bc, bv = re.fullmatch(r"([A-Z0-9]+) (\d+):(\d+)", b["ref"]).groups()
    return (a["source"] == b["source"] and ab == bb and ac == bc
            and int(bv) == int(av) + 1 and abs(a["end"] - b["start"]) < 0.000001)


def select(eligible, recovered, seed, random_count):
    rng = random.Random(seed)
    source_groups = defaultdict(list)
    for row in eligible.values():
        source_groups[row["source"]].append(row)
    runs = []
    for source, rows in sorted(source_groups.items()):
        current = []
        for v in sorted(rows, key=lambda row: row["start"]):
            if current and not adjoining(current[-1], v):
                if len(current) >= 4:
                    runs.append(current)
                current = []
            current.append(v)
        if len(current) >= 4:
            runs.append(current)
    chosen = []
    used = set()
    # Deliberately sample different areas of the Bible, not just Genesis.
    for books in [("GEN", "EXO", "LEV", "NUM", "DEU"), ("PSA", "PRO", "JOB"),
                  ("ISA", "JER", "EZE", "DAN"), ("MAT", "MRK", "LUK", "JHN", "JOH"),
                  ("ROM", "1CO", "2CO", "GAL", "EPH", "HEB", "REV")]:
        options = [r for r in runs if r[0]["ref"].split()[0] in books and r[0]["source"] not in used]
        if options:
            r = rng.choice(options)
            offset = rng.randrange(max(1, len(r) - 7))
            picked = r[offset:offset+8]
            chosen.append(("Consecutive verses", picked))
            used.add(r[0]["source"])
    refs = {v["ref"] for _, rows in chosen for v in rows}
    pool = sorted((v for v in eligible.values() if v["ref"] not in refs), key=lambda v: v["ref"])
    for v in rng.sample(pool, min(random_count, len(pool))):
        chosen.append(("Randomly selected alignment", [v]))
    for v in recovered:
        chosen.append(("Latest Conformer recovery", [v]))
    if not chosen:
        raise ValueError("No eligible pilot samples")
    return chosen


def build(root, out, groups, bitrate):
    originals = {}
    rows = []
    panels = []
    audio = out / "audio"
    audio.mkdir()
    for gnum, (label, samples) in enumerate(groups, 1):
        first, last = samples[0], samples[-1]
        source = safe(root, first["source"])
        key = first["source"]
        if key not in originals:
            if sha(source) != first["source_sha256"]:
                raise ValueError(f"Source changed: {key}")
            original = f"audio/original-{len(originals)+1:03d}.mp3"
            shutil.copyfile(source, out / original)
            if sha(out / original) != first["source_sha256"]:
                raise ValueError(f"Original copy mismatch: {key}")
            originals[key] = original
        original = originals[key]
        items = []
        urls = []
        for v in samples:
            if v["source"] != key or v["source_sha256"] != first["source_sha256"]:
                raise ValueError("Unexpected mixed sources in a listening group")
            ref = v["ref"]
            slug = re.sub(r"[^A-Za-z0-9_-]", "-", ref)
            rel = f"audio/{slug}.mp3"
            dest = out / rel
            encode_interval(source, dest, v["start"], v["end"], bitrate)
            if not dest.is_file() or not dest.stat().st_size:
                raise ValueError(f"No MP3 emitted for {ref}")
            rows.append(dict(v, path=rel, original=original, mp3_sha256=sha(dest)))
            urls.append(quote(rel))
            variant = v["recorded_text_variant"]
            warning = ('<p class="warning">Recorded wording variant: '+escape(str(variant))+'</p>') if variant else ""
            items.append(f'<li><strong>{escape(ref)}</strong> <span class="muted">{v["start"]:.3f}–{v["end"]:.3f} s</span>'
                         f'<p lang="eo">{escape(v["expected"])}</p>{warning}'
                         f'<audio controls preload="none" src="{quote(rel)}"></audio></li>')
        group_id = f"g{gnum}"
        data = escape(json.dumps(urls), quote=True)
        summary = f'{first["ref"]} – {last["ref"]}' if len(samples)>1 else first["ref"]
        panels.append(f'<section id="{group_id}"><h2>{escape(summary)} <small>{escape(label)}</small></h2>'
                      f'<p class="muted">{escape(key)}</p><div class="compare">'
                      f'<div><b>Original recording</b><audio class="original" controls preload="metadata" src="{quote(original)}"></audio>'
                      f'<button class="original-start" data-start="{first["start"]}" data-end="{last["end"]}">Play matching original passage</button></div>'
                      f'<div><b>Individual MP3s in sequence</b><audio class="sequence" controls preload="none"></audio>'
                      f'<button class="sequence-start" data-files="{data}">Play {len(samples)} cut verse(s)</button></div></div>'
                      f'<ol>{"".join(items)}</ol><label>Listening notes <textarea rows="2" placeholder="Missing syllable, extra words, pause, etc."></textarea></label></section>')
        print(f"{len(rows)} MP3 cuts written", flush=True)
    page = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Biblio · Private listening pilot</title><style>
*{box-sizing:border-box}body{margin:0;background:#f7f0e6;color:#30241e;font:17px/1.5 Georgia,serif}header{background:#651e31;color:#ffe6af;padding:24px}main{max-width:900px;margin:auto;padding:20px}h1,h2{line-height:1.2}h2{font-size:1.35rem;margin-top:0;color:#651e31}h2 small,.muted{font:13px/1.4 system-ui;color:#706358}h2 small{display:block;margin-top:5px}section{background:#fffefa;border:1px solid #dfd2bf;border-radius:9px;padding:20px;margin:18px 0}audio{width:100%;display:block;margin:7px 0}.compare{display:grid;grid-template-columns:1fr 1fr;gap:18px}ol{padding-left:24px}li{padding:9px 0;border-top:1px solid #e1d6c7}li p{margin:4px 0}button,textarea{font:15px system-ui}button{cursor:pointer;padding:9px 12px;background:#651e31;color:white;border:none;border-radius:5px}textarea{display:block;width:100%;margin-top:5px;padding:8px}.warning{color:#8b420b}@media(max-width:600px){.compare{grid-template-columns:1fr}section{padding:14px}}</style></head>
<body><header><h1>Biblio · Private listening pilot</h1><p>Real verse MP3s · not released or certified</p></header><main>
<p>Listen to the original passage and then the actual encoded cuts. Read the verse text as each cut plays. Check for clipped syllables, missing or repeated words, mismatches, and pauses between verses. The original files are unchanged copies; sequence playback switches between the independent MP3s just as a verse player does.</p>
<p>All recordings are human narration. Conformer candidates have not yet been integrated. Synthetic replacement audio is not part of this cutting test.</p>
<button id="save">Download listening notes</button>
"""
    script = """<script>
function pauseOthers(a){document.querySelectorAll('audio').forEach(b=>{if(b!==a)b.pause()})}
document.querySelectorAll('audio').forEach(a=>a.addEventListener('play',()=>pauseOthers(a)));
document.querySelectorAll('.original-start').forEach(b=>b.onclick=()=>{const a=b.closest('section').querySelector('.original');a.pause();const start=Number(b.dataset.start),end=Number(b.dataset.end);const go=()=>{a.currentTime=start;a.play().catch(console.error)};if(a.readyState)go();else a.addEventListener('loadedmetadata',go,{once:true});a.ontimeupdate=()=>{if(a.currentTime>=end){a.pause();a.ontimeupdate=null}};});
document.querySelectorAll('.sequence-start').forEach(b=>b.onclick=()=>{const a=b.closest('section').querySelector('.sequence'),files=JSON.parse(b.dataset.files);let i=0;const next=()=>{if(i<files.length){a.src=files[i++];a.play().catch(console.error)}else a.onended=null};a.onended=next;next()});
document.getElementById('save').onclick=()=>{const notes=[...document.querySelectorAll('section')].map(s=>({passage:s.querySelector('h2').innerText,notes:s.querySelector('textarea').value}));const url=URL.createObjectURL(new Blob([JSON.stringify(notes,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='biblio-listening-notes.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)};
</script></main></body></html>"""
    (out / "index.html").write_text(page + "\n".join(panels) + script, encoding="utf-8")
    (out / "pilot-manifest.json").write_text(json.dumps(dict(status="private_unverified_listening_pilot",
        bitrate_kbps=bitrate, files=rows), ensure_ascii=False, indent=2), encoding="utf-8")
    return len(rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("audio_dir", type=Path)
    p.add_argument("review_dir", type=Path)
    p.add_argument("--conformer", type=Path)
    p.add_argument("--text", type=Path, default=Path(__file__).resolve().parent / "inputs/epo_vpl.txt")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--bitrate", choices=[32, 48, 64], type=int, default=48)
    p.add_argument("--random", type=int, default=20)
    p.add_argument("--seed", type=int, default=2026)
    a = p.parse_args()
    root, review, out = (x.resolve() for x in (a.audio_dir, a.review_dir, a.output))
    zip_path = out.with_name(out.name + ".zip")
    if not 0 <= a.random <= 100 or out.exists() or zip_path.exists() or out.is_relative_to(root) or out.is_relative_to(review) or root.is_relative_to(out) or review.is_relative_to(out):
        p.error("Choose a new output directory separate from all inputs, and 0–100 random samples.")
    _, eligible, recovered = collect(root, review, a.text, a.conformer)
    groups = select(eligible, recovered, a.seed, a.random)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".biblio-pilot-") as td:
        stage = Path(td) / out.name
        stage.mkdir(mode=0o700)
        count = build(root, stage, groups, a.bitrate)
        archive = shutil.make_archive(str(Path(td) / out.name), "zip", root_dir=stage)
        stage.rename(out)
        Path(archive).chmod(0o600)
        Path(archive).rename(zip_path)
    print(f"Created {count} actual MP3 cuts, {len(recovered)} Conformer candidates.")
    print(f"Private offline review: {out / 'index.html'}")
    print(f"Copy this ZIP to your listening computer: {zip_path}")
    print("No source recording, alignment report or website was modified.")


if __name__ == "__main__":
    main()
