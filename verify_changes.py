import json,zipfile,re,collections
d=json.JSONDecoder().raw_decode(open('index.html').read().split('const DATA=',1)[1])[0]
assert all(not re.search(r'fixed draft|ESPDIC|Multiple senses|Unresolved|draft mapping',s,re.I) for g,s in d['entries'])
counts=collections.Counter()
for v in d['verses']:
 for raw,i in zip(v['text'].split(),v['g']):
  w=raw.strip('.,:;?!').lower()
  g,s=d['entries'][i]
  if w.startswith('bapt'):
   assert g!='—',(raw,v['ref'])
   counts[w]+=1
  if w=='baptiĝis':assert g=='was / were baptized' and '-is' in s
  if w in ['ĉar','ĉiuj']:assert 'reason' in s or 'plural' in s
assert counts['baptiĝis']==16
print(counts)
with zipfile.ZipFile('Biblio-By-Verse.zip') as z:
 for f in z.namelist():
  if f.startswith('chapters/'):
   x=z.read(f).decode()
   assert 'fixed draft mapping' not in x and 'Unresolved ·' not in x
 assert 'was / were baptized' in z.read('chapters/ACT-2.html').decode()
