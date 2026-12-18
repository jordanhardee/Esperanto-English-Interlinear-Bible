"""Cross-check the entire prior review queue, retaining unresolved editorial questions."""
import csv,json,re,zipfile
from collections import Counter,defaultdict
from enrichment import rows,analyses,revo,lemma_list,evidence,flags,names
from gloss_engine import PUNCT
def data(text):return json.JSONDecoder().raw_decode(text.split('const DATA=',1)[1])[0]
d=data(open('index.html').read())
seen=defaultdict(set)
at={}
count=Counter()
for v in d['verses']:
 for pos,(raw,i) in enumerate(zip(v['text'].split(),v['g'],strict=True)):
  word=raw.strip(PUNCT)
  g,n=d['entries'][i]
  seen[word].add(g)
  if word in ('Samario','Kiŝon','Bela','pastro','Jude','Timoteo','Mateon','pardonema','sepfoje','Markon','Depono','Dion','Egipton','Ŝafan','Natan'):at[v['ref'],word]=g,n
  if n=='No meaning is available yet.':count[word.casefold()]+=1
  if str(pos) in v.get('short',{}):assert ' / ' in g and g!='—'
assert not count and not any("—" in gs for w,gs in seen.items() if any(c.isalpha() for c in w))
assert at['1CH 8:33','Kiŝon'][0]=='Kish' and at['JDG 4:7','Kiŝon'][0]=='Kishon'
assert at['2KI 18:26','Jude'][0]=='in the language of Judah'
assert at['MAR 3:18','Mateon'][0]=='Matthew' and at['2TI 4:11','Markon'][0]=='Mark'
assert at['EXO 2:12','Egipton'][0]=='Egyptian'
assert at['PSA 12:6','sepfoje'][0]=='seven times'
assert any('ReVo' in n for (r,w),(g,n) in at.items() if w=='pardonema')
assert all('—' not in seen[w] for _,w in names)
methods=defaultdict(set)
changes=Counter()
for row in rows('v7-edits.csv'):
 methods[row['form']].add(row['method'])
 changes['new meaning' if row['before']=='—' else 'revised meaning' if row['before']!=row['after'] else 'note only']+=1
stats=Counter()
pending={r['form'] for r in rows('dictionary-review.csv')}
with open('cross-check.csv','w',encoding='utf8',newline='') as f:
 out=csv.writer(f)
 out.writerow(['form','previous issue','current glosses','action','still flagged','ReVo candidates','ReVo English overlap','Parseo candidates (not verified)'])
 def check(w,issue,head=''):
  key=w.lower()
  candidates=set(lemma_list(w)+lemma_list(key)+[head])
  refs=[i for k in sorted(candidates) for i,_ in revo.get(k,[])]
  shared=sorted({hit[1] for g in seen[w] if g!='—' and (hit:=evidence(key,g,head))})
  parts=analyses.get(key,[])
  out.writerow([w,issue,' | '.join(sorted(seen[w])),', '.join(sorted(methods[w])),w in pending,' | '.join(refs),' | '.join(shared),json.dumps(parts,ensure_ascii=False)])
  stats[issue]+=1
 for w,r in flags.items():check(w,r['reason'],r['headword'])
 for w in sorted(seen):
  if w not in flags and ('—' in seen[w] and any(c.isalpha() for c in w) or methods[w]):check(w,'other lookups')
assert stats['different senses']==1474 and stats['several headwords']==25
print('Changes versus 6.1',changes)
print('Review flags still open',Counter(r['reason'] for r in rows('dictionary-review.csv')))
print('Inline readings',Counter(r['basis'] for r in rows('reading-choices.csv')))
print('Missing forms',len(count))
with zipfile.ZipFile('Biblio-By-Verse.zip') as z:
 assert z.testzip() is None and data(z.read('Interactive.html').decode())==d
 page=z.read('chapters/GEN-14.html').decode()
 assert '>priest</small>' in page and 'Dictionary options — priest / pastor' in page
 print('Verified interactive data and static lookup.')
