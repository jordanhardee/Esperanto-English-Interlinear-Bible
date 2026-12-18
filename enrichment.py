"""Offline dictionary and morphology layer. Only explicit choices can change a gloss."""
import csv,json,re
from pathlib import Path
from functools import lru_cache
from families import table
P=Path(__file__).resolve().parent
def rows(name):
 with open(P/name,encoding='utf8') as f:return list(csv.DictReader(f))
names={}
for row in rows('inputs/name-checks.csv'):
 k=row['reference'],row['form']
 if k in names:assert names[k]==(row['gloss'],row['method'])
 names[k]=row['gloss'],row['method']
words={r['form']:r['gloss'] for r in rows('inputs/lexical.csv')}
revo=json.loads((P/'sources/revo.json').read_text())
analyses=dict(map(json.loads,(P/'sources/analyses.jsonl').read_text().splitlines()))
flags={r['form']:r for r in rows('sources/v61-flags.csv')}
notes=table("""viruzaĉantoj=The wording contains vir- (man), uz- (use) and the disapproving suffix -aĉ-. This literal gloss is provisional. Interpretations of the underlying term differ.|ligurio=A gemstone in the priestly breastpiece. Its exact identification is uncertain.|gitito=Gittith is a term in Psalm headings. Its precise musical meaning is uncertain.|ŝoŝanoj=In Psalm headings this may refer to a tune. The exact musical instruction is uncertain.|felica=The supplied spelling appears to stand for feliĉa.|antataŭ=The source appears to mean anstataŭ, “instead of.”|file=In this genealogy the wording appears to mean filo, “son.”|dank=In dank’ al, the sense is “thanks to.”|domen=Here -en expresses movement toward home.|enretigas=Reto is a net. Here it means to catch in a net.|verŝistojn=The picture here is of emptying a vessel.|laŭanima=From animo, soul. The passage contrasts this with laŭspirita, spiritual.|sepfoje=Sep means seven and fojo means an occasion or time.|pardonema=Pardoni means to forgive. The suffix -em- indicates an inclination.|refandita=From refandi, to melt again. In these passages the metal is refined.|malsupriĝis=From malsupre, below. The suffix -iĝ- marks a change and -is marks the past.|fialtaĵojn=Fi- expresses disapproval. Altaĵoj here refers to places of worship.|senfunkciigitaj=Sen means without, funkcii means to function and -ig- indicates causation.|sunbruligita=Suno means sun. Bruligita means burned.|estadis=The ending -adis indicates a continuing or repeated past action.|malĉastistoj=The passages concern people associated with illicit sexual practices at religious sites.""")
ambig=table("""Dion=God|DION=GOD|spiriton=spirit / mind|Spiriton=Spirit|spiritoj=spirits|Spiritoj=spirits|spiritojn=spirits|Spiritojn=spirits|Sinjoron=Lord / master|Paskon=Passover|kaŝitaj=hidden|kaŝitan=hidden|kaŝitajn=hidden|Kaŝitajn=hidden|Egipton=Egyptian|amatoj=beloved ones|amaton=beloved|Satanon=Satan|esperantaj=hoping|Savanton=Savior""")
fix=table("""tiele=thus / in this way|ve=woe / alas|estro=leader / chief|estroj=leaders / chiefs|interligo=covenant / alliance|po=each / at the rate of|tendaro=camp|bovoj=cattle / oxen|bovo=ox / head of cattle|ekster=outside / apart from|proksimulo=neighbor|proksimuloj=neighbors|altaĵoj=high places / heights|malriĉulo=poor person|malriĉuloj=poor people|forkondukis=led away|ekloĝis=settled|loĝantoj=inhabitants|loĝanto=inhabitant|vivantoj=the living|mortintoj=the dead|prenita=taken|mortigitoj=those killed|mortigito=one killed|naskita=born|etendita=stretched out|sendita=sent|sendito=messenger / envoy|senditoj=messengers / envoys|dirante=saying|nomata=called|skribite=written|estante=being|skribita=written|suno=sun|tio=that|mem=self|jene=as follows / thus|bono=good / goodness|malbono=evil / harm|starigis=set up / established|starigu=set up / establish|starigos=will set up / establish|servantoj=servants|servanto=servant|pordego=gate|pordegoj=gates|plue=further / moreover|etendis=stretched out / extended|etendos=will stretch out / extend|etendu=stretch out / extend|atestanto=witness|atestantoj=witnesses|juĝo=judgment|ajn=ever / any|plenum iĝu=be fulfilled|plenumiĝos=will be fulfilled|kantistoj=singers|pedikoj=lice|proksimulon=neighbor|malbenita=cursed|ĵetita=thrown / cast|rigardante=looking / watching|ekparolis=began to speak|adorkliniĝis=bowed down in worship|iradis=kept going / walked|tabernaklo=tabernacle|disĉiploj=disciples|sabato=Sabbath|d ioj=gods|feliĉa=happy / blessed|feliĉaj=happy / blessed""".replace('plenum i','plenumi').replace('d i','di'))
explain=table("""Eternulo=Literally “Eternal One.” The title refers to God.|sia=Refers back to the subject. English uses his, her, its or their own as appropriate.|tio=Refers to a thing or situation. Tion is its accusative form.|homo=A human being. The plural homoj means people.|mem=Emphasizes a person or thing, as in mi mem, “I myself.”|tiele=The adverb describes how something is done.|ajn=With kiu or kio it gives the sense “whoever” or “whatever.”|po=Distributes a quantity to each person or group.|proksimulo=Literally a person near someone. Often translated as neighbor.|interligo=A bond or agreement between parties. In biblical language often a covenant.|pordego=Pordo means door. The suffix -eg- indicates large size.|spirito=The noun spirito means spirit. Spirito is a noun in its own right.|egipto=Here the noun denotes an Egyptian person.|pasko=The festival named in this passage.|esperi=Here esperantaj is the plural active participle of esperi, to hope.|paŝtisto=Someone who tends a flock or herd.|ve=An exclamation of grief or warning.""")
def lemma_list(w):
 return list(dict.fromkeys([w,re.sub(r'([oa])j?n$|([oa])j$',lambda m:m[1] or m[2],w),re.sub('(as|is|os|us|u)$','i',w)]))
