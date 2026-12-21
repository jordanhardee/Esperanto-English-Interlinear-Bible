"""Read the public-domain King James Version (1769 text, 66 books) from eBible.org."""
import gzip, hashlib, io, json, re, urllib.request, zipfile
from pathlib import Path
P=Path(__file__).resolve().parent
URL='https://ebible.org/Scriptures/eng-kjv2006_vpl.zip'
SHA='68c5f764bf1c204868c3eb72592035c0947f057b608c2149dbff765d8ddd86f6'
NAME='eng-kjv2006_vpl.txt'
PARTS=5
def read_source():
    path=P/'inputs'/NAME
    if not path.exists():
        path.parent.mkdir(exist_ok=True)
        parts=sorted((P/'data').glob('engkjv_vpl.txt.gz.part*'))
        if parts:
            assert len(parts)==PARTS, 'Incomplete KJV snapshot'
            raw=gzip.decompress(b''.join(part.read_bytes() for part in parts))
        else:
            with urllib.request.urlopen(URL,timeout=60) as response:
                archive=response.read(12000000)
            with zipfile.ZipFile(io.BytesIO(archive)) as z:
                raw=z.read(NAME)
        if hashlib.sha256(raw).hexdigest()!=SHA:
            raise ValueError('KJV source changed; obtain and review a new snapshot')
        path.write_bytes(raw)
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SHA:
        raise ValueError('Unexpected KJV snapshot checksum')
    return raw.decode('utf-8-sig')
def clean(text):
    # eBible marks paragraph starts with a pilcrow and the words the 1611
    # translators supplied (printed in italics) with square brackets.
    text=text.replace('¶','').replace('[','').replace(']','')
    return re.sub(r'\s+',' ',text).strip()
def parse():
    mapped={}
    for line in read_source().splitlines():
        book,num,text=line.split(' ',2)
        ref=book+' '+num
        assert ref not in mapped and '�' not in text
        mapped[ref]=clean(text)
    return mapped
def attach(data):
    mapped=parse()
    refs=[v['ref'] for v in data['verses']]
    assert list(mapped)==refs and len(mapped)==31102 and all(mapped.values())
    for v in data['verses']:
        v['kjv']=mapped[v['ref']]
    (P/'kjv-audit.json').write_text(json.dumps(dict(source=URL,sha256=SHA,references=len(mapped),cleaning='pilcrows and italic-word brackets removed'),indent=2))
