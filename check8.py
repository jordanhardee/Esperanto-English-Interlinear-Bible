"""Use the previous website ZIP as argument for an independent before/after check."""
import sys,json,csv,zipfile,re
from collections import Counter
from gloss_engine import PUNCT
from eight import decisions
def read(t):return json.JSONDecoder().raw_decode(t.split('const DATA=',1)[1])[0]
a=read(zipfile.ZipFile(sys.argv[1]).read('Interactive.html').decode())
b=read(open('index.html').read())
counts=Counter()
hits=Counter()
with open('changes-v8.csv','w') as f:
 out=csv.writer(f)
 out.writerow(['reference','index','form','before','after','reading','basis','context','ASV'])
 for v,u in zip(a['verses'],b['verses'],strict=True):
  assert all(v[k]==u[k] for k in ('ref','text','asv'))
  ref=u['ref']
  words=u['text'].split()
  for i,(x,y,z) in enumerate(zip(words,v['g'],u['g'],strict=True)):
   w=x.strip(PUNCT)
   p=a['entries'][y]
   q=b['entries'][z]
   if x in ("—","-",":"):
    assert p==q
    continue
   assert q[0] and q[0]!='—'
   if p[0]=='—':assert (ref,w.lower()) in decisions
   if p==q and ("",w) in decisions and decisions["",w]["gloss"]==q[0]:hits["",w]+=1
   if p==q:continue
   k=(ref,w.lower()) if p[0]=='—' else ('',w)
   r=decisions.get(k)
   if r:
    assert q[0]==r['gloss'],(k,q,r)
    hits[k]+=1
   why=r['category'] if r else 'family'
   counts[why]+=1
   out.writerow([ref,i,w,p[0],q[0],u.get('short',{}).get(str(i),q[0]),why,' '.join(words[max(0,i-4):i+5]),u['asv']])
print('Changed entries',counts,'unchanged decisions',len(set(decisions)-hits.keys()))
print('No change',list(set(decisions)-hits.keys())[:12])
assert counts['passage']==2225
assert not set(decisions)-hits.keys()
assert not [g for g,n in b['entries'] if re.search('last sacraments|shedded|misleaded|hided|gainsayed|expeled|tocasted|hited|unwinded',g)]
assert len(b['verses'])==31102
print('All source pairs verified. All previous gaps filled.')
