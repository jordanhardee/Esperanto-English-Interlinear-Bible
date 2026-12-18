"""Conservative fallback for absent forms only. Glosses remain lexical, without verse input."""
import re
from functools import lru_cache
from gloss_engine import PUNCT, plural, forms, NAMES
def table(s):
    return dict(pair.strip().split('=',1) for pair in s.strip().replace('\n','|').split('|') if pair.strip())

# A name ending in n must be checked intact before testing for a case ending.
names={**NAMES, **table("""
Ŝeol=Sheol|Jakob=Jacob|Sinaj=Sinai|Gibea=Gibeah|Gideon=Gideon|Eli=Eli|Amacja=Amaziah|Aŝer=Asher|Zebulun=Zebulun|Simeon=Simeon|Isaĥar=Issachar|Ĥamat=Hamath|Ŝimŝon=Samson|Miĥa=Micah|Aĥazja=Ahaziah|Jehojakim=Jehoiakim|Seir=Seir|Kaleb=Caleb|Ĥeŝbon=Heshbon|Benaja=Benaiah|Midjan=Midian|Jizreel=Jezreel|Urija=Uriah|Ĥilkija=Hilkiah|Cidon=Sidon|Beer-Ŝeba=Beersheba|Merari=Merari|Gibeon=Gibeon|Lot=Lot|Ebjatar=Abiathar|Lea=Leah|Uzija=Uzziah|Jeŝua=Jeshua|Filipo=Philip|Ŝeba=Sheba|Saul=Saul|Ĥananja=Hananiah|Judas=Judas / Jude|Gat=Gath|Jiftaĥ=Jephthah|Boaz=Boaz|Baaŝa=Baasha|Elam=Elam|Micpa=Mizpah|Kehat=Kohath|Gilgal=Gilgal|Abija=Abijah|Ceruja=Zeruiah|Ĥiram=Hiram
Ben-Hadad=Ben-hadad|Dario=Darius|Rebeka=Rebekah|Arnon=Arnon|Jotam=Jotham|Abiŝaj=Abishai|Amnon=Amnon|Adonija=Adonijah|Nebat=Nebat|Zerubabel=Zerubbabel|Koraĥ=Korah|Tamar=Tamar|Rama=Ramah|Aĥija=Ahijah|Ŝalum=Shallum|Meŝulam=Meshullam|Joram=Joram|Baruĥ=Baruch|Barnabas=Barnabas|Gerŝon=Gershon|Jabeŝ=Jabesh|Naomi=Naomi|Jehoram=Jehoram|Gedalja=Gedaliah|Joĥanan=Johanan|Maaseja=Maaseiah|Zeraĥ=Zerah|Maĥir=Machir|Karmel=Carmel|Nabal=Nabal|Ĥecron=Hezron|Eliab=Eliab|Pineĥas=Phinehas|Joel=Joel|Kiŝ=Kish|Aĥiŝ=Achish|Izebel=Jezebel|Ĥazael=Hazael|Nabot=Naboth|Aĥikam=Ahikam|Netanja=Nethaniah|Saŭlo=Saul|Gomora=Gomorrah|Naĥor=Nahor|Elkana=Elkanah|Nadab=Nadab|Itamar=Ithamar|Dan=Dan|Ekron=Ekron|Bet-Ŝemeŝ=Beth-shemesh|Aĥitofel=Ahithophel|Miĥaja=Micaiah|Jehoaĥaz=Jehoahaz|Kain=Cain|Ĥanoĥ=Enoch|Ŝem=Shem|Tarŝiŝ=Tarshish|Kadeŝ=Kadesh|Sukot=Succoth|Og=Og|Manoaĥ=Manoah|Maaĥa=Maacah|Obed-Edom=Obed-edom|Seraja=Seraiah|Tobija=Tobiah|Antioĥia=Antioch|Kanaan=Canaan
Saraj=Sarai|Ela=Elah|Perec=Perez|Ĥoreb=Horeb|Libna=Libnah|Ramot=Ramoth|Kirjat-Jearim=Kiriath-jearim|Laĥiŝ=Lachish|Miĥal=Michal|Aĥimeleĥ=Ahimelech|Abigail=Abigail|Omri=Omri|Jehoaŝ=Jehoash|Galileo=Galilee|Jedutun=Jeduthun|Naaman=Naaman|Uziel=Uzziel|Eliŝama=Elishama|Jefune=Jephunneh|Tirca=Tirzah|Aŝdod=Ashdod|Ner=Ner|Asahel=Asahel|Heman=Heman|Matanja=Mattaniah|Eljaŝib=Eliashib|Malkija=Malchijah|Goŝen=Goshen|Aminadab=Amminadab|Miĥael=Michael|Aroer=Aroer|Keila=Keilah|Ciba=Ziba|Atalja=Athaliah|Nebuzaradan=Nebuzaradan|Eden=Eden|Nineve=Nineveh|Eber=Eber|Teraĥ=Terah|Eliezer=Eliezer|Elifaz=Eliphaz|Timna=Timnah|Amram=Amram|Geba=Geba|Aĥimaac=Ahimaaz|Kareaĥ=Kareah|Amarja=Amariah|Jeĥiel=Jehiel|Ĥaran=Haran|Ĥamor=Hamor|Ĥur=Hur|Netanel=Nethanel|Zimri=Zimri|Ĥermon=Hermon|Debir=Debir|Ĥacor=Hazor|Hinom=Hinnom|Jafo=Joppa|Anatot=Anathoth|Barak=Barak|Ĥanan=Hanan|Aĥitub=Ahitub|Coba=Zobah|Ŝefatja=Shephatiah|Mefiboŝet=Mephibosheth|Remalja=Remaliah|Sanĥerib=Sennacherib|Amoc=Amoz|Ŝealtiel=Shealtiel|Jedaja=Jedaiah|Jeiel=Jeiel|Ĥaŝabja=Hashabiah|Paŝĥur=Pashhur|Cezarea=Caesarea|Lemeĥ=Lamech|Ĥet=Heth|Hagar=Hagar|Hadad=Hadad|Ŝeĥem=Shechem|Maĥli=Mahli|Ziĥri=Zichri|Naĥŝon=Nahshon|Mirjam=Miriam|Hor=Hor|Jair=Jair|Eglon=Eglon|Abraham=Abraham|Jozef=Joseph|Aaron=Aaron|Jehuda=Judah|David=David|Jerusalem=Jerusalem|Bet-El=Bethel|Amalek=Amalek|Anak=Anak|Ken=Ken|Rafa=Rapha
""")}
tribes=table("""Ĥet=Hittite|Jebus=Jebusite|Ruben=Reubenite|Jehuda=Judahite|Moab=Moabite|Edom=Edomite|Ĥiv=Hivite|Efraim=Ephraimite|Periz=Perizzite|Amalek=Amalekite|Midjan=Midianite|Dan=Danite|Koraĥ=Korahite|Kehat=Kohathite|Manase=Manassite|Simeon=Simeonite|Gerŝon=Gershonite|Zebulun=Zebulunite|Ken=Kenite|Naftali=Naphtalite|Aŝer=Asherite|Iŝmael=Ishmaelite|Merari=Merarite|Girgaŝ=Girgashite|Ĥor=Horite|Gad=Gadite|Jichar=Izharite""")
# Stem dictionaries specify meanings; grammatical endings are handled separately.
verbs=table("""
serv=serve|plenum=fulfill|manĝ=eat|leviĝ=rise|juĝ=judge|glor=praise|konsekr=consecrate|ofer=offer|mortig=kill|trumpet=sound the trumpet|rikolt=harvest|instru=teach|pek=sin|pun=punish|send=send|fast=fast|frap=strike|aper=appear|elir=go out|star=stand|pardon=forgive|verŝ=pour|enir=enter|kri=cry out|aranĝ=arrange|stariĝ=stand up|purig=cleanse|eksterm=destroy|pren=take|liver=deliver|venig=bring|sku=shake|turn=turn|kolekt=gather|sieĝ=besiege|sav=save|vok=call|ribel=rebel|loĝ=dwell|vend=sell|port=carry|foriĝ=depart|lev=lift|trink=drink|alproksimiĝ=approach|nutr=feed|obe=obey|glorkant=sing praises|gut=drip|malhonor=dishonor|propet=intercede|reven=return|mov=move|preĝ=pray|ruinig=ruin|adorkliniĝ=bow down|sekv=follow|malben=curse|ven=come|forkur=flee|insult=insult|disput=argue|salt=jump|klin=bend|ricev=receive|ĝem=groan|ripoz=rest|fid=trust|kis=kiss|kunven=assemble|milit=wage war|lav=wash|kovr=cover|sanktig=sanctify
kred=believe|profet=prophesy|rajd=ride|vojir=travel|murmur=murmur|flu=flow|son=sound|tim=fear|kur=run|parol=speak|kant=sing|plor=weep|rid=laugh|rigard=look|leg=read|skrib=write|aŭd=hear|vid=see|ĵet=throw|far=do|pens=think|sci=know|kon=know|don=give|pet=ask|ir=go|konduk=lead|fal=fall|batal=fight|rest=remain|dorm=sleep|peteg=plead|mok=mock|trem=shake|lud=play|sonĝ=dream|atend=wait|sopir=long|vag=wander|esper=hope|ridindig=ridicule|forkapt=take captive|elekt=choose|ben=bless|perd=lose|detru=destroy|kre=create|ĉirkaŭ=surround|perfid=betray|promes=promise|rab=seize|ekzamen=examine|taŭg=suit|labor=work|komenc=begin|fand=melt|elaĉet=redeem|plag=afflict|paŝt=tend|persekut=persecute|mensog=lie|imit=imitate|ŝtel=steal|viv=live|mort=die|nask=give birth|ĉes=cease|incens=burn incense|admon=admonish|brulig=burn|memor=remember|ordon=command|reg=rule|posed=possess|soif=thirst|ĝoj=rejoice
venkopren=capture|venkobat=defeat|esplorrigard=inspect|energi=act|malbonag=do evil|korfavor=show mercy to|elmontriĝ=be revealed|forturniĝ=turn away|alkolektiĝ=gather|forsaviĝ=escape|elmoviĝ=set out|transkonduk=lead across|alklin=incline|enĵet=throw in|ektim=take fright|elkreskig=bring forth|malsanktig=profane|pekig=cause to sin|estrig=appoint as leader|pluvig=cause to rain|ĉesiĝ=cease|incit=provoke|gloriĝ=be glorified|prem=press|sufer=suffer|frukt=bear fruit
""")
names.update(table("""Daniel=Daniel|Ĥebron=Hebron|Gilead=Gilead|Aŝkelon=Ashkelon|Sisera=Sisera|Rut=Ruth|Baana=Baanah|Reĥab=Rechab|Jonadab=Jonadab|Kidron=Kidron|Ĥuŝaj=Hushai|Eljakim=Eliakim|Bereĥja=Berechiah|Gog=Gog|Ornan=Ornan|Zebedeo=Zebedee|Betania=Bethany|Magdalena=Magdalene|Habel=Abel|Dedan=Dedan|Ŝelaĥ=Shelah|Milka=Milcah|Abimeleĥ=Abimelech|Isaak=Isaac|Efron=Ephron|Bilha=Bilhah|Kenaz=Kenaz|Rabŝake=Rabshakeh"""))
verbs.update(table("""fariĝ=become|malĉast=commit sexual immorality|ĝojkri=shout for joy|sinreg=control oneself|punfrap=strike in punishment|surmet=put on|sorĉ=practice sorcery|enkolekt=gather in|prirab=rob|aŭgur=practice divination|elport=carry out|fortig=strengthen|avert=warn|ĝemeg=groan deeply|enterig=bury|deturniĝ=turn aside|administr=administer|elsekiĝ=dry up|senkuraĝiĝ=lose heart|prikant=sing of|kurating=catch up with|konsterniĝ=become dismayed|hontiĝ=be put to shame|falpuŝiĝ=stumble|disfend=split|teks=weave|kolektiĝ=gather|apudstar=stand nearby|unuenask=bear first|ĉirkaŭtranĉ=circumcise|cirkumcid=circumcise|atend=wait|tromp=deceive|abomen=detest|malam=hate|help=help|malferm=open|parenc=be related"""))
nouns=table("""
ef=ephah|odor+aĵ=fragrance|sak+aĵ=sackcloth|favor+kor+aĵ=act of mercy/acts of mercy|mal+bon+ag+ul=evildoer|mok+at+aĵ=object of ridicule/objects of ridicule|sur+brust+aĵ=breastpiece|ĉef+kapitan=chief captain|ferm+o+plat=cover plate|ne+cirkumcid=uncircumcision|vizi+ist=seer|antaŭ+vid+ist=seer|fel+sak=skin bag|kompat+em+ec=compassion|hom+o+mult=crowd|venk+o+bat=victory|dom+o+mastr=householder|baz+aĵ=base|potenc+aĵ=mighty deed|kolomb+id=young pigeon|pur+iĝ=purification|konsekr+it+ec=consecrated state|palm+ornam=palm ornament|mort+int+in=dead woman/dead women|gras+aĵ=fat|rab+it+aĵ=plunder|fundament+aĵ=foundation|en+teks+it+aĵ=woven work|el+flu+ul=person with a discharge/people with a discharge|lum+aĵ=light|just+aĵ=righteous deed|vin+prem+ej=winepress|fil+in+urb=dependent town|milit+akir+aĵ=spoils of war/spoils of war|profet+id=member of a prophetic group/members of a prophetic group|loĝ+ant+in=female inhabitant|ne+cirkumcid+it=uncircumcised person/uncircumcised people|forkapt+it=captive|mal+kaŝ=revelation|vent+aĵ=vanity
""")
# Only licensed modifier/head pairs can combine. No arbitrary dictionary splits.
heads={
 'ofer':table('pac=peace|fajr=fire|pek=sin|kulp=guilt|buĉ=sacrificial|trink=drink|farun=flour|don=gift|dank=thank|brul=burnt|incens=incense|sang=blood'),
 'estr':table('milit=army commander|mil=commander of a thousand/commanders of a thousand|cent=centurion|region=governor|palac=palace official|urb=city ruler|trib=tribal chief|dom=head of a household/heads of households|gard=chief guard|labor=overseer|ŝip=ship captain|provinc=provincial governor|taĉment=unit commander|land=ruler|popol=leader|sinagog=synagogue ruler'),
 'ist':table('pordeg=gatekeeper|pord=doorkeeper|gard=guard|armilport=armor bearer|ĉeval=horseman|milit=soldier|muzik=musician|harp=harpist|lanc=spearman/spearmen|trumpet=trumpeter|ŝafpaŝt=shepherd|vinberkultiv=vine grower|ĉar=charioteer|skrib=scribe|leĝ=specialist in the law/specialists in the law'),
 'urb':table('ĉef=capital city|fortikaĵ=fortified city|rifuĝ=city of refuge/cities of refuge|reĝ=royal city'),
 'arb':table('oliv=olive tree|frukt=fruit tree|palm=palm tree|fig=fig tree|cedr=cedar tree|granat=pomegranate tree|sikomor=sycamore tree'),
 'trib':{'duon':'half-tribe'}}
