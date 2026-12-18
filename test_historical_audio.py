import json
from historical_web import parse
from prepare_web_audio import audit
from align_esperanto import align
from pathlib import Path
d=parse()
assert d['GEN 1:2'].startswith('Now the earth')
assert d['PSA 23:1'].startswith('<<A Psalm by David.>> Yahweh')
assert d['ROM 14:24'].startswith('Now to him')
assert d['ROM 16:25']==''
html=Path('index.html').read_text()
v=json.JSONDecoder().raw_decode(html.split('const DATA=',1)[1])[0]['verses']
assert len(v)==31102
assert {x['ref']:x['historic'] for x in v}['ROM 16:25']==d['ROM 14:24']
eligible,counts,issues=audit({'GEN 1:2':[dict(text=d['GEN 1:2'],path='Genesis/Genesis_1-2.wav',duration=8.5)]})
assert list(eligible)==['GEN 1:2']
assert issues['GEN 1:1']['status']=='missing'
w=[dict(word=x,conf=.99,start=i,end=i+.5) for i,x in enumerate('unu du tri kvar'.split())]
expected=[('GEN 1:1','Unu du.'),('GEN 1:2','Tri kvar.')]
assert [(x['start'],x['end']) for x in align(expected,w)]==[(0,1.5),(2,3.5)]
assert all(x['start'] is None for x in align(expected,w[:1]+w[2:]))
print('PASS historical source, doxology mapping, audit and Esperanto conservative alignment')
