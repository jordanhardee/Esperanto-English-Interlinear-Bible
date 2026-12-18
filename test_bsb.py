"""Compare all generated references against the unmodified source."""
import json,zipfile
from pathlib import Path
from bsb_layer import parse
with zipfile.ZipFile('Biblio-By-Verse.zip') as z:
    assert z.testzip() is None
    d=json.JSONDecoder().raw_decode(z.read('Interactive.html').decode().split('const DATA=',1)[1])[0]
    source=parse(d['names'])
    for v in d['verses']:
        assert v['bsb']==source[v['ref']]
        assert 'net' not in v and 'netNote' not in v
    for name in z.namelist():
        if name.endswith('.html'):
            t=z.read(name).decode()
            assert 'NET Bible®' not in t and 'netbible.org' not in t and 'netbible.com' not in t
    assert len(d['verses'])==31102 and sum(bool(v['bsb']) for v in d['verses'])==31086
print('PASS full BSB source identity, references, blank verses, no NET data or credits')
