"""Build a full-corpus review website from locally supplied eBible VPL archives."""
import base64
import argparse, pathlib, sys, json, collections, tempfile, subprocess
P=pathlib.Path(__file__).resolve().parent
CHAPTERS=[50,40,27,36,34,24,21,4,31,24,22,25,29,36,10,13,10,42,150,31,12,8,66,52,5,48,12,14,3,9,1,4,7,3,3,3,2,14,4,28,16,24,21,28,16,16,13,6,6,4,4,5,3,6,4,3,1,13,5,5,3,5,1,1,1,22]
import csv, re, hashlib
from collections import Counter,defaultdict
folder=P/'inputs'
books="GEN EXO LEV NUM DEU JOS JDG RUT 1SA 2SA 1KI 2KI 1CH 2CH EZR NEH EST JOB PSA PRO ECC SOL ISA JER LAM EZE DAN HOS JOE AMO OBA JON MIC NAH HAB ZEP HAG ZEC MAL MAT MAR LUK JOH ACT ROM 1CO 2CO GAL EPH PHI COL 1TH 2TH 1TI 2TI TIT PHM HEB JAM 1PE 2PE 1JO 2JO 3JO JUD REV".split()
names="Genesis|Exodus|Leviticus|Numbers|Deuteronomy|Joshua|Judges|Ruth|1 Samuel|2 Samuel|1 Kings|2 Kings|1 Chronicles|2 Chronicles|Ezra|Nehemiah|Esther|Job|Psalms|Proverbs|Ecclesiastes|Song of Solomon|Isaiah|Jeremiah|Lamentations|Ezekiel|Daniel|Hosea|Joel|Amos|Obadiah|Jonah|Micah|Nahum|Habakkuk|Zephaniah|Haggai|Zechariah|Malachi|Matthew|Mark|Luke|John|Acts|Romans|1 Corinthians|2 Corinthians|Galatians|Ephesians|Philippians|Colossians|1 Thessalonians|2 Thessalonians|1 Timothy|2 Timothy|Titus|Philemon|Hebrews|James|1 Peter|2 Peter|1 John|2 John|3 John|Jude|Revelation".split('|')
assert len(books)==len(names)==len(CHAPTERS)==66
def read(name):
 d={}
 for line in (folder/name).read_text(encoding='utf-8-sig').splitlines():
  book,num,t=line.split(' ',2)
  ref=book+' '+num
  if ref in d or '�' in t: raise ValueError(ref)
  d[ref]=t
 return d
eo=read('epo_vpl.txt')
en=read('eng-asv_vpl.txt')
counts=Counter(r.split(':')[0] for r in eo)
assert list(counts)==[f'{b} {c}' for b,n in zip(books,CHAPTERS) for c in range(1,n+1)]
assert list(eo)==list(en)==[f'{k}:{j}' for k,n in counts.items() for j in range(1,n+1)]
assert len(eo)==31102 and all(eo.values())
lex=defaultdict(list)
with open(folder/'espdic.csv',encoding='utf-8-sig',newline='') as f:
 for w,g in csv.reader(f,strict=True):lex[w.strip()].append(g.strip())
