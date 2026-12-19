"""Exercise full export, completeness, decoding and resume with a small fixture."""
import json
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import patch
import zipfile

import export_esperanto_full as full
from pilot_esperanto_conformer import MODELS

with tempfile.TemporaryDirectory() as td:
    base=Path(td)
    root=base/"source"; root.mkdir()
    review=base/"review"; review.mkdir()
    source=root/"original.mp3"
    subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","sine=duration=6:sample_rate=24000",
                    "-c:a","libmp3lame","-b:a","48k",str(source)],check=True)
    verse_text=base/"text.txt"
    verse_text.write_text("".join(f"GEN 1:{i} Vorto {i}.\n" for i in range(1,7)))
    report=dict(identity=dict(source=source.name,audio_sha256=full.sha(source),text_sha256=full.sha(verse_text)),
                duration_seconds=6., boundaries=[dict(cut_seconds=float(i)) for i in range(1,6)],
                verses=[dict(ref=f"GEN 1:{i}",start=float(i-1) if i<5 else None,
                             end=float(i) if i<5 else None,status="candidate_listen_required" if i<5 else "needs_manual_review") for i in range(1,7)])
    rp=review/"original.json";rp.write_text(json.dumps(report))
    (review/"review-summary.json").write_text(json.dumps(dict(mode="all",
      clips=[dict(source=source.name,report=rp.name)],missing_candidate_refs=["GEN 1:5","GEN 1:6"],overlapping_refs=[])))
    con=base/"conformer.json";con.write_text(json.dumps(dict(algorithm="conformer-exact-diagnostic-v1",supported=1,proposals=[
     dict(ref="GEN 1:5",source=source.name,index=4,start=4.,end=5.,expected="Vorto 5.",
          audio_sha256=full.sha(source),prior_report_sha256=full.sha(rp),supported=True,
          checks=[dict(model=m,recognized="Vorto 5.",exact=True) for m in MODELS])])))
    rows=full.plan_for(root,review,verse_text,con,6,5)
    full.verify_sources(root,rows)
    assert rows[-1]["narration"]=="synthetic"
    assert rows[-1]["src"]=="audio/01-GEN/001/01-GEN-001-006.mp3"
    plan=dict(format=full.FORMAT,rows=rows)
    out=base/"output"
    def fake_synthetic(text,dest,wav):
        # Test fixture exercises encoding and full decode only, not speech quality.
        subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","sine=duration=1.25:sample_rate=24000",
                        "-c:a","libmp3lame","-b:a","48k",str(dest)],check=True)
    with patch.object(full,"make_synthetic",fake_synthetic):
        full.run(root,out,plan,2,True)
        assert not (out/"audio-index.json").exists()
        assert (out/"synthetic-listening-samples.zip").is_file()
        with zipfile.ZipFile(out/"synthetic-listening-samples.zip") as z:
            assert z.testzip() is None and "index.html" in z.namelist()
        full.run(root,out,plan,2,False)
        manifest=full.read(out/"audio-index.json")
        assert manifest["coverage"]==dict(total=6,human=5,synthetic=1)
        assert len(manifest["tracks"])==6
        assert all(r["start"]==r["end"] for r in manifest["tracks"])
        audit=full.read(out/"export-report.json")
        assert all(full.sha(out/r["src"])==r["mp3_sha256"] for r in audit["files"])
        assert all(full.decode_duration(out/r["src"])>0 for r in audit["files"])
        # Resume a valid run without invoking either encoder.
        with patch.object(full,"encode_interval",side_effect=AssertionError("unexpected re-encode")),patch.object(full,"make_synthetic",side_effect=AssertionError("unexpected synthesis")):
            full.run(root,out,plan,2,False)
        (out/rows[0]["src"]).write_bytes(b"corrupt")
        full.run(root,out,plan,2,False)
        assert full.decode_duration(out/rows[0]["src"])>0
    try: full.run(root,out,dict(format="different",rows=rows),2,False)
    except ValueError: pass
    else: raise AssertionError("Accepted a changed resume plan")
    try: full.plan_for(root,review,verse_text,con,6,6)
    except ValueError: pass
    else: raise AssertionError("Accepted wrong human count")
    assert full.sha(source)==report["identity"]["audio_sha256"]
    print("PASS: fixture 5 human cuts (1 Conformer) + 1 synthetic, exact naming, complete manifest, full MP3 decoding, resume, corruption recovery, source preserved, mismatch rejected.")
