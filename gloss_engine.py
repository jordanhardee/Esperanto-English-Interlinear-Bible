"""Dictionary-first vocabulary glosses; no generated Scripture, no network or AI calls."""
import re
from functools import lru_cache
from collections import Counter

WORD=re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)?")
PUNCT='.,;:!?—–-()[]{}«»“”„"‘’…'
# Explicit English irregulars. These are inflections, not semantic substitutions.
IRREG=dict(x.split(':') for x in ('be:was,been,being,is,are,were;have:had,had,having,has;do:did,done,doing,does;go:went,gone,going,goes;come:came,come,coming,comes;make:made,made,making,makes;give:gave,given,giving,gives;take:took,taken,taking,takes;see:saw,seen,seeing,sees;say:said,said,saying,says;eat:ate,eaten,eating,eats;drink:drank,drunk,drinking,drinks;write:wrote,written,writing,writes;read:read,read,reading,reads;bring:brought,brought,bringing,brings;buy:bought,bought,buying,buys;think:thought,thought,thinking,thinks;teach:taught,taught,teaching,teaches;seek:sought,sought,seeking,seeks;find:found,found,finding,finds;know:knew,known,knowing,knows;hear:heard,heard,hearing,hears;stand:stood,stood,standing,stands;sit:sat,sat,sitting,sits;run:ran,run,running,runs;fall:fell,fallen,falling,falls;rise:rose,risen,rising,rises;arise:arose,arisen,arising,arises;bear:bore,borne,bearing,bears;beget:begot,begotten,begetting,begets;begin:began,begun,beginning,begins;break:broke,broken,breaking,breaks;choose:chose,chosen,choosing,chooses;drive:drove,driven,driving,drives;draw:drew,drawn,drawing,draws;fight:fought,fought,fighting,fights;flee:fled,fled,fleeing,flees;fly:flew,flown,flying,flies;forget:forgot,forgotten,forgetting,forgets;forgive:forgave,forgiven,forgiving,forgives;get:got,gotten,getting,gets;grow:grew,grown,growing,grows;hold:held,held,holding,holds;keep:kept,kept,keeping,keeps;lead:led,led,leading,leads;leave:left,left,leaving,leaves;lose:lost,lost,losing,loses;meet:met,met,meeting,meets;pay:paid,paid,paying,pays;put:put,put,putting,puts;send:sent,sent,sending,sends;set:set,set,setting,sets;slay:slew,slain,slaying,slays;sleep:slept,slept,sleeping,sleeps;speak:spoke,spoken,speaking,speaks;spend:spent,spent,spending,spends;spread:spread,spread,spreading,spreads;swear:swore,sworn,swearing,swears;tell:told,told,telling,tells;throw:threw,thrown,throwing,throws;understand:understood,understood,understanding,understands;wear:wore,worn,wearing,wears;weep:wept,wept,weeping,weeps;win:won,won,winning,wins;cut:cut,cut,cutting,cuts;hurt:hurt,hurt,hurting,hurts;let:let,let,letting,lets;shut:shut,shut,shutting,shuts;build:built,built,building,builds;catch:caught,caught,catching,catches;feel:felt,felt,feeling,feels;feed:fed,fed,feeding,feeds;hang:hung,hung,hanging,hangs;lay:laid,laid,laying,lays;lie:lay,lain,lying,lies;mean:meant,meant,meaning,means;shake:shook,shaken,shaking,shakes;shine:shone,shone,shining,shines;show:showed,shown,showing,shows;sing:sang,sung,singing,sings;smite:smote,smitten,smiting,smites;steal:stole,stolen,stealing,steals;strike:struck,struck,striking,strikes;tear:tore,torn,tearing,tears;bind:bound,bound,binding,binds;cast:cast,cast,casting,casts;become:became,become,becoming,becomes;deal:dealt,dealt,dealing,deals;dig:dug,dug,digging,digs;drink:drank,drunk,drinking,drinks;swim:swam,swum,swimming,swims;wake:woke,woken,waking,wakes;wind:wound,wound,winding,winds;withdraw:withdrew,withdrawn,withdrawing,withdraws').split(';'))
IRREG.update({"blow":"blew,blown,blowing,blows","add":"added,added,adding,adds","bid":"bade,bidden,bidding,bids","lend":"lent,lent,lending,lends","rend":"rent,rent,rending,rends","spring":"sprang,sprung,springing,springs"})
IRREG.update({'fling':'flung,flung,flinging,flings','cling':'clung,clung,clinging,clings','sling':'slung,slung,slinging,slings','sting':'stung,stung,stinging,stings','swing':'swung,swung,swinging,swings'})
PLURAL=dict(x.split(':') for x in 'man:men;woman:women;child:children;person:people;foot:feet;tooth:teeth;ox:oxen;sheep:sheep;fish:fish;deer:deer;life:lives;wife:wives;knife:knives;leaf:leaves;calf:calves;loaf:loaves;thief:thieves;wolf:wolves;brother:brothers;mouse:mice;heaven:heavens'.split(';'))
MASS=set('water bread food money cattle offspring furniture clothing livestock equipment news dust gold silver wisdom knowledge darkness light blood flesh fruit grain grass sand milk wine oil peace grace mercy faith righteousness love'.split())
STOP=set('a an the of in on at to for and or but by from with as is are was were be been being he she it they his her their them him i you ye thou thy thee that this those these which who what when where how not no all so shall will would should can could may might'.split())
# Curated biblical alternatives, not a fixed translation of each occurrence.
CURATED={'krei':'to create, to make, to produce','firmaĵo':'firmament, solid ground, firm structure','kolektiĝo':'gathering, assembly','nomi':'to name, to call','apartigi':'to separate, to divide, to set apart','solenaskita':'only-begotten, only child','Eternulo':'Eternal One','eternulo':'Eternal One','sinjoro':'lord, master, sir','spirito':'spirit, mind','regno':'kingdom, realm','graco':'grace, mercy','peko':'sin, transgression','justeco':'righteousness, justice','justa':'righteous, just, fair','sankta':'holy, sacred','paŝtisto':'shepherd, herdsman','ŝvebi':'to hover, to float','malbonulo':'wicked person, evildoer','bonulo':'good person','malbono':'evil, harm','fidi':'to trust, to have faith in','kredi':'to believe, to credit','manko':'lack, shortage','homo':'person, man, human being','savanto':'savior, deliverer','mortinto':'dead person','ĉu':'whether, (question marker)','ĉi':'(near demonstrative)','sia':'one’s own','si':'oneself','sin':'oneself','fariĝi':'to become, to come into being','kolektiĝi':'to gather, to assemble','ĉielo':'heaven, sky','tero':'earth, land, soil','abismo':'abyss, deep','dezerta':'desolate, deserted','senforma':'formless, shapeless','lumo':'light','mallumo':'darkness','akvo':'water','naski':'to bear, to give birth to','naskiĝi':'to be born','perei':'to perish','beno':'blessing','paco':'peace','pastro':'priest, pastor','servanto':'servant','evangelio':'gospel','bapti':'to baptize','bapto':'baptism','baptisto':'Baptist','vivo':'life','vivi':'to live','amo':'love','ami':'to love','manĝi':'to eat','manĝaĵo':'food','pano':'bread','robo':'robe, gown','vesto':'garment, clothing','lavi':'to wash','mortigi':'to kill, to slay','morti':'to die','komenco':'beginning, start','vorto':'word','fidela':'faithful','fido':'faith, trust','pardonpeti':'to ask forgiveness','aldoni':'to add','paciganto':'peacemaker','feliĉa':'happy, fortunate, lucky','celi':'to aim at, to seek','konduki':'to lead, to guide','enblovi':'to blow into','kampa':'of the field, rural','suferi':'to suffer, to endure','fanfaroni':'to boast','bonfari':'to do good, to act kindly','ŝveligi':'to puff up, to inflate','potenculo':'mighty one, powerful person','konsilisto':'counselor, adviser','Adam':'Adam','Eva':'Eve','Kaino':'Cain','Abel':'Abel','Noa':'Noah','Semo':'Shem','Ĥam':'Ham','Jafet':'Japheth','pardoni':'to forgive, to pardon'}

