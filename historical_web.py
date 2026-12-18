"""Read the public-domain historical WEB preserved in Gutenberg #8294."""
import gzip, hashlib, re
from pathlib import Path
from web_layer import MOVED
ROOT = Path(__file__).resolve().parent
URL = 'https://www.gutenberg.org/cache/epub/8294/pg8294.txt'
BOOKS = 'GEN EXO LEV NUM DEU JOS JDG RUT 1SA 2SA 1KI 2KI 1CH 2CH EZR NEH EST JOB PSA PRO ECC SOL ISA JER LAM EZE DAN HOS JOE AMO OBA JON MIC NAH HAB ZEP HAG ZEC MAL MAT MAR LUK JOH ACT ROM 1CO 2CO GAL EPH PHI COL 1TH 2TH 1TI 2TI TIT PHM HEB JAM 1PE 2PE 1JO 2JO 3JO JUD REV'.split()
SHA = 'abf7c2da851fc68e770a5f88d3dcea650115c0daa0f0a56f54418d282d4afe7d'

def parse_text(raw):
    text = raw.decode('utf-8-sig')
    text = text.split('*** START OF THE PROJECT GUTENBERG EBOOK', 1)[1].split('*** END OF THE PROJECT GUTENBERG EBOOK', 1)[0]
    # Editorial footnotes are enclosed in braces, including multiline notes.
    text = re.sub(r'\{[^{}]*\}', '', text)
    out = {}
    book = None
    ref = None
    for line in text.splitlines():
        heading = re.fullmatch(r'Book (\d\d) .+', line.strip())
        if heading:
            book = BOOKS[int(heading[1])-1]
            ref = None
            continue
        m = re.match(r'^(\d{3}):(\d{3})\s*(.*)$', line)
        if m and book:
            ref = f'{book} {int(m[1])}:{int(m[2])}'
            if ref in out:
                raise ValueError(f'Duplicate historical reference: {ref}')
            out[ref] = m[3]
        elif ref and line.strip():
            out[ref] += ' ' + line.strip()
    # The source groups the doxology with Romans 14:23, but marks each verse.
    s = out['ROM 14:23']
    chunks = re.split(r'\(14:2[456]\)\s*', s)
    if len(chunks) != 4:
        raise ValueError('Unexpected historical Romans doxology')
    for v,t in zip(range(23,27),chunks):
        out[f'ROM 14:{v}'] = t
    return {r:' '.join(t.split()) for r,t in out.items()}

def parse():
    raw = gzip.decompress(b''.join(p.read_bytes() for p in sorted((ROOT/'data').glob('historic-web.txt.gz.part*'))))
    if hashlib.sha256(raw).hexdigest() != SHA:
        raise ValueError('Historical WEB snapshot checksum mismatch')
    return parse_text(raw)

def attach(data):
    historical = parse()
    for verse in data['verses']:
        ref = verse['ref']
        source = MOVED.get(ref, ref)
        verse['historic'] = historical.get(source, '')
        if ref != source:
            verse['historicRef'] = source
