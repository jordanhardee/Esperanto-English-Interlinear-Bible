from audio_index import *
import tempfile
books, groups = chapters(HERE/'inputs/epo_vpl.txt')
assert len(groups)==1189 and sum(groups.values())==31102
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)/'audio'
    d=root/'Folder #1';d.mkdir(parents=True)
    names=['01-genezo-50-01-11.mp3','01-genezo-50-12-21.mp3','01-genezo-50-22-26.MP3',
           '31-obadja-01-21.mp3','57-filemon-01-25.mp3','01-genezo-50-27-28.mp3','bad.mp3']
    for n in names:(d/n).write_bytes(b'fixture')
    (root/names[0]).write_bytes(b'duplicate')
    (d/'01-genezo-01.mp3').touch()
    tracks, report=scan(root,books,groups)
    assert [t['start'] for t in tracks if t['k']=='GEN 50']==[1,12,22]
    assert report['verses_covered']==26+21+25
    assert 'GEN 50' not in report['missing']
    assert len(report['rejected'])==3 and len(report['duplicates'])==1
    assert any('Folder #1' in t['src'] for t in tracks)
    output=Path(tmp)/'site'/'audio-index.json'
    write_json(output,{'version':1,'tracks':tracks})
    assert json.loads(output.read_text())['tracks']==tracks
print('PASS audio mapping, coverage, invalid bounds, duplicates, nested paths')

with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    for n in PROVISIONAL:
        (root/n).write_bytes(b'fixture')
    (root/'01-genezo-50-22-27.mp3').write_bytes(b'fixture')
    tracks, report=scan(root,books,groups)
    assert len(tracks)==3 and all(t['provisional'] for t in tracks)
    assert report['verses_covered']==27 and report['provisional_verse_occurrences']==27
    assert len(report['rejected'])==1 and len(report['provisional'])==3
    assert report['missing']['RUT 1']==list(range(1,16))
print('PASS three exact provisional mappings, unrelated out-of-bounds file still rejected')