NAMES=dict(x.split('=') for x in "Cebaot=Hosts|Babel=Babylon|Efraim=Ephraim|Moab=Moab|Cion=Zion|Jordan=Jordan|Joab=Joab|Manase=Manasseh|Samuel=Samuel|Ĥizkija=Hezekiah|Isaak=Isaac|Gilead=Gilead|Jonatan=Jonathan|Abŝalom=Absalom|Jerobeam=Jeroboam|Benjamen=Benjamin|Elija=Elijah|Aĥab=Ahab|Esav=Esau|Nebukadnecar=Nebuchadnezzar|Jehoŝafat=Jehoshaphat|Eleazar=Eleazar|Edom=Edom|Daniel=Daniel|Simon=Simon|Baal=Baal|Eliŝa=Elisha|Lebanon=Lebanon|Asa=Asa|Ŝeĥem=Shechem|Ĥebron=Hebron|Laban=Laban|Cidkija=Zedekiah|Ijob=Job|Ruben=Reuben|Joŝija=Josiah|Bileam=Balaam|Jehu=Jehu|Ester=Esther|Abner=Abner|Jesaja=Isaiah|Mordeĥaj=Mordecai|Cadok=Zadok|Jehojada=Jehoiada|Reĥabeam=Rehoboam|Haman=Haman|Gad=Gad|Baŝan=Bashan|Iŝmael=Ishmael|Joaŝ=Joash|Balak=Balak|Jiŝaj=Jesse|Asaf=Asaph|Herodo=Herod|Sodom=Sodom|Naftali=Naphtali|Aĥaz=Ahaz|Ŝimei=Shimei|Azarja=Azariah|Sara=Sarah|Raĥel=Rachel|Ŝemaja=Shemaiah|Bet-Leĥem=Bethlehem|Bet-El=Bethel|Ŝadraĥ=Shadrach|Meŝaĥ=Meshach|Abed-Nego=Abednego|Ŝuŝan=Shushan|Adam=Adam|Eva=Eve|Kaino=Cain|Abel=Abel|Noa=Noah".split('|'))
CURATED.update(dict(x.split('=') for x in "judo=Jew|judujo=Judea|amonido=Ammonite|amorido=Amorite|benjamenido=Benjaminite|kanaanido=Canaanite|patrodomo=father’s house|malbonago=evil deed|tendare=in camp|farunofero=meal offering|pekofero=sin offering|reĝado=reign|renkonte=to meet|vizaĝaltere=face to the ground|plejpotenculo=Almighty One|pasko=Passover, Easter|amen=amen|je=(general preposition)|neniu=no one|iu=someone, anyone|purulo=pure person|malpurulo=unclean person|foririgi=to send away|flamkolora=flame-colored|kastelurbo=fortified city|mortigito=slain person|tempo=time, season|mastro=master, owner|edzo=husband|malfacile=with difficulty|korpogardisto=bodyguard|faro=deed, work|loko=place, location|scii=to know|alvoki=to summon, to call|tuta=whole, entire|forte=strongly|malplaĉi=to displease|povi=to be able|ŝnuro=cord, rope|alligi=to tie, to attach|forlasi=to leave, to forsake|forĵeti=to cast away, to discard|reĝa=royal|ruza=crafty, cunning|ruĝa=red, scarlet|plu=further, any more|kiam=when|aj n=whatever".replace('aj n','ajn').split('|')))