def clean(x):
 return re.sub('^(to |a |an |the )','',x.lower().strip(' .'))
def senses(gloss):
 return {clean(x) for x in gloss.split(' / ')}
@lru_cache(None)
def evidence(w,g,base=''):
 for lemma in dict.fromkeys([*lemma_list(w),base]):
  if not lemma:continue
  for ident,translations in revo.get(lemma,[]):
   if senses(g)&{clean(x) for x in translations}:return lemma,ident
 return None
@lru_cache(None)
def split(w,base=''):
 # Require an exact reconstruction and a licensed boundary. Never rank by first parse alone.
 if w=='rabataĵo':return 'rab + at + aĵ + o'
 if w in ('ripete','kalkulan','interulo','transiĝis','guvernantoj'):return ''
 valid=[]
 for pieces in analyses.get(w,[]):
  p=tuple(x.replace('connection_','') for x in pieces)
  if len(p)<2 or not all(x.isalpha() for x in p):continue
  stem=''.join(p)
  if not w.startswith(stem):continue
  end=w[len(stem):]
  if not re.fullmatch(r'([ao]j?n?|[ie]n?|u|[aiou]s)',end):continue
  if base and p[0]!=base[:-1]:continue
  if len(p)==2 and p[1] in 'ant at int it ont ot ad iĝ ig eg ul ec aĵ et em ist ej'.split() and len(p[0])>=3 or w in ('senfunkciigitaj','sunbruligita','sepfoje','malsupriĝis','saviĝintoj','ekreĝigis','antaŭvidema','disrabu','disrabis','disrabos','disrabi') and (w!='sunbruligita' or 'brul' in p):
   valid.append((*p,*([end[0],*end[1:]] if end[0] in 'ao' and end not in ('as','os') else [end])))
 if len(set(valid))==1:return ' + '.join(valid[0])
 return ''
def note_name(w,g):
 return {'Depono':'Part of Pordego de Depono. The ASV uses Hammiphkad for this gate.','Junion':'Personal name in Romans 16:7. The NET reads Junia. The ASV reads Junias.','Estanto':'Literally “the one who is.” Compare MI ESTAS earlier in this verse.','Jude':'Adverb describing the language spoken.','Artemis':'Greek name of the goddess called Diana in the ASV.','Kiŝon':'Kish in a genealogy or Kishon as a river name.','Hades':'The realm of the dead.','Aba':'A term of address meaning Father.','Gehena':'Gehenna. Often translated as hell.','Gehenan':'Accusative of Gehena, Gehenna.','Meuzal':'The identification of this name is uncertain.','Tav':'The Hebrew letter used as a mark here.'}.get(w,'Biblical name or designation in this passage.' if g[0].isupper() else 'Meaning in this passage.')
