"""Attach context and recurrence counts to unresolved spellings. Never assign a gloss."""
import csv,re
from collections import defaultdict,Counter
from pathlib import Path
from gloss_engine import PUNCT
P=Path(__file__).parent
groups=defaultdict(list)
with (P/'review-queue.csv').open(encoding='utf8') as f:
 for row in csv.DictReader(f):
  groups[row['esperanto_word'].strip(PUNCT).casefold()].append(row)
with (P/'review-priorities.csv').open('w',encoding='utf8',newline='') as f:
 out=csv.writer(f)
 out.writerow(['form','count','check','distinct verses','first context','last context','references','candidate','reviewer'])
 for k,rs in sorted(groups.items(),key=lambda t:-len(t[1])):
  refs=list(dict.fromkeys(r['reference'] for r in rs))
  def sample(r):
   words=r['esperanto_verse'].split()
   i=int(r['token_index_zero_based'])
   return ' '.join(words[max(0,i-5):i]+['['+words[i]+']']+words[i+1:i+6])
  if all(r['esperanto_word'].strip(PUNCT)[:1].isupper() for r in rs):
   check='Check name or sentence initial'
  elif re.search('(?:iĝ|ig|ad|ant|int|ot|at|it|ont)(?:[oa]j?n?|[ieu]|[aiou]s)$',k):check='Check derivation and voice'
  elif re.search('(?:aĵ|ec|ul|ej|ist|an|id|ar|et|eg)oj?n?$',k):check='Check noun formation'
  else:check='Check meaning in context'
  out.writerow([k,len(rs),check,len(refs),sample(rs[0]),sample(rs[-1]) if len(refs)>1 else '',' | '.join(refs),'',''])
print('Forms pending',len(groups),'occurrences',sum(map(len,groups.values())),'singletons',sum(len(v)==1 for v in groups.values()))
