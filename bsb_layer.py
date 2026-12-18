"""Load the exact public-domain BSB snapshot, preserving verse numbering and blanks."""
import hashlib, re, urllib.request, json
from pathlib import Path
P=Path(__file__).resolve().parent
URL='https://bereanbible.com/bsb.txt'
SHA='2ac3af1de52d4e68261cba91d85c320b7eadc6560e830d99e591767b8ff5ca96'
def read_source():
    path=P/'inputs/bsb.txt'
    if not path.exists():
        path.parent.mkdir(exist_ok=True)
        raw=urllib.request.urlopen(URL,timeout=60).read(6000000)
        if hashlib.sha256(raw).hexdigest()!=SHA:
            raise ValueError('BSB source changed; obtain and review a new snapshot')
        path.write_bytes(raw)
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SHA:
        raise ValueError('Unexpected BSB snapshot checksum')
    return raw.decode('utf-8-sig')
def parse(names):
    codes={v:k for k,v in names.items()}
    codes.update({'Psalm':'PSA','Song of Songs':'SOL'})
    lines=read_source().splitlines()
    assert lines[2]=='Verse\tBerean Standard Bible'
    mapped={}
    for line in lines[3:]:
        ref,t=line.split('\t',1)
        name,num=ref.rsplit(' ',1)
        ref=codes[name]+' '+num
        assert ref not in mapped and '�' not in t
        mapped[ref]=t
    return mapped
def attach(data):
    mapped=parse(data['names'])
    assert set(mapped)=={v['ref'] for v in data['verses']}
    for v in data['verses']:
        v['bsb']=mapped[v['ref']]
    gaps=[v['ref'] for v in data['verses'] if not v['bsb']]
    assert len(mapped)==31102 and len(gaps)==16
    (P/'bsb-audit.json').write_text(json.dumps(dict(source=URL,sha256=SHA,references=len(mapped),blank_main_text=gaps),indent=2))