adj=table("""akaci=of acacia|sabat=of the Sabbath|militkapabl=fit for war|propek=atoning|antilop=of an antelope|deksikl=worth ten shekels|asperg=for sprinkling|tribunal=judicial|aligent=foreign|transriver=across the river|malpacem=quarrelsome|fortik=strong|prav=in the right|pur=clean|simil=similar|sankt=holy|obstin=stubborn|prudent=wise|saĝ=wise|bon=good|alt=high|potenc=powerful|grand=great|fort=strong|just=righteous|virt=virtuous|akr=sharp|mult=many|riĉ=rich|pez=heavy|liber=free|feliĉ=happy|plen=full|fidel=faithful|ind=worthy|util=useful|taŭg=fit|klar=clear|grav=important|bel=beautiful|nov=new|kuraĝ=brave|malbon=evil|malvirt=wicked|malriĉ=poor|malfort=weak|malsaĝ=foolish|malakr=dull|senfort=weak|sentaŭg=unfit|senlum=dark|senhar=hairless|senkulp=innocent|senmakul=spotless|senĝoj=joyless|senfrukt=fruitless|senlim=boundless|senfin=endless|senĉes=unceasing|senesper=hopeless|senhelp=helpless|senleĝ=lawless|senhont=shameless|senkompat=merciless|senvalor=worthless|senutil=useless|senmort=immortal|sensenc=meaningless""")
times={'i':'infinitive','as':'present','is':'past','os':'future','us':'conditional','u':'command or wish'}
irregular={k:v.split() for k,v in table("""
lie=lied lied lying|sell=sold sold selling|bend=bent bent bending|ride=rode ridden riding|split=split split splitting|weave=wove woven weaving|control=controlled controlled controlling|drip=dripped dripped dripping|spin=spun spun spinning
""").items()}
def english(v,t):
    first,space,tail=v.partition(' ')
    past,pp,ing,_=forms(first)[:4] if first!="be" else ("was","been","being","is")
    if first in irregular:past,pp,ing=irregular[first]
    if first=='be':past='was / were'
    return {'is':past+space+tail,'pp':pp+space+tail,'ing':ing+space+tail,
            'os':'will '+v,'us':'would '+v,'as':v,'u':v,'i':'to '+v}[t]