manual=dict(x.split('=',1) for x in """kaj=and|la=the|aŭ=or|ne=not|sed=but|mi=I|min=me|vi=you|vin=you|li=he|lin=him|ŝi=she|ŝin=her|ĝi=it|ĝin=it|ni=we|nin=us|ili=they|ilin=them|si=self|sin=self|mia=my|via=your|lia=his|ŝia=her|ĝia=its|nia=our|ilia=their|sia=one’s own|en=in|el=out of / from|de=of / from|sur=on|al=to|ke=that|ĉar=for / because|ĝis=until / to|por=for / to|per=through / by|kun=with|kiel=as / how|kiu=who / which|kiuj=who / which|kiun=whom / which|kiujn=whom / which|tiu=that one|tiuj=those|tiun=that one|tiujn=those|tio=that|tion=that|ĉi=nearby|ĉiuj=all|ĉiujn=all|ĉiu=each|ĉiun=each|ĉio=everything|ĉion=everything|pri=about|da=of|jen=behold|ho=O|se=if|jam=already|nu=well|Eternulo=Eternal One|estas=is / are|estis=was / were|estos=will be|estu=let … be|estus=would be|diris=said|iris=went|venis=came|faris=did / made|donis=gave|vidis=saw|havis=had|respondis=answered|fariĝis=became|Dio=God|Dion=God|homo=person|homoj=people|homojn=people""".split('|'))
manual.update(dict(x.split("=") for x in "David=David|Izrael=Israel|Saul=Saul|Jerusalem=Jerusalem|Aaron=Aaron|Jakob=Jacob|Jehuda=Judah|Jozef=Joseph|Abraham=Abraham|nomata=called|Moseo=Moses|Jesuo=Jesus|Kristo=Christ|Salomono=Solomon|Petro=Peter|Faraono=Pharaoh|Egiptujo=Egypt|Izraelidoj=Israelites|Izraelidojn=Israelites|—=—|kion=what|kio=what / which|ĉu=question|ankaŭ=also|nur=only|antaŭ=before|post=after|kontraŭ=against|tiel=so / thus|tiam=then|tie=there|nun=now|ol=than|ĉe=at / by|sen=without|sed=but|tamen=however|pro=because of|ĉiam=always|aŭdis=heard|diras=says / say|ekiris=set out|revenis=returned|prenis=took|metis=put|sendis=sent|mortis=died|staris=stood|eliris=went out|eniris=entered".split("|")))
def lookup(s):
 w=s.strip('.,;:!?—–-()[]{}«»“”„"‘’…')
 def find(t,tag):
  for k in dict.fromkeys([t,t.lower()]):
   if k in manual:return [manual[k],tag or 'Draft']
  for k in dict.fromkeys([t,t.lower()]):
   if k in lex:
    full=' / '.join(lex[k])
    brief=re.split('[,;]',full)[0]
    if brief.count('(')!=brief.count(')'):brief=full
    return [brief if len(brief)<=26 else 'See entry', (tag or 'Dictionary')+' · '+full]
 a=find(w,'')
 if a:return a
 for ext,tag in [('ojn','plural object'),('ajn','plural object'),('on','object'),('an','object'),('oj','plural'),('aj','plural')]:
  if w.endswith(ext):
   a=find(w[:-len(ext)]+ext[0],tag)
   if a:return a
 for ext,tag in [('is','past'),('as','present'),('os','future'),('us','conditional'),('u','volitive')]:
  if w.endswith(ext):
   a=find(w[:-len(ext)]+'i',tag)
   if a:return a
 return None
from gloss_engine import Engine
from supplement import select, explain
from dual import Dual
engine=Engine(lex,manual)
dual=Dual(engine,folder/"kaikki.zip")
entries=[]; ids={}; verses=[]; status_counts=Counter()
for r,t in eo.items():
 token_ids=[]
 for w in t.split():
  g,status=select(w,engine)
  entry=dual.choose(w,r)
  if entry[0]!=g and status.startswith("Unresolved"):status="Supplemental"
  if entry not in ids:ids[entry]=len(entries);entries.append(entry)
  token_ids.append(ids[entry]);status_counts[status.split(' · ')[0]]+=1
 verses.append(dict(ref=r,text=t,asv=en[r],g=token_ids))
dual.export(P)
status_counts.setdefault("Unresolved",0)
report=dict(dual_counts=dict(dual.stats),books=len(books),chapters=len(counts),references=len(eo),blank_ASV=[r for r in en if not en[r]],policy="dictionary and fixed reference rules; name spellings checked against ASV offline",tokens=sum(len(t.split()) for t in eo.values()),statuses=dict(status_counts),dictionary_rows=sum(map(len,lex.values())),sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()})
print(report)
(P/'audit.json').write_text(json.dumps(report,indent=2))
data=dict(names=dict(zip(books,names)),entries=[list(e) for e in entries],verses=verses)
from reading import compile_choices
print(compile_choices(data,P/"reading-choices.csv"))
from web_layer import attach
attach(data)
import kjv_layer
kjv_layer.attach(data)
# The Apocrypha follows Revelation, with the KJV Apocrypha as its English.
import apocrypha
from reading import pick
print(apocrypha.extend(data,dual,ids,entries,pick))
data['entries']=[list(e) for e in entries]
payload=json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
assert json.loads(payload)==data
(P/'index.html').write_text((P/'reader.html').read_text().replace('galilee.jpg','data:image/jpeg;base64,'+base64.b64encode((P/'galilee.jpg').read_bytes()).decode()).replace('__DATA__',payload))