CURATED.update({'ripozigi':'to give rest, to make rest','plenumi':'to fulfill, to carry out','fideleco':'faithfulness, fidelity','sanktulo':'holy one, saint','Sanktulo':'Holy One','malfeliĉo':'misfortune, calamity','preferece':'preferentially','obstinigi':'to make stubborn, to harden','gloriĝi':'to be glorified','rajdanto':'horseman, rider','falpuŝiĝi':'to stumble','redoni':'to give back, to restore','leĝaro':'body of law, laws','savi':'to save, to rescue','sekvi':'to follow','peco':'piece, portion','paroli':'to speak, to talk','reganto':'ruler','reginto':'former ruler','fari':'to do, to make','mastro':'master, owner','pardoni':'to forgive, to pardon'})

# General vocabulary priorities, not verse-specific translations.
CURATED.update({'vojo':'way, road, path','karno':'flesh, meat','bona':'good, kind, nice','graco':'grace, favor','gloriĝi':'to become glorious, to be glorified','solenaskita':'only-begotten, only-born','faro':'deed, work, act','celi':'to aim at, to intend, to seek','kolektiĝo':'gathering, assembly','povi':'to be able, can','tago':'day','nokto':'night','super':'above, over','firmaĵo':'firmament, expanse, solid ground'})

