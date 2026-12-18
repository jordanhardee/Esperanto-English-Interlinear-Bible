"""Read the unmodified American English, 66-book World English Bible (WEBP)."""
import gzip, hashlib, io, json, urllib.request, zipfile
from pathlib import Path
P=Path(__file__).resolve().parent
URL='https://ebible.org/Scriptures/engwebp_vpl.zip'
SHA='a6df38da0fa7f92b7a5d249b14799dcfd583986db3fca0a3ab4c26857ca7d3f8'
NAME='engwebp_vpl.txt'
# The WEB places the closing doxology in chapter 14 rather than chapter 16.
MOVED={f'ROM 16:{i}':f'ROM 14:{i-1}' for i in range(25,28)}
BLANKS={'LUK 17:36','ACT 8:37','ACT 15:34','ACT 24:7'}
def read_source():
    path=P/'inputs'/NAME
    if not path.exists():
        path.parent.mkdir(exist_ok=True)
        parts=sorted((P/"data").glob("engwebp_vpl.txt.gz.part*"))
        if parts:
            assert len(parts)==4, "Incomplete WEB snapshot"
            raw=gzip.decompress(b"".join(part.read_bytes() for part in parts))
        else:
            with urllib.request.urlopen(URL,timeout=60) as response:
                archive=response.read(12000000)
            with zipfile.ZipFile(io.BytesIO(archive)) as z:
                raw=z.read(NAME)
        if hashlib.sha256(raw).hexdigest()!=SHA:
            raise ValueError('WEB source changed; obtain and review a new snapshot')
        path.write_bytes(raw)
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SHA:
        raise ValueError('Unexpected WEB snapshot checksum')
    return raw.decode('utf-8-sig')
def parse():
    mapped={}
    for line in read_source().splitlines():
        book,num,text=line.split(' ',2)
        ref=book+' '+num
        assert ref not in mapped and '�' not in text
        mapped[ref]=text
    return mapped
def attach(data):
    mapped=parse()
    refs={v['ref'] for v in data['verses']}
    assert refs-set(mapped)=={'ROM 16:26','ROM 16:27'}
    assert set(mapped)-refs==set(MOVED.values())
    assert mapped['ROM 16:25']=='' and len(mapped)==31103
    used=set()
    for v in data['verses']:
        ref=v['ref']; source=MOVED.get(ref,ref)
        assert source not in used
        used.add(source)
        v['web']=mapped[source]
        if source!=ref:
            v['webRef']=source
    assert set(mapped)-used=={'ROM 16:25'} # blank source placeholder, not text
    gaps=[v['ref'] for v in data['verses'] if not v['web']]
    assert set(gaps)==BLANKS
    (P/'web-audit.json').write_text(json.dumps(dict(source=URL,sha256=SHA,source_references=len(mapped),references=len(refs),blank_main_text=gaps,web_versification=MOVED),indent=2))
