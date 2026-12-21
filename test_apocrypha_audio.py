"""Esperanto Apocrypha audio: file names, the per-verse index and the merge into audio-index.json."""
import json
from pathlib import Path
import tempfile

import generate_esperanto_apocrypha_audio as gen
from merge_apocrypha_audio import apocrypha_tracks, merge, NAME

rows = gen.verses(gen.HERE / 'data')
assert len(rows) == 5718 and rows[0][:3] == ('1ES', 1, 1)
assert gen.name('1ES', 1, 1) == '67-1ES-001-001.mp3' and gen.name('2MA', 15, 39) == '80-2MA-015-039.mp3'
assert len({gen.name(*r[:3]) for r in rows}) == len(rows)
assert all(NAME.match(f'audio/{gen.FOLDER}/{gen.name(*r[:3])}') for r in rows)
print('PASS 5718 verses, unique file names the merge accepts')

with tempfile.TemporaryDirectory() as tmp:
    out = Path(tmp) / 'out'
    (out / gen.FOLDER).mkdir(parents=True)
    for r in rows[:3]:
        (out / gen.FOLDER / gen.name(*r[:3])).write_bytes(b'fixture')
    assert gen.write_index(out, rows, 'im_nicola') == 3
    index = json.loads((out / gen.FOLDER / 'index.json').read_text(encoding='utf-8'))
    assert index['tracks'][1] == dict(k='1ES 1', start=2, end=2, src='audio/apokrifoj/67-1ES-001-002.mp3', synthetic=True)

    # The server: audio dir holds apokrifoj/; one listed file is missing on disk.
    (out / gen.FOLDER / gen.name(*rows[2][:3])).unlink()
    tracks = apocrypha_tracks(out)
    assert [t['start'] for t in tracks] == [1, 2]
    human = [dict(k='GEN 50', start=1, end=11, src='audio/Folder 1/01-genezo-50-01-11.mp3')]
    stale = [dict(k='1ES 1', start=9, end=9, src='audio/apokrifoj/67-1ES-001-009.mp3')]
    data, kept = merge(dict(version=1, tracks=human + stale), tracks)
    assert kept == 1 and data['tracks'] == human + tracks and data['version'] == 1
    data, kept = merge(['audio/x/01-genezo-01.mp3'], tracks)
    assert data['tracks'][0] == 'audio/x/01-genezo-01.mp3' and len(data['tracks']) == 3
print('PASS index lists finished verses only; merge keeps existing tracks and replaces old Apocrypha ones')
