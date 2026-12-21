"""Extract the Esperanto Apocrypha and the matching KJV Apocrypha into pinned VPL snapshots.

The Esperanto text is the born-digital PDF "Esperanto - The Apocrypha" (Free Gospel
Tracts, 2023), published with a Public Domain Mark at
https://archive.org/details/esperanto-the-apocrypha . It translates the KJV
Apocrypha and follows its chapter and verse numbering. The PDF has real embedded
text, so no OCR is involved; this script only reads its two columns in order,
splits chapters and verses, and repairs the PDF's spelling and encoding faults.

The English text is the KJV Apocrypha from eBible.org's eng-kjv VPL (public domain).

Usage (needs Poppler's pdftotext):
  python3 extract_apocrypha.py --pdf "Esperanto - The Apocrypha.pdf" --kjv eng-kjv_vpl.zip

It writes data/apocrypha_epo_vpl.txt.gz and data/apocrypha_kjv_vpl.txt.gz. The build
reads only those snapshots (see apocrypha.py); this script is for reproducing them.
"""
import argparse, gzip, hashlib, io, re, subprocess, zipfile
from collections import OrderedDict
from pathlib import Path
P=Path(__file__).resolve().parent
# SHA-256 of the archive.org PDF and of eBible.org's eng-kjv_vpl.zip as reviewed in December 2026.
PDF_SHA='712632f1c7e0a37452ceadaa4362829b39074d8215a62844ab6a7236af70d289'
KJV_ZIP_SHA='8db5f956138a848a811f4e62b8f30ab3ef71c8d136559f919ac9ec5346b1b441'
# Book order in the PDF (it prints titles as pictures, so they are not in the text).
PDF_BOOKS='1ES 4ES TOB JDT ESG WIS SIR BAR LJE PRA SUS BEL 1MA 2MA'.split()
# The Prayer of Manasses is one unnumbered paragraph on a single-column page.
# These are its verse openings, matched to the KJV's 15 verses. The PDF leaves out
# KJV verse 6 ("but thy merciful promise is unmeasurable and unsearchable").
MANASSEH_PAGE=112
MANASSEH_STARTS={1:'Ho Eternulo, la Plejpotenca',2:'kiu kreis la ĉielon',3:'kiu barigis la maron',
 4:'kiun ĉiuj homoj timas',5:'ĉar la majesto de',7:'ĉar Vi estas la Plejalta',8:'Vi do, ho Eternulo',
 9:'ĉar mi pekis pli ol',10:'Mi kliniĝis per',11:'Nun do mi klinas',12:'Mi pekis, ho Eternulo',
 13:'tial mi humile petas',14:'kaj en mi Vi montros',15:'Tial mi Vin gloros'}
# Word-level repairs for faults that the character rules below cannot decide.
WORDS={'arkianxelo':'arkianĝelo','siexas':'sieĝas','nutrЕќaДμojn':'nutraĵojn','kontraэ':'kontraŭ'}
X={'cx':'ĉ','gx':'ĝ','hx':'ĥ','jx':'ĵ','sx':'ŝ','ux':'ŭ','Cx':'Ĉ','CX':'Ĉ','Gx':'Ĝ','GX':'Ĝ','Hx':'Ĥ','HX':'Ĥ','Jx':'Ĵ','JX':'Ĵ','Sx':'Ŝ','SX':'Ŝ','Ux':'Ŭ','UX':'Ŭ'}
# The PDF's fonts map some accented letters to the wrong code points.
# A few words are UTF-8 read as Windows-1251 ("Д‰" for "ĉ"); the soft hyphen of "ŭ" was lost.
CHARS={'Д‰':'ĉ','Дќ':'ĝ','Дњ':'Ĝ','Е':'ŭ','ÿ':'ŝ','Ÿ':'Ŝ','ç':'ĉ','Ç':'Ĉ','û':'ŭ','Û':'Ŭ','î':'ĵ','Î':'Ĵ'}

def pdftext(pdf,page,x,w):
    return subprocess.run(['pdftotext','-f',str(page),'-l',str(page),'-x',str(x),'-y','0','-W',str(w),'-H','842',str(pdf),'-'],check=True,capture_output=True,text=True).stdout

