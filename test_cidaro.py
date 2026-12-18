import json,zipfile,sys
from gloss_engine import PUNCT
def load(path):
 with zipfile.ZipFile(path) as z:
  assert z.testzip() is None
  return json.JSONDecoder().raw_decode(z.read('Interactive.html').decode().split('const DATA=',1)[1])[0]
old=load(sys.argv[1])
new=load('Biblio-By-Verse.zip')
hits=[]
for a,b in zip(old['verses'],new['verses'],strict=True):
 assert all(a[k]==b[k] for k in ('ref','text','asv'))
 for raw,i,j in zip(a['text'].split(),a['g'],b['g'],strict=True):
  word=raw.strip(PUNCT)
  g,n=new['entries'][j]
  if word in ('cidaro','cidaron'):
   assert g=='turban' and 'mitre' in n
   assert ('accusative' in n)==word.endswith('n')
   hits.append(a['ref'])
  else:assert old['entries'][i]==[g,n]
assert len(hits)==12 and len(set(hits))==9
print(hits)
