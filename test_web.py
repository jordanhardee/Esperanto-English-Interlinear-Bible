"""Prove that the website contains every nonempty verse from the pinned WEB source."""
import json,zipfile
from web_layer import parse,MOVED,BLANKS
with zipfile.ZipFile('Biblio-By-Verse.zip') as z:
    assert z.testzip() is None
    d=json.JSONDecoder().raw_decode(z.read('Interactive.html').decode().split('const DATA=',1)[1])[0]
    d['verses']=[v for v in d['verses'] if not v.get('ap')]  # the Apocrypha is checked by test_apocrypha.py
    source=parse()
    seen=set()
    for v in d['verses']:
        src=v.get('webRef',v['ref'])
        assert src==MOVED.get(v['ref'],v['ref'])
        assert v['web']==source[src] and src not in seen
        seen.add(src)
        assert 'net' not in v and 'netNote' not in v and 'bsb' not in v
    assert set(source)-seen=={'ROM 16:25'} and source['ROM 16:25']==''
    assert {v['ref'] for v in d['verses'] if not v['web']}==BLANKS
    for name in z.namelist():
        if name.endswith('.html'):
            t=z.read(name).decode()
            assert 'NET Bible®' not in t and 'netbible.org' not in t and 'Berean Standard Bible' not in t
    r=z.read('chapters/ROM-16.html').decode()
    for i in range(24,27):assert f'WEB Romans 14:{i}' in r
    assert len(d['verses'])==31102 and sum(bool(v['web']) for v in d['verses'])==31098
print('PASS full WEB source identity, cross-references, four main-text gaps, no NET or BSB data')
