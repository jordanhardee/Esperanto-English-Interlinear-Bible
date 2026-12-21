"""Add the Apocrypha: the 2023 Esperanto translation with the KJV Apocrypha as its English.

The two pinned snapshots are made by extract_apocrypha.py. Apocrypha verses come after
Revelation in the data, so the 66 books keep their positions (the audio file numbers and
the Old/New Testament split depend on them). They carry `ap: 1` and only a `kjv` English
text; the reader shows that text whichever translation is selected.
"""
import gzip, hashlib, json, re
from gloss_engine import PUNCT
from collections import Counter, OrderedDict
from pathlib import Path
P=Path(__file__).resolve().parent
BOOKS=OrderedDict([('1ES','1 Esdras'),('4ES','2 Esdras'),('TOB','Tobit'),('JDT','Judith'),
 ('ESG','Rest of Esther'),('WIS','Wisdom of Solomon'),('SIR','Sirach'),('BAR','Baruch'),
 ('PRA','Song of the Three Children'),('SUS','Susanna'),('BEL','Bel and the Dragon'),
 ('PRM','Prayer of Manasses'),('1MA','1 Maccabees'),('2MA','2 Maccabees')])
EO=('apocrypha_epo_vpl.txt.gz','be06e096438f530ee57a6ffcefeca077e88e8fb15c309c2a2cdb6f5725e6993b')
KJV=('apocrypha_kjv_vpl.txt.gz','08b272ce5433da45310c3c4a0ed4aa3c65b1d84d0d4cd848231089fffbfa9591')
# Verses that the Esperanto book leaves out. Sirach 44:23 is folded into 44:22.
GAPS={'SIR 44:23','PRM 1:6'}
GAP_WORD='—'
GAP_ENTRY=('not in the Esperanto source','Source gap · The 2023 Esperanto Apocrypha has no text for this verse. The King James Version is shown below.')
SOURCE='https://archive.org/details/esperanto-the-apocrypha'

def read(name,sha):
    raw=gzip.decompress((P/'data'/name).read_bytes())
    if hashlib.sha256(raw).hexdigest()!=sha:raise ValueError(f'Unexpected {name} checksum')
    rows=OrderedDict()
    for line in raw.decode('utf-8').splitlines():
        book,num,text=line.split(' ',2)
        ref=book+' '+num
        assert ref not in rows and text and '�' not in text
        rows[ref]=text
    return rows

def extend(data,dual,ids,entries,pick):
    """Append the Apocrypha to data, glossing each Esperanto word like the 66 books."""
    eo,en=read(*EO),read(*KJV)
    assert set(en)-set(eo)==GAPS and set(eo)<=set(en)
    assert [r.split(' ')[0] for r in en]==sorted((r.split(' ')[0] for r in en),key=list(BOOKS).index)
    assert not set(BOOKS)&set(data['names'])
    data['names'].update(BOOKS)
    stats=Counter()
    for ref,english in en.items():
        if ref in GAPS:
            if GAP_ENTRY not in ids:ids[GAP_ENTRY]=len(entries);entries.append(GAP_ENTRY)
            data['verses'].append(dict(ref=ref,text=GAP_WORD,kjv=english,g=[ids[GAP_ENTRY]],ap=1))
            stats['gaps']+=1
            continue
        text=eo[ref];token_ids=[]
        names=set(re.findall(r"[A-Z][a-z]+",english))
        for w in text.split():
            entry=dual.choose(w,ref)
            # A name the dictionaries lack but the KJV verse spells the same way glosses as itself.
            name=w.strip(PUNCT)
            if entry[0] in ('','—') and name[:1].isupper() and name in names:
                entry=(name,'Name · spelled the same in the King James Version of this verse')
                stats['names']+=1
            if entry not in ids:ids[entry]=len(entries);entries.append(entry)
            token_ids.append(ids[entry])
        v=dict(ref=ref,text=text,kjv=english,g=token_ids,ap=1)
        # Short readings use the same rules as the 66 books, with the KJV as the English clue.
        words=[w.strip(PUNCT).lower() for w in text.split()]
        freq=Counter(words);clue=Counter(re.findall('[a-z]+',english.lower()))
        hints={}
        for i,j in enumerate(token_ids):
            g=entries[j][0]
            if ' / ' in g and (result:=pick(ref,words,i,g,clue,freq)):hints[str(i)]=result[0]
        if hints:v['short']=hints
        data['verses'].append(v)
        stats['verses']+=1;stats['words']+=len(token_ids)
        stats['unglossed']+=sum(entries[j][0] in ('','—') for j in token_ids)
    (P/'apocrypha-audit.json').write_text(json.dumps(dict(source=SOURCE,english='https://ebible.org/Scriptures/eng-kjv_vpl.zip',
        snapshots={EO[0]:EO[1],KJV[0]:KJV[1]},books=len(BOOKS),chapters=len({r.split(':')[0] for r in en}),
        references=len(en),missing_in_esperanto=sorted(GAPS),**stats),indent=2))
    return stats
