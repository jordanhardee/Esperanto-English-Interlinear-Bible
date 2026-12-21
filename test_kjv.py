"""Prove that the website carries every verse of the pinned KJV source, cleaned only of markup."""
import json,re,zipfile
from kjv_layer import parse,read_source
raw={}
for line in read_source().splitlines():
    book,num,text=line.split(' ',2);raw[book+' '+num]=text
source=parse()
with zipfile.ZipFile('Biblio-By-Verse.zip') as z:
    html=z.read('Interactive.html').decode()
    d=json.JSONDecoder().raw_decode(html.split('const DATA=',1)[1])[0]
    d['verses']=[v for v in d['verses'] if not v.get('ap')]  # the Apocrypha is checked by test_apocrypha.py
    assert [v['ref'] for v in d['verses']]==list(source) and len(source)==31102
    for v in d['verses']:
        assert v['kjv']==source[v['ref']] and not re.search(r'[\[\]¶]',v['kjv'])
        assert v['kjv'].split()==raw[v['ref']].replace('¶','').replace('[','').replace(']','').split()
    assert d['verses'][0]['kjv']=='In the beginning God created the heaven and the earth.'
    assert '<option value="kjv">King James Version (KJV)</option>' in html and 'id="editionPick"' in html
    for name in z.namelist():
        if name.startswith('chapters/'):assert 'begotten Son, that whosoever believeth in him' not in z.read(name).decode()
print('PASS full KJV source identity, markup removed, WEB stays default for the script-free pages')