def predicate(s):
    if s.endswith('ad') and not s.endswith('adad') and (base:=predicate(s[:-2])):
        v,parts,info=base
        return 'keep '+english(v,'ing'),parts+' + ad',info+' -ad- marks continued or repeated action.'
    if s in verbs:
        parts={'pekig':'pek + ig','malsanktig':'mal + sankt + ig','estrig':'estr + ig','ĉesiĝ':'ĉes + iĝ','elsekiĝ':'el + sek + iĝ','senkuraĝiĝ':'sen + kuraĝ + iĝ','elmoviĝ':'el + mov + iĝ','elkreskig':'el + kresk + ig'}.get(s,s)
        note=s+'i means “to '+verbs[s]+'”.'
        if parts.endswith(' + ig'):note+=' -ig- means to cause something to happen.'
        if parts.endswith(' + iĝ'):note+=' -iĝ- marks a change of state.'
        return verbs[s],parts,note
    for prefix,meaning in [('ek','begin to '),('re','')]:
        root=s[len(prefix):]
        if s.startswith(prefix) and root in verbs and (prefix=='ek' or root in ('don','pren','leg','konstru','venig','send','vid','far','starig','komenc','port','ricev','ir','aper','kresk')):
            return meaning+verbs[root]+(' again' if prefix=='re' else ''),prefix+' + '+root,prefix+'- marks '+('the start of an action.' if prefix=='ek' else 'repetition.')
    for ending,aux in [('iĝ','become'),('ig','make')]:
        if s.endswith(ending) and (a:=quality(s[:-2])):
            return aux+' '+a[0],a[1]+' + '+ending,a[2]+' -'+ending+'- means “'+aux+'”.'