def clean(text):
    for a,b in WORDS.items():text=text.replace(a,b)
    for a,b in CHARS.items():text=text.replace(a,b)
    text=re.sub(r"(?<=\w)'(?=\w)",'',text)  # a few verses mark word parts: "ofer'os" -> "oferos"
    # "ĝ" is printed as a loose cedilla beside the next letter: "re ̧o", "lo i̧ s".
    text=text.replace('ȩ ','ĝe').replace('ȩ','ĝe')
    text=re.sub(r' ?(\w?)\u0327 ?',lambda m:'ĝ'+m.group(1),text)
    text=re.sub(r'[CGHJSU]X|[CGHJSUcghjsu]x',lambda m:X[m.group()],text)  # the x-system: "cxar" -> "ĉar"
    text=re.sub(r'(?<=[:;,.!?])(?=[A-Za-zĈĜĤĴŜŬĉĝĥĵŝŭ])',' ',text)  # "diris:Kio" -> "diris: Kio"
    text=re.sub(r'([.;,:!?])(?:\s*[.;,])+(?=\s|$)',r'\1',text)          # "Izraelidoj; ," -> "Izraelidoj;"
    text=re.sub(r'\s+([.;,:!?])',r'\1',text)
    text=re.sub(r'\s+',' ',text).strip()
    assert not re.search(r'[^\x20-\x7eĉĝĥĵŝŭĈĜĤĴŜŬ’‘“”—–…«»]',text),text
    assert not re.search(r'[cghjsu]x',text,re.I),text
    return text

def esperanto(pdf):
    pages=int(re.search(r'Pages:\s+(\d+)',subprocess.run(['pdfinfo',str(pdf)],capture_output=True,text=True,check=True).stdout).group(1))
    lines=[]
    for page in range(1,pages+1):
        if page==MANASSEH_PAGE:continue
        lines+=pdftext(pdf,page,0,298).split('\n')+pdftext(pdf,page,298,297).split('\n')
    books=[];prev=99;cur=None
    for s in (l.replace('\f','').strip() for l in lines):
        m=re.fullmatch(r'ĈAPITRO (\d+)',s)
        if m:
            n=int(m.group(1))
            if n<=prev:books.append(OrderedDict())  # a new book starts when the chapter number drops
            prev=n;cur=[];books[-1][n]=cur;continue
        if cur is not None and s:cur.append(s)
    assert len(books)==len(PDF_BOOKS),len(books)
    return OrderedDict(zip(PDF_BOOKS,books))

def cut(text,start,end):
    """Remove text[start..end] (end included) and return (rest, removed)."""
    a=text.index(start);b=text.index(end,a)+len(end)
    return text[:a]+text[b:],text[a:b]

def repair_2esdras(ch):
    """The PDF's text layer has 2 Esdras 1:26-38 out of place, in two blocks that
    interrupt 2:39 and 3:29, and the end of 1:38 left behind after 1:25. Put them back."""
    at=ch[1].index(' kia gloro;')
    ch[1],end38=cut(ch[1],' kia gloro;','kiu venas de la oriento;')
    ch[2],first=cut(ch[2],'\n26 Kiam ajn vi vokos','kiel vento pajlos.')
    ch[3],second=cut(ch[3],'\n34 Kaj viaj filoj','38 Kaj nun, frato, jen')
    # "jen orelon," is what remains of 1:38 inside 3:29; "orelon" is not in the KJV verse.
    ch[3]=ch[3].replace('trideka jaro. orelon, tiel ke','trideka jaro, tiel ke',1)
    assert 'orelon' not in ch[3]
    ch[1]=ch[1][:at]+first+second+end38+ch[1][at:]

