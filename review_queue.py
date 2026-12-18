import json,csv,hashlib,pathlib
P=pathlib.Path(__file__).resolve().parent
D=json.JSONDecoder().raw_decode((P/'index.html').read_text().split('const DATA=',1)[1])[0]
with (P/'review-queue.csv').open('w',encoding='utf-8',newline='') as f:
 w=csv.writer(f);w.writerow(['reference','token_index_zero_based','esperanto_word','draft_gloss','status','esperanto_verse','asv_verse','verse_sha256','proposed_correction','reviewer'])
 n=0
 for v in D['verses']:
  for i,(word,gid) in enumerate(zip(v['text'].split(),v['g'])):
   g,s=D['entries'][gid]
   if s=='No meaning is available yet.':
    w.writerow([v['ref'],i,word,g,s,v['text'],v['asv'],hashlib.sha256(v['text'].encode()).hexdigest(),'','']);n+=1
 print('Review queue rows:',n)

from collections import Counter
import re
def normalized(word):
 return word.strip('.,;:!?—–-()[]{}«»“”„"‘’…').casefold()
counts=Counter()
first={}
with (P/'review-queue.csv').open(encoding='utf8') as f:
 for row in csv.DictReader(f):
  key=normalized(row['esperanto_word'])
  counts[key]+=1
  first.setdefault(key,(row['esperanto_word'],row['reference']))
with (P/'unresolved-forms.csv').open('w',encoding='utf8',newline='') as f:
 writer=csv.writer(f)
 writer.writerow(['occurrences','normalized','example','reference'])
 for word,n in counts.most_common():writer.writerow([n,word,*first[word]])
print('Distinct unresolved forms:',len(counts))
