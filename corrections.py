"""Local lexical corrections. Keep explicit forms separate from noun families."""
import csv
from pathlib import Path

def load(path):
    entries={}
    with path.open(encoding='utf-8-sig',newline='') as f:
        rows=csv.DictReader(f,strict=True)
        if rows.fieldnames!=['word','meaning','explanation','plural']:
            raise ValueError('Unexpected corrections header')
        for row in rows:
            if None in row or None in row.values():
                raise ValueError(f'Malformed correction on row {rows.line_num}')
            word,meaning,note,plural=(s.strip() for s in row.values())
            word=word.casefold()
            if not word.isalpha() or not meaning or not note or (plural and not word.endswith('o')):
                raise ValueError(f'Invalid correction for {word}')
            forms={'':meaning}
            if plural:
                forms.update(n=meaning,j=plural,jn=plural)
            for ending,g in forms.items():
                key=word+ending
                if key in entries:raise ValueError(f'Duplicate correction for {key}')
                detail=note
                if 'j' in ending:detail+=' The -j marks the plural.'
                if ending.endswith('n'):detail+=' The -n marks the accusative.'
                entries[key]=(g,detail)
    return entries

CUSTOM=load(Path(__file__).parent/'inputs'/'corrections.csv')