def split_verses(text,first,last):
    """Split a chapter at its verse numbers, preferring numbers that start a line."""
    pos=0;starts=[];missing=[]
    for v in range(first,last+1):
        line=re.compile(r'(?:^|\n)%d\s+'%v).search(text,pos)
        inline=re.compile(r'(?:^|\s)%d\s+(?=[^\d\s])'%v).search(text,pos)
        m=line if line and (not inline or line.start()-inline.start()<400) else inline
        if not m:missing.append(v);continue
        starts.append((v,m.start(),m.end()));pos=m.end()
    assert starts and not text[:starts[0][1]].strip(),text[:200]
    return {v:text[e:(starts[i+1][1] if i+1<len(starts) else len(text))] for i,(v,s,e) in enumerate(starts)},missing

def kjv(path):
    with zipfile.ZipFile(path) as z:raw=z.read('eng-kjv_vpl.txt').decode('utf-8-sig')
    out=OrderedDict()
    for line in raw.splitlines():
        book,num,text=line.split(' ',2)
        if book in ORDER:out[book+' '+num]=re.sub(r'\s+',' ',text.replace('¶','').replace('[','').replace(']','')).strip()
    # eBible lists 1 Esdras, Manasses and 2 Esdras last; use the 1611 order instead.
    return OrderedDict(sorted(out.items(),key=lambda kv:ORDER.index(kv[0].split(' ')[0])))

ORDER='1ES 4ES TOB JDT ESG WIS SIR BAR PRA SUS BEL PRM 1MA 2MA'.split()
def main():
    a=argparse.ArgumentParser();a.add_argument('--pdf',required=True);a.add_argument('--kjv',required=True);args=a.parse_args()
    for path,sha in ((args.pdf,PDF_SHA),(args.kjv,KJV_ZIP_SHA)):
        if hashlib.sha256(Path(path).read_bytes()).hexdigest()!=sha:raise SystemExit(f'{path} differs from the reviewed source')
    en=kjv(args.kjv)
    eo={}
    gaps=[]
    for code,chapters in esperanto(args.pdf).items():
        book='BAR' if code=='LJE' else code   # the KJV prints the Letter of Jeremiah as Baruch 6
        chapters={c:'\n'.join(ls) for c,ls in chapters.items()}
        if code=='4ES':repair_2esdras(chapters)
        for c,text in chapters.items():
            if code=='LJE':c=6
            refs=[r for r in en if r.startswith(f'{book} {c}:')]
            nums=[int(r.split(':')[1]) for r in refs]
            verses,missing=split_verses(text,nums[0],nums[-1])
            gaps+=[f'{book} {c}:{v}' for v in missing]
            for v,t in verses.items():eo[f'{book} {c}:{v}']=clean(t)
    page=clean(pdftext(args.pdf,MANASSEH_PAGE,0,595).replace('\n',' '))
    cuts=sorted((page.index(s),v) for v,s in MANASSEH_STARTS.items())
    for i,(at,v) in enumerate(cuts):
        eo[f'PRM 1:{v}']=page[at:cuts[i+1][0] if i+1<len(cuts) else len(page)].strip()
    gaps.append('PRM 1:6')
    # The PDF prints the translator's prologue to Sirach as part of 1:1. The KJV VPL has
    # no prologue verse to pair it with, so it is left out of the interlinear.
    prologue,verse=eo['SIR 1:1'].split('Ĉiu saĝo venas de la Eternulo',1)
    assert prologue.startswith('La Prologo de la Saĝo de Jesuo')
    eo['SIR 1:1']='Ĉiu saĝo venas de la Eternulo'+verse
    assert set(eo)|set(gaps)==set(en) and not set(eo)&set(gaps),(set(en)^(set(eo)|set(gaps)))
    assert all(eo.values())
    print('Esperanto verses',len(eo),'KJV verses',len(en),'missing in the Esperanto source',gaps)
    def write(name,rows):
        raw=''.join(f'{r} {t}\n' for r,t in rows).encode()
        (P/'data'/name).write_bytes(gzip.compress(raw,mtime=0))
        print(name,hashlib.sha256(raw).hexdigest())
    write('apocrypha_epo_vpl.txt.gz',[(r,eo[r]) for r in en if r in eo])
    write('apocrypha_kjv_vpl.txt.gz',en.items())
if __name__=='__main__':main()