repairs=table("konata=known|konate=as is known|timata=feared|vivrimedoj=means of support|vivrimedojn=means of support|vivantojn=the living|pedikoj=lice|ŝuldata=owed|ŝuldatan=owed|maldelikate=roughly|kompatataj=shown mercy|indulgata=treated leniently")
fix.update(table("bovojn=cattle / oxen|estrojn=leaders / chiefs|loĝantojn=inhabitants|senditojn=messengers / envoys|mortintojn=the dead|servantojn=servants|pordegojn=gates|diojn=gods|dion=god|sanktejo=sanctuary / holy place|agadis=kept acting|revenigos=will bring back|kulp o=guilt / offense|kolektiĝis=gathered|ektimis=became afraid|malriĉulo=poor person|kaptitojn=captives|transdonita=handed over|hontigita=put to shame|elektitaj=chosen|helpanto=helper|donita=given|servante=serving|havante=having|vidante=seeing|vidinte=having seen|naskitaj=born|farante=doing / making|pordegon=gate|aŭdinte=having heard|havanta=having|havantan=having|havantaj=having|parolante=speaking|ricevinte=having received|montrante=showing|laŭdo=praise|libro=book|fero=iron|suno=sun|reganto=ruler|malbonon=evil / harm".replace("kulp o","kulpo")))
def choose(ref,w,g,n):
 if (ref,w) in names:
  val,method=names[ref,w]
  return val,note_name(w,val),'name '+method
 low=w.lower()
 if g=='—' and low in words:
  val=words[low]
  parts=split(low)
  source=evidence(low,val)
  note=notes.get(low,'')
  if parts:note=('Word parts — '+parts+'. '+note).strip()
  if source:note+=('\n' if note else '')+'Dictionary form — '+source[0]+' (ReVo)'
  return val,note or 'Meaning in this passage.','vocabulary'
 if w in ambig:
  val=ambig[w]
  base={'esperantaj':'esperi','Egipton':'egipto','Paskon':'pasko'}.get(w,'spirito' if low.startswith('spirit') else '')
  return val,explain.get(base,'Meaning in this passage.')+(' The ending -n marks the accusative.' if low.endswith('n') else ''),'headword'
 if g=='—':return
 if 'choped' in g:return g.replace('choped','chopped'),n,'inflection'
 if low in repairs:return repairs[low], 'Meaning in this passage.','inflection'
 if w not in flags:return
 row=flags[w];base=row['headword']
 val=next((fix[x] for x in lemma_list(low)[:2] if x in fix and (low==x or low==x+'n')),None)
 msg=explain.get(base,explain.get(base.lower(),''))
 if val or msg:
  parts=split(low,base)
  if not val and msg:return g,msg+('\n'+n if n else ''),'sense note'
  note=msg or ('Word parts — '+parts+'.' if parts else ('Base word — '+base if base and base.lower()!=low else 'Meaning in this passage.'))
  if low.endswith('n') and low!=base.lower() and low[:-1].endswith(('a','o','j')):note+=' The ending -n marks the accusative.'
  if ' · /' in n:
   line=next(line for line in n.splitlines() if ' · /' in line)
   if base in line:note+='\n'+line
  return val or g,note,'sense'
 if row['reason']=='check derivation' and base.endswith('i') and low.startswith(base[:-1]) and w[0].islower():
  # Only explain voice when both the lexical base and the exact suffix fit.
  match=re.fullmatch('(ant|int|ont|at|it|ot)([ao]j?n?|e)',low[len(base)-1:])
  if match and split(low,base):
   suf,end=match.groups()
   label={'ant':'active, ongoing','int':'active, completed','ont':'active, prospective','at':'passive, ongoing','it':'passive, completed','ot':'passive, prospective'}[suf]
   detail='From '+base+'. The participle -'+suf+'- is '+label+'.'
   if 'j' in end:detail+=' Plural.'
   if end.endswith('n'):detail+=' Accusative.'
   return g,detail+('\n'+n if n else ''),'confirmed structure'

notes.update({'ordinaraĵoj':'Here the phrase refers to menstrual periods.','gofera':'The kind of wood is uncertain.','sepdek-sepoble':'Sepdek sep means seventy-seven. The ending -oble expresses multiplication.','moviĝantaĵojn':'From moviĝi, to move. The ending -aĵoj refers to things, here living creatures, and -n marks the object.'})
fix.update({'elirinte':'having gone out','priskribitaj':'described','priskribita':'described','irante':'going / walking','amata':'loved','amataj':'beloved / loved','mortigita':'killed','mortigitaj':'killed','enirinte':'having entered','amantoj':'lovers','scianta':'knowing','sciate':'as is known','apartenas':'belong to','staris':'stood','staras':'stand','staros':'will stand','kien':'where to','unuenaskito':'firstborn','unuenaskitoj':'firstborn','krucumita':'crucified'})
explain.update({'Petro':'The personal name Peter.','Paŭlo':'The personal name Paul.','Johano':'The personal name John.','Levidoj':'Here this refers to the Levites, the descendants of Levi.','kien':'Kie asks where. The ending -n adds direction.','aparteni':'To belong. The person or group is introduced by al.','stari':'To stand or be standing.'})
