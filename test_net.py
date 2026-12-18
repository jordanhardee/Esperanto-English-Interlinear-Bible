import json,zipfile,sys
def load(path):
 with zipfile.ZipFile(path) as z:
  assert z.testzip() is None
  t=z.read('Interactive.html').decode()
  return json.JSONDecoder().raw_decode(t.split('const DATA=',1)[1])[0]
a,b=load(sys.argv[1]),load('Biblio-By-Verse.zip')
for v,w in zip(a['verses'],b['verses'],strict=True):
 for k in ('ref','text','asv','short'):assert v.get(k)==w.get(k)
 for i,j in zip(v['g'],w['g'],strict=True):assert a['entries'][i][0]==b['entries'][j][0]
assert sum(bool(w['net']) for w in b['verses'])==31086
with zipfile.ZipFile('Biblio-By-Verse.zip') as z:
 for name in z.namelist():
  if not name.endswith(".html"):continue
  t=z.read(name).decode()
  assert 'used with permission from Biblical Studies Press' in t
  if name.startswith('chapters/') or name=='Interactive.html':assert t.count('id="netCredit"')==1
print('NET full comparison passed')