def quality(s):
    if s.startswith('plej') and s[4:] in superlatives:
        return superlatives[s[4:]],'plej + '+s[4:],'plej marks the superlative.'
    if s.startswith(('mal','sen')) and s[3:] in opposites[s[:3]]:
        return opposites[s[:3]][s[3:]],s[:3]+' + '+s[3:],s[:3]+'- indicates '+('the opposite.' if s.startswith('mal') else 'absence.')
    if s in adj:
        for p,info in [('sen','without'),('mal','the opposite')]:
            if s.startswith(p):return adj[s],p+' + '+s[3:],p+'- means “'+info+'”.'
        return adj[s],s,s+'a means “'+adj[s]+'”.'
    for p,label in [('plej','most'),('ne','not')]:
        if s.startswith(p) and (base:=quality(s[len(p):])):
            return label+' '+base[0],p+' + '+base[1],p+'- means “'+label+'”. '+base[2]

def countable(val,many):
    single,_,multiple=val.partition('/')
    if not many:return single
    if multiple:return multiple
    left,space,right=single.rpartition(' ')
    return left+space+plural(right)

def nominal(s,pos,many):
    if pos=='o':
        for parts,val in noun_index.get(s,[]):
            meaning={'ef':'Ancient measure of dry volume','bat’':'Ancient liquid measure','kor’':'Ancient measure of volume','min’':'Ancient unit of weight or money','ferm + o + plat':'A cover or panel. On the ark, the mercy seat'}.get(parts,'Noun')
            return countable(val,many),parts,meaning,'lexical'
    if pos=='o':
        for suffix,(choices,usage) in suffixes.items():
            if s.endswith(suffix) and (stem:=s[:-len(suffix)]) in choices:
                return countable(choices[stem],many),stem+' + '+suffix,usage,'suffix'
    for head,mods in heads.items():
        if s.endswith(head) and (mod:=s[:-len(head)]) in mods:
            value=mods[mod]+(' offering' if head=='ofer' else '')
            gloss='relating to '+countable(value,False) if pos=='a' else countable(value,many)
            if head=='ist':
                note='-ist- indicates an occupation or regular activity'
                if mod=='pordeg':note='Pordego means “gate”. '+note
            else:
                word={'ofer':'offering','estr':'leader','urb':'city','arb':'tree','trib':'tribe'}[head]
                note=head+'o means “'+word+'”'
                if head=='ofer' and mod in ('pac','fajr','pek','kulp'):
                    note=mod+'o means “'+mods[mod]+'”. '+note
            return gloss,mod+' + '+head,note,'compound' 
    if pos=='a' and (a:=quality(s)):
        return *a,'adjective'
    if pos=='o' and s.endswith('ul') and (a:=quality(s[:-2])):
        return a[0]+(' people' if many else ' person'),a[1]+' + ul',a[2]+' -ul- describes a person with that quality','person'
    if pos=='o' and s.endswith('aĵ') and (a:=quality(s[:-2])):
        return a[0]+(' things' if many else ' thing'),a[1]+' + aĵ',a[2]+' -aĵ- describes a concrete thing','thing'
    if pos=='o' and s.endswith('ad') and not s.endswith('adad') and not many and (v:=predicate(s[:-2])):
        return english(v[0],'ing'),v[1]+' + ad',v[2]+' -ad- describes an ongoing or repeated action','action noun'
    for suff,meaning in [('ant','active, ongoing'),('int','active, completed'),('ont','active, prospective'),('at','passive, ongoing'),('it','passive, completed'),('ot','passive, prospective')]:
        if s.endswith(suff) and (v:=predicate(s[:-len(suff)])):
            verb,parts,note=v
            if verb.startswith(('be ','become ','make ','keep ')) and len(suff)==2:continue
            g={'ant':english(verb,'ing'),'int':'having '+english(verb,'pp'),'ont':'about to '+verb,'at':'being '+english(verb,'pp'),'it':english(verb,'pp'),'ot':'to be '+english(verb,'pp')}[suff]
            if pos=='o':g=('those ' if many else 'one ')+g
            return g,parts+' + '+suff,note+' -'+suff+'- forms a participle ('+meaning+')','participle'
    if pos=='a':
        m=re.fullmatch('(du|tri|kvar|kvin|ses|sep|ok|naŭ)dek-(unu|du|tri|kvar|kvin|ses|sep|ok|naŭ)',s)
        if m:
            digits='unu du tri kvar kvin ses sep ok naŭ'.split()
            return 'ten twenty thirty forty fifty sixty seventy eighty ninety'.split()[digits.index(m[1])]+'-'+'first second third fourth fifth sixth seventh eighth ninth'.split()[digits.index(m[2])],s,'Ordinal number','ordinal'

