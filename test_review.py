"""Run after building. Optional v6.1 Interactive.html checks the entire differential."""
import csv,json,sys,re
from collections import Counter
from pathlib import Path
from gloss_engine import PUNCT
from linguistic import vocab
def read(path):
 return json.JSONDecoder().raw_decode(Path(path).read_text(encoding='utf8').split('const DATA=',1)[1])[0]
d=read('index.html')
seen={}
with open('linguistic-decisions.csv',encoding='utf8') as f:
 decisions={(r['reference'],r['word']):r['method'] for r in csv.DictReader(f)}
for v in d['verses']:
 for w,i in zip(v['text'].split(),v['g'],strict=True):
  g,n=d['entries'][i]
  word=w.strip(PUNCT)
  if word in vocab and vocab[word][2]=='parallel spelling' and decisions.get((v['ref'],word))=='parallel spelling':
   assert g in re.findall(r'\b[A-Z][a-zA-Z-]+',v['asv']),(v['ref'],word,g)
  seen[v['ref'],word]=g
for ref,w,g in [('MAT 27:46','lama','why'),('MAR 15:34','Eloi','my God'),('JDG 1:36','Sela','Sela'),('PSA 3:2','Sela','Selah'),('ISA 16:1','Sela','Sela'),('ACT 2:38','Ekpentu','repent'),('ACT 2:38','forigo','removal'),('GEN 46:9','Ĥanoĥ','Hanoch'),('GEN 5:24','Ĥanoĥ','Enoch'),('JAM 1:1','Jakobo','James'),('ACT 12:2','Jakobon','James'),('ACT 7:8','Jakobon','Jacob'),('GEN 26:34','Elon','Elon'),('JUD 1:1','Judas','Jude'),('MAT 3:7','baptado','baptism'),('ROM 3:28','konkludas','conclude')]:
 assert seen.get((ref,w))==g,(ref,w,seen.get((ref,w)))
assert 'lame' in seen['ACT 3:2','lama']
assert not any(re.search(r'\b(forsaked|rided|selled|foretelled|bended|splitted|overthrowed|overtaked|weaved|undertaked|rebuilded|withstanded)\b',g) for g,n in d['entries'])
assert seen['1CO 13:9','laŭparte']=='in part' and seen['NEH 9:22','laŭparte']=='in portions'
print('Reference-specific and spelling tests passed.')
if len(sys.argv)>1:
 old=read(sys.argv[1])
 edits={(r['reference'],r['form']):r['method'] for r in csv.DictReader(open('v7-edits.csv'))}
 stats=Counter()
 with open('review-diff.csv','w',encoding='utf8',newline='') as f:
  out=csv.writer(f)
  out.writerow(['reference','index','form','old','new','method','change'])
  for a,b in zip(old['verses'],d['verses'],strict=True):
   assert all(a[k]==b[k] for k in ('ref','text','asv'))
   for j,(raw,x,y) in enumerate(zip(a['text'].split(),a['g'],b['g'],strict=True)):
    before,after=old['entries'][x],d['entries'][y]
    if before==after:continue
    assert after[0]!='—'
    word=raw.strip(PUNCT)
    method=edits[a['ref'],word]
    kind='filled' if before[0]=='—' else 'revised'
    stats[kind,method]+=1
    out.writerow([a['ref'],j,word,before[0],after[0],method,kind])
 print(stats)
