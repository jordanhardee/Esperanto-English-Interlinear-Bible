"""Check the actual generated vocabulary across the entire Bible."""
import json,re,csv
from pathlib import Path
p=Path(__file__).parent
d=json.JSONDecoder().raw_decode((p/'index.html').read_text().split('const DATA=',1)[1])[0]
d['verses']=[v for v in d['verses'] if not v.get('ap')]  # the Apocrypha is checked by test_apocrypha.py
audit=json.loads((p/'audit.json').read_text())
ipa=0
lookup={}
missing=0
for v in d['verses']:
 for w,i in zip(v['text'].split(),v['g'],strict=True):
  g,s=d['entries'][i]
  lookup[w.strip('.,;:?!')]=(g,s)
  ipa+=bool(re.search(r' · /[^/]+/',s))
  missing+=s=='No meaning is available yet.'
  assert 'herdsmans' not in g and 'flinged' not in g
for w,expected in [('Jerusalemon','Jerusalem'),('kvarcent','four hundred'),('sescent','six hundred'),('Plejaltulo','Most High'),('baptiĝis','was / were baptized'),('paŝtisto','shepherd'),('paŝtistoj','shepherds / herdsmen'),('popolo','people'),('disĉiploj','disciples')]:
 assert lookup[w][0].startswith(expected),(w,lookup[w])
assert 'baptiĝi · /' in lookup['baptiĝis'][1] and 'past tense' in lookup['baptiĝis'][1]
assert 'krei · /' in lookup['kreis'][1]
assert 'paŝtisto' in (p/'sources/v61-flags.csv').read_text() and lookup['paŝtisto'][0].startswith('shepherd')
assert missing==audit['statuses']['Unresolved']
assert sum(audit['dual_counts'].values())==audit['tokens']
assert sum(int(x['occurrences']) for x in csv.DictReader(open(p/'gloss-changes.csv')) if x['reason']=='added')==23227-missing
print('IPA occurrences',ipa,'Unresolved',missing)
from corrections import CUSTOM
assert CUSTOM['plejsanktaĵojn'][0]=='most holy things'
assert CUSTOM['plejsanktejon'][0]=='Most Holy Place'
assert 'estun' not in CUSTOM
assert lookup['estu'][0]=='be / should be' and 'Let there be light' in lookup['estu'][1]
assert 'Volitive form' not in lookup['estu'][1]
assert lookup['plejsanktaĵo'][0]=='a most holy thing'
assert lookup['plejsanktaĵoj'][0]=='most holy things'
from collections import Counter
from gloss_engine import PUNCT
hits=Counter()
for v in d['verses']:
 for raw,i in zip(v['text'].split(),v['g']):
  key=raw.strip(PUNCT).casefold()
  if key in CUSTOM:
   assert d['entries'][i][0]==CUSTOM[key][0]
   hits[key]+=1
print(hits)
assert hits['estu']==1304 and sum(hits.values())==1359