names.update(table('Ŝemida=Shemida|Lazar=Lazarus|Aŝtar=Ashtar|Jafet=Japheth|Milet=Miletus|Nazaret=Nazareth|Jeremia=Jeremiah|Milka=Milcah'))

tribes.update(table('Ĥanoĥ=Hanochite|Ĥamat=Hamathite|Ĥebron=Hebronite|Isaĥar=Issacharite'))
heads['ist'].update(table('rikolt=reaper|fand=metalworker|lignohak=woodcutter|ŝmiraĵ=perfumer|ĝarden=gardener|ŝtonhak=stonecutter|bov=cattle herder'))
heads['estr'].update(table('ĉar=chariot commander|vinist=chief cupbearer'))
heads['ofer']['sku']='wave'
nouns.update(table("""
batalkapabl+ul=person fit for battle/people fit for battle|sen+har+aĵ=bald patch|fidel+aĵ=act of faithfulness/acts of faithfulness|mal+humil+aĵ=arrogant remark|mal+prav+ul=person in the wrong/people in the wrong|ne+sankt+aĵ=unholy thing|buĉ=slaughter|maĉ+it+aĵ=chewed food|inspir+it+aĵ=inspired message|pruv+o+sign=sign of proof/signs of proof|konsekr+it+aĵ=consecrated thing|gard+o+part=watch|kamp+o+part=plot of land/plots of land|ĥiton=tunic|destin+it+aĵ=allotted portion|nask+int+in=mother|fel+aĵ=skin|flu+akv=running water|tribut+ul=tribute payer|embusk+ul=ambusher|krom+edz+in=concubine|man+larĝ=handbreadth|kap+lok=place for the head/places for the head|glob+aĵ=round object|fal+puŝ+iĝ=stumbling|sek+ter=dry land|pik+arbust=thornbush|mal+ĉast+aĵ=immoral act|lign+er+et=speck of wood/specks of wood|sur+ŝultr+aĵ=shoulder piece|man+streĉ=stretching out of the hand|abund+aĵ=abundance|ge+fil=child/children|anatem+it+aĵ=devoted thing|duon+distrikt=half-district|prav+ul=righteous person/righteous people|milit+kapabl+ul=person fit for war/people fit for war|sen+senc+ul=fool|min’=mina|kor’=cor|bat’=bath
"""))
adj.update(table('unuenaskit=firstborn|necirkumcidit=uncircumcised|serv=for service|bazangul=at the corner|migdalform=almond-shaped|lin=linen|eksedzig=of divorce|diotim=God-fearing|kord=stringed|mikskolor=multicolored|oniks=of onyx|prokulp=for guilt|batalkapabl=fit for battle|aĝ=aged|nud=naked|nobl=noble|sangavid=bloodthirsty|malsat=hungry|mensogem=deceitful|malĉast=unchaste|seninfan=childless'))
verbs.update(table('personfavor=show favoritism|sciig=inform|punvizit=punish|alnom=call|singratul=congratulate oneself|formoviĝ=move away|oferfar=offer a sacrifice|postkur=pursue|forsav=deliver|forrifuz=reject|ekskuiĝ=shake|trairig=lead through|pririgard=examine|praviĝ=be justified|pravig=justify|liberig=free|reir=go back'))
superlatives=table('bon=best|fort=strongest|alt=highest|grand=greatest|saĝ=wisest')
opposites={'mal':table('just=unjust|humil=proud|taŭg=unsuitable|prav=wrong|grand=small|pur=unclean|fidel=unfaithful|liber=captive|feliĉ=unhappy|ind=unworthy|util=harmful|bon=bad|laŭt=quiet|obe=disobedient|saĝ=foolish|fort=weak|virt=wicked|akr=dull|riĉ=poor|help=hindering'),
'sen':table('saĝ=foolish|prudent=imprudent|pek=sinless|infan=childless|akv=waterless|tim=fearless|frukt=fruitless|nom=nameless|mort=immortal|pov=powerless|danĝer=safe|arm=unarmed|pag=free of charge|vort=speechless|kuraĝ=discouraged|viv=lifeless|kompren=uncomprehending')}
suffixes={
 'ec':(table('unuenaskit=birthright|tolerem=patience|forkaptit=captivity|vidvin=widowhood|brulsek=dryness|reĝin=queenship|verem=truthfulness|bonfarem=benevolence|senpek=sinlessness|zorgem=carefulness|kolerem=irritability|nesincer=insincerity|hontind=shamefulness|obeem=obedience|nekredem=unbelief|fratamik=brotherly affection|ĉef=leadership|malliberigit=captivity'),'-ec- expresses a quality or state'),
 'ej':(table('komerc=marketplace|gard=guard post|virin=women’s quarters/women’s quarters|akv=watering place|deven=place of origin/places of origin|noktohalt=lodging place|nokthalt=lodging place|rest=staying place|olivarb=olive grove|insid=hiding place|akvoĉerp=watering place|izol=place of isolation/places of isolation|brulig=burning place|senakv=dry place'),'-ej- indicates a place'),
 'et':(table('mur=small wall|flor=little flower|dornarb=small thorn tree|sem=small seed|panpec=small piece of bread/small pieces of bread|kort=small courtyard|kalik=small cup|tub=small tube|filin=little daughter|bru=slight noise|taĉment=small detachment|garb=small sheaf/small sheaves'),'-et- indicates small size or degree'),
 'ar':(table('paŝtat=flock|kreit=creation|cirkumcidul=the circumcised/the circumcised|kverk=oak grove|forkaptit=group of captives/groups of captives|favorfar=acts of kindness/acts of kindness|estaĵ=collection of beings/collections of beings|pliaĝul=council of elders/councils of elders|necirkumcidul=the uncircumcised/the uncircumcised|popol=multitude|akrid=swarm of locusts/swarms of locusts'),'-ar- indicates a group')}
