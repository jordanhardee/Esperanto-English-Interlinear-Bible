"""Read the unannotated NET text from the Bible.org API responses."""
from pathlib import Path
import json,re,hashlib
P=Path(__file__).parent
def attach(data):
 index={}
 hashes={}
 for b,name in data['names'].items():
  raw=(P/'net-source'/(b+'.json')).read_bytes()
  hashes[b]=hashlib.sha256(raw).hexdigest()
  for row in json.loads(raw):
   assert row['bookname']==('The Song of Songs' if b=='SOL' else name),(name,row['bookname'])
   key=b+' '+row['chapter']+':'+row['verse']
   assert key not in index and not re.search('<|�',row['text'])
   index[key]=row['text'].strip()
 mapped={}
 for v in data['verses']:
  ref=v['ref']
  source={'2CO 13:13':'2CO 13:12','2CO 13:14':'2CO 13:13'}.get(ref,ref)
  t=index.get(source,'')
  if source=='2CO 13:12':
   assert t=='Greet one another with a holy kiss. All the saints greet you.'
   t=t.split('. ')[0]+'.' if ref.endswith(':12') else t.split('. ')[1]
   v['netNote']='NET 13:12 covers Esperanto verses 12–13.'
  elif ref=='2CO 13:14':v['netNote']='NET 13:13'
  if t:mapped.setdefault(source,[]).append(t)
  v['net']=t
  assert bool(t)==bool(v['asv']),ref
 assert {k:' '.join(x) for k,x in mapped.items()}=={k:t for k,t in index.items() if t}
 assert len(mapped)==31085
 (P/'net-audit.json').write_text(json.dumps(dict(source='https://labs.bible.org/api/',hashes=hashes,source_verses=len(mapped),gaps=[v['ref'] for v in data['verses'] if not v['net']],aligned=[v['ref'] for v in data['verses'] if 'netNote' in v]),indent=2))
