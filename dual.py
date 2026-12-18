"""Supplemental Esperanto lexicon. Bible verses never enter this module."""
import re, gzip, html, zipfile, csv
from collections import defaultdict,Counter
from functools import lru_cache
from gloss_engine import PUNCT, morph, split_senses
from corrections import CUSTOM
from families import analyze
from linguistic import context,vocab
import enrichment
from supplement import select, explain
from pathlib import Path

def clean(s):
 return ' '.join(html.unescape(re.sub('<[^>]*>', ' ',s)).split())

def load(path):
 heads=defaultdict(list);variants=defaultdict(set)
 with zipfile.ZipFile(path) as z:
  for name in sorted(z.namelist()):
   if name.startswith('__') or not name.endswith('.html'):continue
   with gzip.open(z.open(name)) as f: data=f.read(16000000).decode()
   if len(data)>=15999999:raise ValueError(name)
   for item in re.findall('<w>(.*?)</w>',data,re.S):
    match=re.search('<a name="([^"]+)"',item)
    if not match:continue
    key=html.unescape(match[1])
    ipa=re.search('color:#555;">(/[^<>]+/)',item)
    for variant in re.findall('<variant name="([^"]+)"',item):
     variants[html.unescape(variant)].add(key)
    for block in re.split(r'<div style="margin-top:0(?:\.6em)?;">',item)[1:]:
     part=re.search('<i>([^<]+)</i>',block)
     if not part:continue
     defs=[clean(s) for s in re.findall(r'<(?:li|div)>([^<>]+)</(?:li|div)>',block)]
     heads[key].append((part[1],defs,ipa[1] if ipa else ''))
 return heads,variants

# Explicitly limited translations for biblical vocabulary and inflected proper names.
PREFERRED=dict(pair.split('=') for pair in (
 'Jerusalemo=Jerusalem|Izraelo=Israel|Davido=David|Jordano=Jordan|Aarono=Aaron|Plejaltulo=Most High|Paŭlo=Paul|Ezra=Ezra|Johano=John|Jozefo=Joseph|Abrahamo=Abraham|Baalo=Baal|Raĥelo=Rachel|Kornelio=Cornelius|Jesuo=Jesus|Andreo=Andrew|Jiftaĥo=Jephthah|Etiopujo=Ethiopia|Klaŭdio=Claudius|Adamo=Adam|Aĥabo=Ahab|'
 'sescent=six hundred|kvarcent=four hundred|kikaro=talent (weight)|malĉastistino=prostitute|jaraĝa=years old|greko=Greek|fikse=steadily|servantino=maidservant|diradi=to say repeatedly|subiro=setting|lavujo=basin|teren=to the ground|ĥomero=homer (measure)|puriĝi=to become clean|malaltaĵo=lowland|trompe=deceitfully|tetrarĥo=tetrarch|orientano=easterner|muelŝtono=millstone|hebreo=Hebrew|sankte=in a holy manner|infanino=girl|malamike=with hostility|mallonge=briefly|ĉien=everywhere|komprenado=understanding|nenien=nowhere|ŝafeto=lamb'
 ).split('|'))
FORM={'neniun':'no one','iun':'someone','iujn':'some','malamantoj':'enemies','malamantojn':'enemies','malamanto':'enemy','restintoj':'those who remained','mortiginto':'killer','mortiginton':'killer','elektitoj':'chosen ones','elektito':'chosen one','invititoj':'invited guests','diradis':'kept saying','predikanto':'preacher','puriĝos':'will become clean','puriĝis':'became clean','timantoj':'those who fear','sidanto':'one who sits','ĉirkaŭantoj':'those around','kalkulitoj':'those counted','kikarojn':'talents (weight)','kikaroj':'talents (weight)','ha':'ah'}
POS=dict(noun='noun',adj='adjective',adv='adverb',pron='pronoun',verb='verb',num='number',name='proper name',det='determiner',conj='conjunction',prep='preposition',particle='particle',intj='interjection')
ENDINGS={'is':'past','as':'present','os':'future','us':'conditional','u':'volitive'}
def kind(w,k):
 if k.lower()==w:return 'base'
 if k in ('mi','vi','li','ŝi','ĝi','ni','ili','si','kiu','tiu','ĉiu','iu','neniu','tio','kio','ĉio','nenio','io') and w.startswith(k) and w[len(k):] in ('n','j','jn'):
  return 'pronoun'
 if k.endswith('i') and w.startswith(k[:-1]):
  return ENDINGS.get(w[len(k)-1:],'derived')
 if k[-1:] in ('o','a') and w.startswith(k.lower()):
  tail=w[len(k):]
  if tail in ('j','jn','n'):
   return ('noun' if k.endswith('o') else 'adjective')+(' plural' if 'j' in tail else ' object')
 return 'derived'

