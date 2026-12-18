"""Build compact display choices separately from the unabridged learner entries."""
import re,csv
from collections import Counter
from gloss_engine import PUNCT
from families import table
klinis={'GEN 49:15':'bent','JDG 11:35':'brought low','1SA 24:8':'bowed','1SA 28:14':'bowed',
'2SA 22:10':'bowed','PSA 18:9':'bowed','PSA 116:2':'inclined','PSA 119:112':'inclined',
'PRO 5:13':'inclined','LAM 2:10':'bowed','JOH 8:6':'bent down','JOH 8:8':'bent down','JOH 21:20':'leaned'}
short=table("""pastro=priest|pastroj=priests|nomo=name|nomoj=names|patro=father|tiele=thus|tial=therefore|kial=why|jaroj=years|jaro=year|mil=thousand|kune=together|fratoj=brothers|popolo=people|popoloj=peoples|tuta=whole|sankta=holy|sanktaj=holy|devas=must|loko=place|lokoj=places|domo=house|domoj=houses|paŝtisto=shepherd|paŝtistoj=shepherds|ordonis=commanded|parolis=spoke|komenco=beginning|tendaro=camp|pordego=gate|pordegoj=gates|sinjoro=lord|idoj=offspring|paŝtis=tended|tabernaklo=tabernacle|obeis=obeyed|profetis=prophesied|profeto=prophet|profetoj=prophets|vendis=sold|profetino=prophetess|dirante=saying|diris=said|respondis=answered|eterna=eternal|vivon=life|panon=bread|pano=bread|ĉevaloj=horses|ĉevalo=horse|akvo=water|ĉiam=always|komencis=began|filo=son|filoj=sons|filino=daughter|filinoj=daughters|servisto=servant|servistoj=servants|disĉiploj=disciples|disĉiplo=disciple|apostoloj=apostles|apostolo=apostle|preĝis=prayed|oro=gold|arĝento=silver|reĝo=king|reĝoj=kings|reĝino=queen|sango=blood|lumo=light|mallumo=darkness|nokto=night|monto=mountain|montoj=mountains|predikis=preached|preĝu=pray|komandis=commanded|malriĉa=poor|malriĉaj=poor|sagoj=arrows|pardonis=forgave|vidis=saw|aŭdis=heard|trinkis=drank|manĝis=ate|peko=sin|pekoj=sins|pekis=sinned|kompato=compassion|kompatema=merciful|pardonema=forgiving|ve=woe|frukto=fruit|fruktoj=fruits|ĉirkaŭe=around|edzino=wife|edzo=husband|infano=child|infanoj=children|legebla=readable|dankon=thanks""")
def pick(ref,words,i,g,english,freq):
 w=words[i];opts=g.split(' / ')
 if len(opts)<2:return
 prev=words[i-1] if i else ''
 following=words[i+1:i+4]
 if w=='klinis' and ref in klinis:return klinis[ref],'passage'
 if w=='estu' and ref=='GEN 1:3':return 'let there be','passage'
 if w in ('estas','estis'):
  if prev in ('mi','li','ŝi','ĝi','tio','dio','jesuo','kiu','tiu','ĉiu','neniu','kio','ĉio','nenio','unu'):
   return ('am' if prev=='mi' else 'is') if w=='estas' else 'was','subject'
  if prev in ('ni','vi','ili','kiuj','tiuj','ĉiuj'):return ('are' if w=='estas' else 'were'),'subject'
 if w=='ĉar' and 'because' in opts:return 'because','common sense'
 if w=='de' and 'of' in opts and prev in ('filo','filoj','filon','filojn','filino','filinoj','filinon','vorto','vortoj','nomo','spirito','domo','domon','reĝo','lando','landon','mano','manoj','idaro','idoj','tribo','urbo','libro','popolo','voĉo','voĉon'):return 'of','phrase'
 if w=='de' and 'from' in opts and prev in ('for','malproksime','deiris','foriris','forkuris','deturnis','apartiĝis','fuĝis'):return 'from','phrase'
 if w=='por' and following and len(following[0])>3 and following[0].endswith('i'):return 'to','phrase'
 if w=='ĉu' and 'question marker' in opts and (i==0 or prev in ('scias','scii','demandis','vidi','vidu')):return ('question marker' if i==0 else 'whether'),'phrase'
 if w=='sinjoro' and 'lord' in opts and following and following[0] in ('dio','jesuo','eternulo','kristo'):return 'lord','phrase'
 if w in ('ĉielon','ĉielo') and ref=='GEN 1:1':return 'heaven','passage'
 if w=='por' and following and following[0]=='ke':return 'so','phrase'
 if w=='kiu' and prev in ('homo','viro','virino','patro','filo','servisto','dio','jesuo','reĝo'):return 'who','phrase'
 if w in ('spirito','spiriton') and ('sankta' in prev or 'sankta' in following or following[:2]==['de','dio']):return 'spirit','phrase'
 if w=='voĉo' or w=='voĉon':
  if prev in ('laŭta','laŭtan','granda','grandan') or following[:1]==['de']:return 'voice','phrase'
 if w in ('sinjoro','sinjoron') and ref.startswith(('GEN ','EXO ','MAT ','LUK ','JOH ')) and 'sir' in opts:return
 # Limit English evidence to one whole content word, among existing senses only.
 if freq[w]==1 and len(w)>=4 and w not in ('estas','estis','kiuj','kiun','kiujn','tiel','kiel','unuj','tiuj','kion','sinjoro','sinjoron'):
  hits=[x for x in opts if len(x)>=4 and x.isalpha() and english[x.lower()]==1]
  if len(hits)==1:return hits[0],'parallel clue'
 base=w[:-1] if w.endswith(('on','an','ojn','ajn')) else w
 if base=='sinjoro':return
 if short.get(base) in opts:return short[base],'common sense'
def compile_choices(data,path):
 stats=Counter()
 with open(path,'w',encoding='utf8',newline='') as f:
  out=csv.writer(f);out.writerow(['reference','position','word','reading','full','basis'])
  for v in data['verses']:
   raw=v['text'].split()
   words=[w.strip(PUNCT).lower() for w in raw]
   freq=Counter(words)
   english=Counter(re.findall('[a-z]+',v['asv'].lower()))
   hints={}
   for i,j in enumerate(v['g']):
    g=data['entries'][j][0]
    if ' / ' not in g:continue
    result=pick(v['ref'],words,i,g,english,freq)
    if result:
     h,basis=result
     hints[str(i)]=h
     stats[basis]+=1
     out.writerow([v['ref'],i,raw[i],h,g,basis])
    else:stats['multiple kept']+=1
   if hints:v['short']=hints
 return stats
