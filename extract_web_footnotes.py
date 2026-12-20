"""Extract only published WEBP regular (USFX f) notes; never synthesize text.

Use matching current USFX and VPL ZIPs from eBible.org. Compare note-bearing
verses against the repository's pinned VPL, refusing notes on changed verses.
The output is a reviewed snapshot; ordinary builds need no network access.
"""
import argparse
import hashlib
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from pathlib import Path

URL = 'https://ebible.org/Scriptures/engwebp_usfx.zip'
VPL_URL = 'https://ebible.org/Scriptures/engwebp_vpl.zip'
BOOKS = "GEN EXO LEV NUM DEU JOS JDG RUT 1SA 2SA 1KI 2KI 1CH 2CH EZR NEH EST JOB PSA PRO ECC SOL ISA JER LAM EZE DAN HOS JOE AMO OBA JON MIC NAH HAB ZEP HAG ZEC MAL MAT MAR LUK JOH ACT ROM 1CO 2CO GAL EPH PHI COL 1TH 2TH 1TI 2TI TIT PHM HEB JAM 1PE 2PE 1JO 2JO 3JO JUD REV".split()
CODES = dict(SNG='SOL', EZK='EZE', JOL='JOE', NAM='NAH', MRK='MAR', JHN='JOH', PHP='PHI',
             JAS='JAM', **{'1JN':'1JO','2JN':'2JO','3JN':'3JO'})
# WEBP doxology is in chapter 14; Biblio maps it to Esperanto chapter 16.
DISPLAY = {f'ROM 14:{i-1}':f'ROM 16:{i}' for i in range(25,28)}
def sha(raw): return hashlib.sha256(raw).hexdigest()
def parse_vpl(raw):
    result={}
    for line in raw.decode('utf-8-sig').splitlines():
        book,number,value=line.split(' ',2)
        ref=f'{book} {number}'
        if ref in result: raise ValueError(f'Duplicate verse: {ref}')
        result[ref]=value
    return result

def note_text(note):
    # fr is the source reference, not printed note prose. All other
    # published fields (including embedded scripture references) are text.
    pieces=[note.text or '']
    for field in note:
        if field.tag!='fr':
            pieces.extend(field.itertext())
        pieces.append(field.tail or '')
    return re.sub(r'\s+',' ',''.join(pieces)).strip()

def extract(usfx_zip, vpl_zip, pinned):
    with zipfile.ZipFile(usfx_zip) as archive:
        xml=archive.read('engwebp_usfx.xml')
    with zipfile.ZipFile(vpl_zip) as archive:
        current_raw=archive.read('engwebp_vpl.txt')
    original_raw=Path(pinned).read_bytes()
    from web_layer import SHA
    if sha(original_raw)!=SHA:
        raise ValueError('The baseline is not Biblio\'s pinned WEBP snapshot.')
    original,current=parse_vpl(original_raw),parse_vpl(current_raw)
    if original.keys()!=current.keys():
        raise ValueError('Publisher verse references changed; review alignment.')
    differences={ref for ref in original if original[ref]!=current[ref]}
    notes=defaultdict(list)
    excluded_crossrefs=0
    books=set()
    root=ET.fromstring(xml)
    for book in root.findall('book'):
        code=CODES.get(book.get('id'),book.get('id'))
        if code not in BOOKS:
            continue # package also contains deuterocanonical books
        if code in books: raise ValueError(f'Duplicate book {code}')
        books.add(code)
        chapter=verse=None
        for item in book.iter():
            if item.tag=='c':
                chapter,verse=item.get('id'),None
            elif item.tag=='v':
                verse=item.get('id')
            elif item.tag=='ve':
                verse=None
            elif item.tag=='x':
                excluded_crossrefs+=1
            elif item.tag=='f':
                number=item.findtext('fr','').strip()
                if not re.fullmatch(r'\d+:\d+',number):
                    raise ValueError(f'Unexpected note reference: {code} {number}')
                source=f'{code} {number}'
                if number.endswith(':0'):
                    # VPL includes Psalm superscriptions in verse 1.
                    if code!='PSA' or verse is not None or number!=f'{chapter}:0':
                        raise ValueError(f'Unexpected chapter heading footnote {source}')
                    ref=f'{code} {chapter}:1'
                else:
                    if number!=f'{chapter}:{verse}':
                        raise ValueError(f'Note reference disagrees with its XML anchor: {source}')
                    ref=source
                if ref not in original or ref in differences:
                    raise ValueError(f'Unmatched or changed note-bearing verse: {ref}')
                text=note_text(item)
                # WEB's blank ROM 16:25 placeholder has its own published
                # note explaining the moved doxology. Keep it at Biblio 16:25.
                if ref=='ROM 16:25' and (original[ref] or not text.startswith('TR places Romans 14:24-26')):
                    raise ValueError('Unexpected note on the WEB doxology placeholder.')
                if not text or '�' in text:
                    raise ValueError(f'Empty or invalid note: {source}')
                notes[DISPLAY.get(ref,ref)].append({'sourceRef':source,'text':text})
    if books!=set(BOOKS):
        raise ValueError('Canonical book coverage incomplete.')
    count=sum(map(len,notes.values()))
    return {
        'version':1,'source':URL,'sourceVpl':VPL_URL,
        'usfxZipSha256':sha(Path(usfx_zip).read_bytes()),'usfxXmlSha256':sha(xml),
        'sourceVplSha256':sha(current_raw),'pinnedVplSha256':sha(original_raw),
        'sourceTextDifferences':sorted(differences),
        'footnoteCount':count,'verseCount':len(notes),
        'headingNoteCount':sum(n['sourceRef'].endswith(':0') for group in notes.values() for n in group),
        'excludedCrossReferences':excluded_crossrefs,'notes':dict(notes)
    }

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--usfx',type=Path,required=True)
    parser.add_argument('--vpl',type=Path,required=True)
    parser.add_argument('--pinned',type=Path,required=True)
    parser.add_argument('--output',type=Path,default=Path('web-footnotes.json'))
    args=parser.parse_args()
    data=extract(args.usfx,args.vpl,args.pinned)
    args.output.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print({k:v for k,v in data.items() if k!='notes'})
if __name__=='__main__':main()