def norm(x):
 return re.sub(r'\s*\([^()]*\)','',x).strip(' .').casefold().removeprefix('to ')

SAFE_EXTRA={'lando':{'nation'},'tero':{'solid ground'},'povi':{'be able to'},'devi':{'ought'},'vorto':{'promise'},'leviĝi':{'rise up'},'apud':{'alongside','adjacent to'},'preni':{'seize'},'dezerto':{'wasteland'},'kolero':{'rage'},'trovi':{'discover','encounter'},'malamiko':{'opponent'},'regno':{'territory'},'vesto':{'clothes','outfit'},'limo':{'border'},'koni':{'be familiar with'},'plu':{'longer'},'ĉirkaŭe':{'surrounding'}}
class Dual:
 def __init__(self,engine,path):
  self.e=engine
  self.d,self.v=load(path)
  self.stats=Counter()
  self.family_rows=Counter()
  self.decisions=[]
  self.edits=[]
  self.review=Counter()
  self.changed=Counter()

 def match(self,raw):
  w=raw.lower()
  for k in dict.fromkeys([raw,w]):
   if k in self.d:return [k]
  variants={x for x in self.v.get(w,()) if x in self.d and (not x[0].isupper() or raw[0].isupper())}
  if variants:return sorted(variants)
  # Not every dictionary record has a complete variant table.
  for suffix in ENDINGS:
   if w.endswith(suffix):
    k=w[:-len(suffix)]+'i'
    if any(p=='verb' for p,_,_ in self.d.get(k,())):return [k]
  return []

 @lru_cache(None)
 def resolve(self,raw):
  old,status=select(raw,self.e)
  note=explain(raw,old,status)
  token=raw.strip(PUNCT);w=token.lower()
  if w in CUSTOM:
   value,detail=CUSTOM[w]
   if w=='estu':
    ipa=next((a for _,_,a in self.d.get('esti',[]) if a),'')
    if ipa:detail+='\nPronunciation of esti — '+ipa
   return value,detail,'added' if status.startswith('Unresolved') else 'corrected',w,''
  matches=self.match(token) if token else []
  if not matches:return old,note,'no match','',''
  if len(matches)>1:return old,note,'several headwords',' / '.join(matches),''
  key=matches[0];records=self.d[key];form=kind(w,key)
  pos=list(dict.fromkeys(POS[p] for p,_,_ in records if p in POS))
  ipa=next((a for _,_,a in records if a),'')
  senses=list(dict.fromkeys(g.strip(' .') for p,ds,_ in records if p in POS for g in ds if not re.search(r'spelling of|alternative form|abbreviation of|misspelling|obsolete form',g,re.I)))
  simple=list(dict.fromkeys(s.strip(' .') for d in senses if len(d)<100 for s in re.split(r'[,;](?![^()]*\))',d) if s.strip()))
  candidates={norm(x) for x in simple if x}
  primary={norm(x) for d in self.e.lex.get(key,()) for x in split_senses(d) if x}
  shared=(candidates & primary)-{''}
  g=old
  reason='supplement'
  if status.startswith('Unresolved'):
   value=FORM.get(w)
   if not value and key in PREFERRED and form!='derived':
    value=morph(PREFERRED[key],form)
   if not value and form=='base' and len(senses)==1 and pos==['number'] and re.fullmatch('[a-z -]{2,26}',senses[0]):value=senses[0]
   if not value:return old,note,'needs translation',key,' / '.join(senses)
   g=value;note='';reason='added'
  elif shared:
   reason='agreement'
   # Do not reorder curated or function words. Only promote an existing displayed sense.
   if 'ESPDIC (' in status and 'Adapted senses' not in status and 'fixed draft' not in status and form!='derived' and not key[0].isupper():
    options=old.split(' / ')
    favored={norm(morph(x,form)) for x in shared}
    ordered=sorted(options,key=lambda s:norm(s) not in favored)
    if ordered!=options and all(len(x)>1 for x in options):
     g=' / '.join(ordered);reason='promoted'
  elif primary and candidates:reason='different senses'
  # Ambiguous analyses stay in the editorial file, not in the short translation.
  facts=[]
  if note:facts.append(note)
  if form=='derived' and reason!='added' and key.lower()!=w and not re.fullmatch(r'(mi|vi|li|ŝi|ĝi|ni|ili|si)a(jn|j|n)',w):
   return old,note,'check derivation',key,' / '.join(senses)
  if ipa or pos:
   label = 'Base word — ' if key.lower()!=w else ''
   facts=[x.replace('Base word — '+key+'\n','').removesuffix('Base word — '+key).strip() for x in facts]
   facts.append(label+' · '.join(filter(None,[key,ipa,', '.join(pos)])))
  if form=='pronoun':
   if 'j' in w[len(key):]:facts.append('Plural form')
   if w.endswith('n'):facts.append('The -n ending marks the accusative.')
  if form.startswith('noun') or form.startswith('adjective'):
   if form.endswith('plural') and 'plural' not in note.lower():facts.append('Plural form')
   if w.endswith('n') and 'accusative' not in note.lower():facts.append('The -n ending marks the accusative.')
  if form in ENDINGS.values() and form not in note.lower():facts.append(form.capitalize()+' form')
  if reason not in ('different senses','added') and form!='derived' and not key[0].isupper() and not (key in self.e.manual or w in self.e.manual):
   known={norm(x) for x in g.split(' / ')}|primary
   extras=[s for s in simple if norm(s) not in known and len(s)<=32 and re.fullmatch(r"[A-Za-z ’'-]+",s)]
   extras=[x for x in extras if norm(x) in SAFE_EXTRA.get(key,set())]
   if extras and shared:facts.append('Also for '+key+' — '+', '.join(extras[:2]))
  return g,'\n'.join(filter(None,facts)),reason,key,' / '.join(senses)

 def choose(self,raw,ref=""):
  gloss,note,why,key,defs=self.resolve(raw)
  word=raw.strip(PUNCT)
  specific=context(ref,word)
  decision=None
  if word.lower() not in CUSTOM:
   if specific:decision=(*specific,'context')
   elif gloss=='—' and note=='No meaning is available yet.':decision=vocab.get(word)
  if decision:
   gloss,note,method=decision
   why='added' if select(raw,self.e)[1].startswith('Unresolved') else 'corrected'
   key=word
   self.decisions.append([ref,word,gloss,method,note])
  elif gloss=='—' and note=='No meaning is available yet.':
   word=raw.strip(PUNCT)
   result=analyze(word)
   if result:
    gloss,note,rule=result
    why,key='added',word
    self.family_rows[(word,rule,gloss,note)]+=1
  old=select(raw,self.e)[0]
  if word.lower() not in CUSTOM and not specific:
   update=enrichment.choose(ref,word,gloss,note)
   if update and update[:2]!=(gloss,note):
    value,detail,method=update
    if method in ('inflection','headword','sense') and ' · /' in note and ' · /' not in detail:
     detail+='\n'+next(line for line in note.splitlines() if ' · /' in line)
    self.edits.append([ref,word,gloss,value,method])
    # Preserve the v6.1 layer reports as a record of their own decisions.
    why='added' if old=='—' else 'corrected'
    gloss,note=value,detail
    key=word
  import eight
  change=eight.revise(ref,word,gloss,note,why,key)
  if change:
   self.edits.append([ref,word,gloss,change[0],"v8 "+why])
   gloss,note,why=change
  self.stats[why]+=1
  if why in ('different senses','several headwords','needs translation','check derivation'):self.review[(why,raw.strip(PUNCT),key,old,defs)]+=1
  if old!=gloss:self.changed[(why,raw.strip(PUNCT),key,old,gloss)]+=1
  return gloss,note
 def export(self,path):
  with (path/'v7-edits.csv').open('w',encoding='utf8',newline='') as f:
   writer=csv.writer(f)
   writer.writerow(['reference','form','before','after','method'])
   writer.writerows(self.edits)
  with (path/'linguistic-decisions.csv').open('w',encoding='utf8',newline='') as f:
   writer=csv.writer(f)
   writer.writerow(['reference','word','meaning','method','explanation'])
   writer.writerows(self.decisions)
  with (path/'word-families.csv').open('w',encoding='utf8',newline='') as f:
   writer=csv.writer(f)
   writer.writerow(['occurrences','word','rule','gloss','explanation'])
   for row,n in self.family_rows.most_common():writer.writerow([n,*row])
  for name,values,last in [('dictionary-review',self.review,'supplemental_senses'),('gloss-changes',self.changed,'new_gloss')]:
   with (path/(name+'.csv')).open('w',encoding='utf8',newline='') as f:
    writer=csv.writer(f)
    writer.writerow(['occurrences','reason','form','headword','old_gloss',last])
    for key,n in values.most_common():writer.writerow([n,*key])