noun_index={}
for parts,val in nouns.items():
    noun_index.setdefault(parts.replace('+',''),[]).append((parts.replace('+',' + '),val))

@lru_cache(maxsize=50000)
def analyze(w):
    if not w or len(w)>80:return
    if w=='Babelon':return 'Babylon / Babel','Babel in the accusative case.','name'
    if w[0].isupper():
        for ending in ('','n','on'):
            base=w.removesuffix(ending)
            if (not ending or w.endswith(ending)) and base in names:
                return names[base],'Biblical name — '+base+('. Accusative form.' if ending else '.'),'name'

        if w=='Sela':return 'Selah / Sela','In the Psalms, usually a musical or liturgical marker of uncertain meaning. Also a place name.','name'
    m=re.fullmatch('(.+?)([oa])(j?n?)',w)
    if m:
        s,pos,tail=m.groups()
        many='j' in tail
        info=(' -j marks the plural.' if many else '')+(' -n marks the accusative.' if 'n' in tail else '')
        def result(g,parts,note,rule):
            return g,'Word parts — '+' + '.join([parts,pos,*tail])+'. '+note.rstrip('.')+'.'+info,rule
        if pos=='o' and s.endswith('id') and (base:=s[:-2]) in tribes.keys()|names.keys():
            g=countable(tribes[base],many and pos=='o') if base in tribes else ('descendants of ' if many else 'descendant of ')+names[base]
            return result(g,base+' + id','-id- marks descent or membership in a people','lineage')
        if pos=='o' and s.endswith('an') and (base:=s[:-2]) in names and base in ('Cidon','Jerusalem','Gibeon','Bet-El','Ekron','Babel','Ĥebron','Jizreel','Aŝdod','Gat','Gibea','Samari','Nineve'):
            return result(('inhabitants of ' if many else 'inhabitant of ')+names[base],base+' + an','-an- indicates membership or residence','inhabitant')
        if s=='Kanaan' and pos=='a':return result('of Canaan',s,'-a forms an adjective','name')
        if s=='Netin':return result(countable('temple servant',many),s,'Member of the Nethinim','lexical')
        if item:=nominal(s.lower(),pos,many):return result(*item)
    if w.lower() in ('milite','pluen','laŭmezure','ju'):
        return {'milite':'by war / militarily','pluen':'onward','laŭmezure':'in proportion','ju':'the … (in a comparison)'}[w.lower()],{'ju':'Used with des, as in “the more … the more …”.'}.get(w.lower(),'Adverbial form.'),'lexical'
    m=re.fullmatch('(.+?)(as|is|os|us|i|u)',w.lower())
    if m and (v:=predicate(m[1])):
        verb,parts,note=v
        return english(verb,m[2]),'Word parts — '+parts+' + '+m[2]+'. '+note.strip()+' -'+m[2]+' marks the '+times[m[2]]+'.','verb'
