"""Run after reader.py and review_queue.py. Use test_review.py for differential testing."""
import csv,json,sys
from collections import Counter
from pathlib import Path
from families import analyze,PUNCT

for word,expected in {
 'senfortiĝis':'became weak','senfortiĝos':'will become weak',
 'pacoferojn':'peace offerings','pacofero':'peace offering','pordegistoj':'gatekeepers',
 'servadis':'kept serving','manĝados':'will keep eating','ekkredis':'began to believe',
 'forkaptitojn':'captives','prudentulo':'wise person','Ŝemida':'Shemida',
 'Cidon':'Sidon','Jakobon':'Jacob','Aaronidojn':'descendants of Aaron',
 'vendintoj':'those having sold','gutadis':'kept dripping','dudek-kvara':'twenty-fourth',
 'unuenaskita':'firstborn','senharaĵo':'bald patch','komercejo':'marketplace',
 'praviĝis':'was / were justified','plejbonaĵoj':'best things',
 'maljustuloj':'unjust people','plenumantoj':'those fulfilling',
 'pekigis':'caused to sin','sensaĝulo':'foolish person',
 'pacoferajn':'relating to peace offering','disfenditajn':'split'
}.items():
 assert analyze(word)[0]==expected,(word,analyze(word))
for word in ['','pacoferonjn','pacoferron','Nekonatidoj','Zorgozorgo','servadadis','arkopordegistoj','abc123']:
 assert analyze(word) is None,(word,analyze(word))
assert all(x in analyze('pacoferojn')[1] for x in ('pac + ofer + o + j + n','plural','accusative'))
def read(path):
 return json.JSONDecoder().raw_decode(Path(path).read_text(encoding='utf8').split('const DATA=',1)[1])[0]
new=read('index.html')
by_rule=Counter()
rows=Counter()
with open('word-families.csv',encoding='utf8') as f:
 for r in csv.DictReader(f):
  by_rule[r['rule']]+=int(r['occurrences'])
  rows[r['word'],r['gloss'],r['explanation']]+=int(r['occurrences'])
  assert analyze(r['word'])==(r['gloss'],r['explanation'],r['rule'])
print('Word family results by occurrence',by_rule,by_rule.total())
