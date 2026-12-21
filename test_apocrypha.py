"""Check the Apocrypha data in the built website and, with Chromium, how the reader shows it.

Run after build.py. Set CHROMIUM to a Chromium or Chrome binary for the browser part;
without Playwright the browser part is skipped.
"""
import json, os, re, zipfile
from pathlib import Path
import apocrypha
P=Path(__file__).resolve().parent
with zipfile.ZipFile(P/'Biblio-By-Verse.zip') as z:
    html=z.read('Interactive.html').decode()
    d=json.JSONDecoder().raw_decode(html.split('const DATA=',1)[1])[0]
    eo,en=apocrypha.read(*apocrypha.EO),apocrypha.read(*apocrypha.KJV)
    ap=[v for v in d['verses'] if v.get('ap')]
    # The 66 books come first and keep their order; the Apocrypha follows Revelation.
    assert len(d['verses'])==31102+5720 and d['verses'][31101]['ref']=='REV 22:21' and d['verses'][31102]['ref']=='1ES 1:1'
    assert list(d['names'])[66:]==list(apocrypha.BOOKS) and len(d['names'])==80
    assert [v['ref'] for v in ap]==list(en)
    for v in ap:
        assert v['kjv']==en[v['ref']] and 'web' not in v and 'asv' not in v
        assert len(v['text'].split())==len(v['g'])
        if v['ref'] in apocrypha.GAPS:assert v['text']=='—' and d['entries'][v['g'][0]][0]=='not in the Esperanto source'
        else:assert v['text']==eo[v['ref']]
    text=' '.join(eo.values())
    assert not re.search(r'[cghjsu]x',text,re.I) and not re.search('[çûÿ\u0327ДЕ]',text)
    assert eo['4ES 1:38']=='Kaj nun, frato, jen kia gloro; kaj vidu la popolon, kiu venas de la oriento;'
    assert eo['SIR 1:1']=='Ĉiu saĝo venas de la Eternulo, kaj estas kun Li por ĉiam.'
    assert eo['PRM 1:15'].endswith('por ĉiam kaj eterne. Amen.')
    glossed=sum(d['entries'][j][0] not in ('','—') for v in ap for j in v['g'])/sum(len(v['g']) for v in ap)
    assert glossed>.97,glossed
    page=z.read('chapters/TOB-1.html').decode()
    assert 'English · King James Version (1769)' in page and 'The book of the words of Tobit' in page and 'esperanto-the-apocrypha' in page
    assert 'chapters/ESG-10.html' in z.read('Chapters.html').decode() and '<h2>Apocrypha</h2>' in z.read('Chapters.html').decode()
print(f'PASS Apocrypha data: {len(ap)} references, {glossed:.1%} of words glossed')

try:from playwright.sync_api import sync_playwright
except ImportError:raise SystemExit('Skipped the browser check: Playwright is not installed')
with sync_playwright() as p:
    b=p.chromium.launch(executable_path=os.getenv('CHROMIUM') or None,args=['--no-sandbox'])
    page=b.new_page();errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.route(re.compile(r'^https?://'),lambda r:r.abort())
    page.goto((P/'index.html').resolve().as_uri(),wait_until='load')
    page.locator('#apocryphaBooks button').first.wait_for()
    assert page.locator('#apocryphaBooks button').count()==14
    assert page.locator('#oldBooks button').count()==39 and page.locator('#newBooks button').count()==27
    page.locator('#apocryphaBooks button',has_text='Rest of Esther').click()
    page.locator('#interlinear .unit').first.wait_for()
    assert page.locator('#interlinear .unit').first.get_attribute('data-ref')=='ESG 10:4'
    assert 'Then Mardocheus said' in page.locator('#interlinear .unit .asv').first.inner_text()
    for t in ('web','asv','kjv'):
        page.evaluate("t=>{$('translation').value=t;$('translation').dispatchEvent(new Event('change'));render()}",t)
        assert 'Then Mardocheus said' in page.locator('#interlinear .unit .asv').first.inner_text(),t
        assert page.locator('#edition').inner_text()=='King James Version (1769) · Apocrypha'
    page.evaluate("openChapter('PRM 1')")
    gap=page.locator('#interlinear .unit[data-ref="PRM 1:6"]')
    assert 'merciful promise is unmeasurable' in gap.inner_text() and 'not in the Esperanto source' in gap.inner_text()
    page.evaluate("openChapter('JOH 3')")
    page.evaluate("$('translation').value='web';$('translation').dispatchEvent(new Event('change'));render()")
    assert page.locator('#edition').inner_text()=='World English Bible (US)'
    assert not errors,errors
    b.close()
print('PASS Apocrypha in the reader: home section, Rest of Esther from chapter 10, KJV under every translation, source gap')
