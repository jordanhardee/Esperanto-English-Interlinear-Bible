import json, subprocess, tempfile, zipfile
from pathlib import Path
from listen_esperanto_pilot import collect, sha
from pilot_esperanto_conformer import MODELS

with tempfile.TemporaryDirectory() as t:
    base=Path(t)
    root=base/'source'; root.mkdir()
    review=base/'review';review.mkdir()
    text=base/'verses.txt'
    text.write_text(''.join(f'GEN 1:{i} Vorto {i}.\n' for i in range(1,7)),encoding='utf-8')
    audio=root/'original.mp3'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=frequency=440:sample_rate=24000:duration=6','-c:a','libmp3lame','-b:a','48k',str(audio)],check=True)
    r=dict(identity=dict(source=audio.name,audio_sha256=sha(audio),text_sha256=sha(text)),
           duration_seconds=6.,boundaries=[dict(cut_seconds=float(i)) for i in range(1,6)],
           verses=[dict(ref=f'GEN 1:{i}',start=float(i-1) if i<5 else None,end=float(i) if i<5 else None,
                        status='candidate_listen_required' if i<5 else 'needs_manual_review') for i in range(1,7)])
    rp=review/'original.json';rp.write_text(json.dumps(r))
    summary=dict(mode='all',clips=[dict(source=audio.name,report=rp.name)],missing_candidate_refs=['GEN 1:5','GEN 1:6'],overlapping_refs=[])
    (review/'review-summary.json').write_text(json.dumps(summary))
    con=base/'conformer.json'
    proposal=dict(ref='GEN 1:5',source=audio.name,index=4,start=4.,end=5.,expected='Vorto 5.',
                  audio_sha256=sha(audio),prior_report_sha256=sha(rp),supported=True,
                  checks=[dict(model=m,recognized='Vorto 5.',exact=True) for m in MODELS])
    con.write_text(json.dumps(dict(algorithm='conformer-exact-diagnostic-v1',supported=1,proposals=[proposal])))
    out=base/'pilot'
    subprocess.run(['python3',str(Path(__file__).with_name('listen_esperanto_pilot.py')),str(root),str(review),'--text',str(text),'--conformer',str(con),'--output',str(out)],check=True)
    m=json.loads((out/'pilot-manifest.json').read_text())
    assert len(m['files'])==5
    assert len({x['ref'] for x in m['files']})==5
    assert 'Conformer candidate' in m['files'][-1]['status']
    for x in m['files']:
        p=out/x['path']
        assert sha(p)==x['mp3_sha256']
        assert sha(out/x['original'])==x['source_sha256']
        subprocess.run(['ffmpeg','-v','error','-i',str(p),'-f','null','-'],check=True)
        dur=float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','default=nw=1:nk=1',str(p)]))
        assert abs(dur-1)<.15
    with zipfile.ZipFile(base/'pilot.zip') as z:
        assert z.testzip() is None and 'index.html' in z.namelist()
    assert sha(audio)==r['identity']['audio_sha256']
    print('PASS: real MP3 encoding, 4 consecutive cuts, 1 Conformer cut, original hashes, audio decode, zip integrity')
    proposal['expected']='incorrect';con.write_text(json.dumps(dict(algorithm='conformer-exact-diagnostic-v1',supported=1,proposals=[proposal])))
    try: collect(root,review,text,con)
    except ValueError: print('PASS: stale Conformer proposal rejected')
    else: raise AssertionError('stale proposal accepted')