# Forms used in both simple verb and participle glosses.
IRREG.update({
 'forsake':'forsook,forsaken,forsaking,forsakes','sell':'sold,sold,selling,sells',
 'ride':'rode,ridden,riding,rides','bend':'bent,bent,bending,bends',
 'weave':'wove,woven,weaving,weaves','interweave':'interwove,interwoven,interweaving,interweaves',
 'foretell':'foretold,foretold,foretelling,foretells','overthrow':'overthrew,overthrown,overthrowing,overthrows',
 'overtake':'overtook,overtaken,overtaking,overtakes','undertake':'undertook,undertaken,undertaking,undertakes',
 'partake':'partook,partaken,partaking,partakes','withstand':'withstood,withstood,withstanding,withstands',
 'rebuild':'rebuilt,rebuilt,rebuilding,rebuilds','split':'split,split,splitting,splits',
 'burst':'burst,burst,bursting,bursts'})
def plural(w):
 if w in {"herdsman","gunman","highwayman","horseman","marksman","spokesman","fisherman","craftsman","kinsman","watchman","workman","countryman","nobleman","serviceman","businessman","gentleman","freeman"}:return w[:-3]+"men"
 if w in MASS:return w
 if w in PLURAL:return PLURAL[w]
 if w.endswith(('s','x','z','ch','sh')):return w+'es'
 if w.endswith('y') and len(w)>1 and w[-2] not in 'aeiou':return w[:-1]+'ies'
 return w+'s'
@lru_cache(maxsize=100000)
def forms(w):
 if w in IRREG:return IRREG[w].split(',')
 y=w.endswith('y') and len(w)>1 and w[-2] not in 'aeiou'
 double=w in {'stop','drop','plan','rob','beg','drag','wrap','clap','rub','dip','nod','hop','grip','strip','slip','step','trip','stir','prefer','refer','permit','commit','admit','regret','occur','compel','repel','excel','travel','rebel','submit','omit','equip','fit','split','ban','pin','sin','trim','hum','dam','ram','trap','tap','pat','chat','spot','plot','rot','knit','wet','net','bet','pet','shred','shed','wed','hug','plug','tug','lug','dig','jog','log','flog'}
 past=w[:-1]+'ied' if y else w+'d' if w.endswith('e') else w+(w[-1] if double else '')+'ed'
 ing=w[:-2]+'ying' if w.endswith('ie') else w[:-1]+'ing' if w.endswith('e') and not w.endswith(('ee','ye','oe')) else w+(w[-1] if double else '')+'ing'
 return [past,past,ing,plural(w)]

def split_senses(s):
 # Split only outside parentheses, remove explanatory notes but keep original for inspection.
 parts=re.split(r'[,;](?![^()]*\))',s)
 return [re.sub(r'\s*\([^()]*\)','',p).strip() for p in parts if p.strip()]

def morph(w,kind):
 if kind in ('noun plural',):
  a=w.split();return ' '.join(a[:-1]+[plural(a[-1])]) if a and a[-1].isalpha() else w
 if kind in ('past','present','future','conditional','volitive','infinitive','active participle','passive participle'):
  if w.startswith('to '):w=w[3:]
  if w=='be able' and kind=='present':return 'can'
  if w=='be able' and kind=='past':return 'could'
  a=w.split();
  if not a or not a[0].isalpha():return w
  b=a[0];f=forms(b);tail=' '.join(a[1:]);head={'past':f[0],'present':b,'future':'will '+b,'conditional':'would '+b,'volitive':b,'infinitive':'to '+b,'active participle':f[2],'passive participle':f[1]}[kind]
  return head+(' '+tail if tail else '')
 return w

class Engine:
 def __init__(self,lex,manual):self.lex=lex;self.manual=manual
 @lru_cache(maxsize=100000)
 def candidates(self,raw):
  w=raw.strip(PUNCT); low=w.lower()
  if not w:return [('—','punctuation','')]
  if w[0].isupper():
   for name in (w,w[:-1] if w.endswith('n') else w):
    if name in NAMES:return [(NAMES[name],'proper name draft','')]
    if name in self.manual and name!=name.lower() and name.lower() not in self.manual:return [(self.manual[name],'proper name draft','')]
  if low=='je':return [('general preposition','particle','')]
  if low=='ĉu':return [('whether / question marker','question particle','')]
  if low=='ĉi':return [('near demonstrative','particle','')]
  if low in {'si','sin'}:return [('oneself','reflexive pronoun','')]
  if (w in self.manual or low in self.manual) and low not in {'ĉu','ĉi','si','sin'}:
   return [(self.manual.get(w,self.manual.get(low)),'fixed draft mapping','')]
  # Preserve names and known dictionary headwords. Prefer grammatical base for verbs.
  keys=[]
  if re.fullmatch(r'[a-zĉĝĥĵŝŭ]+',low):
   for ext,kind in [('is','past'),('as','present'),('os','future'),('us','conditional'),('u','volitive')]:
    if low.endswith(ext):keys.append((low[:-len(ext)]+'i',kind))
   for ext,kind in [('ojn','noun plural'),('oj','noun plural'),('ajn','adjective plural'),('aj','adjective plural'),('on','noun object'),('an','adjective object')]:
    if low.endswith(ext):keys.append((low[:-len(ext)]+ext[0],kind))
  # Participles with known bases are preferred to unrelated lexicalized senses.
  m=re.fullmatch(r'(.+?)(ant|int|ont|at|it|ot)(a|aj|an|ajn|e)',low)
  if m:
   root,part,end=m.groups()
   if part in ('at','it','ot'):keys.append((root+'i','passive participle'))
   else:keys.append((root+'i','active participle'))
  keys.append((low,'dictionary form'));keys.append((w,'dictionary form'))
  # Inflected forms are only accepted if the base exists. Prefer exact curated senses.
  for k,kind in keys:
   defs=([CURATED[k]] if k in CURATED else self.lex.get(k,[]))
   if not defs:continue
   # Do not misparse proper names or independent dictionary words as verbs.
   if kind in ('past','present','future','conditional','volitive','active participle','passive participle') and (w[0].isupper() and w in self.lex and w!=low or low in self.lex and not any(d.startswith('to ') for d in defs)):continue
   full=' / '.join(defs); original=' / '.join(self.lex.get(k,[])); full=('Adapted senses: '+full+' · ESPDIC ('+k+'): '+original if k in CURATED and original else ('Adapted senses ('+k+'): '+full if k in CURATED else 'ESPDIC ('+k+'): '+full)); ss=[]
   for d in defs:
    for s in split_senses(d):
     if not s or len(s)>75 or s.startswith('['):continue
     g=morph(s,kind) if s!='can' or kind not in ('past','present','future','conditional','volitive') else {'past':'could','present':'can','future':'will be able','conditional':'could','volitive':'be able'}[kind]
     if kind=='noun plural' and s=='water':g='waters'
     if kind=='noun plural' and s=='Jew':g='Jews'
     if kind in ('active participle','passive participle') and m:
      part=m.group(2)
      if part=='ont':g='about to '+s.removeprefix('to ')
      elif part=='int':g='having '+morph(s,'passive participle')
      elif part=='at':g='being '+g
      elif part=='ot':g='to be '+g
     if g and g not in [a[0] for a in ss]:ss.append((g,kind,full))
   if ss:return ss
  # Derive transparent participles from an attested infinitive only.
  m=re.fullmatch(r'(.+?)(ant|int|ont|at|it|ot)(a|aj|an|ajn|e)',low)
  if m:
   root,part,end=m.groups();defs=self.lex.get(root+'i',[])
   if defs:
    kind='active participle' if part in ('ant','int','ont') else 'passive participle'
    return [(morph(s,kind),kind+' ('+part+')',' / '.join(defs)) for d in defs for s in split_senses(d) if s and len(s)<60]
  return []
 @lru_cache(maxsize=100000)
 def choose(self,raw):
  """A stable lexical gloss. No verse text or ASV enters this API."""
  w=raw.strip(PUNCT); low=w.lower()
  if re.fullmatch(r'(mi|vi|li|ŝi|ĝi|ni|ili|si)a(jn|j|n)',low):
   base=re.sub(r'(jn|j|n)$','',low)
   return (self.manual.get(base,'one’s own'),'Draft · possessive adjective · '+base)
  cand=self.candidates(raw)
  if not cand:return ('—','Unresolved · no dictionary or safe grammatical match')
  # Preserve dictionary order (or explicitly curated general vocabulary order).
  # Never treat multiple legitimate senses as an error or force one via English Scripture.
  unique=list(dict.fromkeys(g for g,k,f in cand))
  short=[g for g in unique if len(g)<=32] or unique
  shown=[]
  for g in short:
   if len(shown)==3:break
   if shown and len(' / '.join(shown+[g]))>48:continue
   shown.append(g)
  g,k,full=cand[0]
  if not full:
   original=' / '.join(self.lex.get(w,[]) or self.lex.get(low,[]))
   if original:full='ESPDIC ('+w+'): '+original
  status='Multiple senses' if len(unique)>1 or ' / ' in g else 'Draft'
  return (' / '.join(shown),status+' · '+k+(' · '+full if full else '')+(' · Form glosses: '+' / '.join(unique) if len(unique)>1 else ''))
