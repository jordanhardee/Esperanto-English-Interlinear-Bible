"""Verify direct site navigation, history, and non-destructive deployment."""
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path
from datetime import datetime
from deploy_about import (with_reader, same_footer, validate_ribbon, SITE_CSS, SITE_JS,
                          SIMPLE_CSS, SIMPLE_JS, TOOL_POSITION, CLEAR_HISTORY, RIBBON_NAME, GITHUB_URL,
                          sitebar, toolbar, BOOKMARK_CSS, BOOKMARK_JS, BOOKMARK_INIT, BOOKMARK_MENU,
                          BOOKMARK_MENU_OLD, BOOKMARK_BUTTON, BOOKMARK_RENDER, BOOKMARK_SHELF,
                          VERSE_BOOKMARK_JS, VERSE_BOOKMARK_INIT, VERSE_BOOKMARK_MENU, VERSE_BOOKMARK_SHELF,
                          START_NEW, START_OLD, START_CSS, CONTENT_NAV_CSS, CONTENT_PAGES, with_content_nav,
                          SHARED_HEADER_CSS, SHARED_HEADER_JS, SEARCH_HANDLER_NEW, SEARCH_HANDLER_OLD,
                          READ_HELPERS, READ_LAST_NEW, READ_LAST_OLD, READ_HASH_NEW, READ_HASH_OLD,
                          READ_INITIAL_NEW, READ_INITIAL_OLD, RETIRED_PAGES, CENTERED_HEADER_CSS,
                          TAGLINE_MARKUP,TAGLINE_MARKUP_OLD,TAGLINE_SETTINGS,TAGLINE_SETTINGS_OLD,
                          TAGLINE_HOME,TAGLINE_HOME_OLD, FRESH_HTML_FETCH, with_cache,
                          WEB_NOTES_FILE, WEB_NOTES_CSS, WEB_NOTES_JS, WEB_NOTE_RENDER,
                          WEB_NOTE_MODAL_OLD, WEB_NOTE_MODAL_NEW, WEB_NOTE_DIALOG_OLD, WEB_NOTE_DIALOG_NEW,
                          load_web_footnotes, with_static_footnotes)

ROOT = Path(__file__).resolve().parent
template = (ROOT / "reader.html").read_text()
about = (ROOT / "about.html").read_text()
assert with_reader(template) == template
assert same_footer(about,template) == about
for s in (template,*( (ROOT / page).read_text() for page in CONTENT_PAGES)):
    assert SIMPLE_CSS in s and CENTERED_HEADER_CSS in s and SHARED_HEADER_JS in s
    assert s.count('id="biblio-sitebar"') == 1
    assert s.count('id="biblio-saved-links"') == 1
    assert 'id="biblio-menu-toggle"' not in s
    assert 'id="biblio-about-nav"' not in s
    for page in CONTENT_PAGES: assert f'href="{page}"' in s
    for page in RETIRED_PAGES: assert f'href="{page}"' not in s
    assert 'id="biblio-read"' in s and 'class="biblio-search-icon"' in s
    header=re.search(r'<nav id="biblio-sitebar"[^>]*>.*?</nav>',s,re.S)[0]
    assert header.index('id="biblio-read"')<header.index('href="about.html"')<header.index('href="faq.html"')<header.index('id="library"')<header.index('id="find"')
    # The markup is literally identical except for the semantic active-page attribute.
    assert header.replace(' aria-current="page"','')==re.search(r'<nav id="biblio-sitebar"[^>]*>.*?</nav>',template,re.S)[0]

assert 'class="page about-page"' in about
assert '<figcaption id="audio-chart-title">Esperanto audio narration</figcaption>' in about
assert 'provisional' not in about.lower() and 'planned' not in about.lower()
for page,title in CONTENT_PAGES.items():
    content=(ROOT/page).read_text()
    assert with_content_nav(content,page)==content
    assert same_footer(content,template)==content
    if page!='about.html':
        assert '<h1>FAQ</h1>' in content and '<h2>What is Esperanto?</h2>' in content and '<h2>What is the Bible?</h2>' in content
        assert 'id="biblio-github-ribbon"' not in content
assert 'id="biblio-reader-tools"' not in about
assert 'id="biblio-github-ribbon"' not in template
assert f'href="{GITHUB_URL}"><img src="{RIBBON_NAME}"' in about
assert 'href="index.html?biblio-panel=search"' in about
for dest in ("verses","words","history"):
    assert f'href="index.html?biblio-panel={dest}"' in about

def chunk(tag,data):
    return struct.pack(">I",len(data))+tag+data+struct.pack(">I",zlib.crc32(tag+data))
png=(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',149,149,8,6,0,0,0))+
     chunk(b'IDAT',zlib.compress((b'\0'+b'\0'*149*4)*149))+chunk(b'IEND',b''))
assert validate_ribbon(png)==png

# Enough synthetic Scripture for the real reader and its daily reading.
names={"GEN":"Genesis","LUK":"Luke","JOH":"John"}
verses=[dict(ref=f"{b} 1:{i}",text="Testo",web="Test",asv="Test",g=[0])
        for b,n in [("GEN",5),("LUK",80),("JOH",51)] for i in range(1,n+1)]
verses[0].update(text="Komenco",web="Beginning",asv="Beginning")
data=json.dumps(dict(names=names,verses=verses,entries=[["test","noun"]]))
html=template.replace("__DATA__", data)
# Exercise deployment into a genuinely pre-footnote reader, then the older
# navigation/bookmark versions below.
pre_notes=re.sub(r'<script id="biblio-web-footnotes">.*?</script>','',html,count=1,flags=re.S)
pre_notes=(pre_notes.replace("\n"+WEB_NOTES_CSS,"").replace(WEB_NOTES_JS,"")
           .replace(WEB_NOTE_RENDER,"").replace(WEB_NOTE_MODAL_NEW,WEB_NOTE_MODAL_OLD)
           .replace(WEB_NOTE_DIALOG_NEW,WEB_NOTE_DIALOG_OLD))
assert with_reader(pre_notes)==html

# Simulate both the immediate prior version and a VPS that skipped it.
previous_header=(pre_notes.replace("\n"+CENTERED_HEADER_CSS,"\n"+CONTENT_NAV_CSS)
                 .replace(TAGLINE_MARKUP,TAGLINE_MARKUP_OLD).replace(TAGLINE_SETTINGS,TAGLINE_SETTINGS_OLD).replace(TAGLINE_HOME,TAGLINE_HOME_OLD)
                 .replace(SHARED_HEADER_JS,SIMPLE_JS).replace(SEARCH_HANDLER_NEW,SEARCH_HANDLER_OLD)
                 .replace(READ_HELPERS,"").replace(READ_LAST_NEW,READ_LAST_OLD)
                 .replace(READ_HASH_NEW,READ_HASH_OLD).replace(READ_INITIAL_NEW,READ_INITIAL_OLD))
assert with_reader(previous_header)==html
prior=(previous_header.replace("\n"+CONTENT_NAV_CSS,"").replace("\n"+START_CSS,"").replace(START_NEW,START_OLD)
       .replace(VERSE_BOOKMARK_JS,BOOKMARK_JS).replace(VERSE_BOOKMARK_INIT,BOOKMARK_INIT)
       .replace("marks:[],words:[]","marks:[],afterMarks:[],words:[]")
       .replace(VERSE_BOOKMARK_MENU,BOOKMARK_MENU).replace(VERSE_BOOKMARK_SHELF,BOOKMARK_SHELF)
       .replace('<button id="bookmark"></button>','<button id="bookmark"></button> '+BOOKMARK_BUTTON))
for page,title in list(CONTENT_PAGES.items())[1:]:
    prior=prior.replace(f'   <a class="biblio-nav-control" href="{page}">{title}</a>\n','')
assert with_reader(prior)==html
pre_bookmarks=(prior.replace("\n"+BOOKMARK_CSS,"").replace(BOOKMARK_JS,"")
               .replace(BOOKMARK_INIT,"").replace("marks:[],afterMarks:[],words:[]","marks:[],words:[]")
               .replace(BOOKMARK_MENU,BOOKMARK_MENU_OLD).replace(" "+BOOKMARK_BUTTON,"")
               .replace(BOOKMARK_RENDER,"unit.append(line,english);target.append(unit)")
               .replace(BOOKMARK_SHELF,'''function shelf(id){
 list.replaceChildren()
 for(const tab of ['marks','words','historyTab'])$(tab).setAttribute('aria-pressed',String(id===tab))
 const clear=$('clearHistory');clear.hidden=id!=='historyTab';clear.disabled=!db.recent.length
 if(id==='words')for(let t of db.words){if(groups.get(t.ref.split(':')[0])?.[+t.ref.split(':')[1]-1])result(t.ref,t.word+' · '+t.en,label(t.ref))}
 else for(let ref of id==='marks'?db.marks:db.recent.map(k=>k+':1')){
  const verse=groups.get(ref.split(':')[0])?.[+ref.split(':')[1]-1]
  if(verse)result(ref,label(ref),verse.text)
 }
 if(!list.children.length)list.textContent=id==='marks'?'Tap a verse number to bookmark it.':id==='words'?'Tap a word to save it here.':'No reading history.'
}
'''))
assert 'function bookmarkActions(' not in pre_bookmarks
assert with_reader(pre_bookmarks)==html
# Recreate the immediately preceding universal Menu design, with its ribbon and search toolbar.
old=re.sub(r'<nav id="biblio-sitebar"[^>]*>.*?</nav>\s*<nav id="biblio-reader-tools"[^>]*>.*?</nav>',
           lambda _:sitebar()+toolbar('<button id="find">Search</button><button id="library">Saved</button><button id="listen">Listen</button><button id="focus">Focus</button><button id="settingsButton">Aa</button>'),pre_bookmarks,count=1,flags=re.S)
old=old.replace(SIMPLE_CSS,SITE_CSS).replace(SIMPLE_JS,SITE_JS).replace(TOOL_POSITION,"").replace(CLEAR_HISTORY,"")
# This old HTML still contains modern shelf code; restore its previous handler and markup.
old=re.sub(r'function openSaved\(id=\'marks\'\)\{.*?\$\(\'find\'\)\.onclick=', 
           "for(let id of ['marks','words','historyTab'])$(id).onclick=()=>shelf(id)\n$('library').onclick=()=>{openPanel(false);shelf('marks')}\n$('find').onclick=",old,count=1,flags=re.S)
assert 'id="biblio-menu-toggle"' in old and 'id="biblio-github-ribbon"' in old

with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);site=root/"site";site.mkdir();deploy_dir=root/"deploy";deploy_dir.mkdir()
    for name in ("deploy_about.py",WEB_NOTES_FILE,*CONTENT_PAGES):
        shutil.copyfile(ROOT/name,deploy_dir/name)
    # Test reuse of the already-installed ribbon instead of a new download.
    (site/RIBBON_NAME).write_bytes(png)
    for name in ("index.html","Interactive.html"):
        (site/name).write_text(old)
        (site/name).chmod(0o644)
    (site/"sw.js").write_text((ROOT/"sw.js").read_text().replace("v30-word-and-daily-audio","v23-universal-navigation").replace("\x27faq.html\x27,","\x27faq.html\x27,\x27esperanto-101.html\x27,\x27bible-101.html\x27,"))
    for page in RETIRED_PAGES: (site/page).write_text("<h1>Retired</h1>")
    static=site/'chapters';static.mkdir()
    chapter=static/'HEB-2.html'
    untouched_chapter=static/'HEB-1.html'
    original_static='<style></style>'+''.join(f'<section><div lang=eo><sup>{i}</sup> Esperanto {i}</div><article><p>English {i}</p></article></section>' for i in range(1,19))
    chapter.write_text(original_static)
    # HEB 1 also has notes, so use a chapter with no notes for the unchanged check.
    notes=load_web_footnotes()
    no_note_chapter=next(f'PSA {i}' for i in range(1,151) if not any(ref.startswith(f'PSA {i}:') for ref in notes))
    untouched_chapter=static/(no_note_chapter.replace(' ','-')+'.html')
    untouched_chapter.write_text('Unrelated fixture page')
    (site/"audio-index.json").write_text('{"fixture":true}')
    (site/"recording.mp3").write_bytes(b"untouched")
    (site/"word-audio-index.json").write_text('{"fixture":true}')
    def snapshots():return {str(p.relative_to(site)):hashlib.sha256(p.read_bytes()).hexdigest() for p in site.rglob("*") if p.is_file()}
    def deploy(*args):return subprocess.check_output([sys.executable,str(deploy_dir/"deploy_about.py"),str(site),*args],text=True)
    before=snapshots()
    deploy("--check")
    assert snapshots()==before
    deploy()
    installed=snapshots()
    for name in ("recording.mp3","audio-index.json","word-audio-index.json",RIBBON_NAME):
        assert before[name]==installed[name]
    reader=(site/"index.html").read_text()
    assert 'id="biblio-web-footnotes"' in reader
    assert chapter.read_text()==with_static_footnotes(original_static,'HEB 2',notes)
    assert chapter.read_text().count('class="web-footnote"')==3
    assert 'TR adds “and set him over the works of your hands”' in chapter.read_text()
    assert untouched_chapter.read_text()=='Unrelated fixture page'

    assert data in reader and 'id="biblio-github-ribbon"' not in reader
    assert 'id="clearHistory"' in reader and "function openSaved(" in reader
    assert 'id="bookmarkAfter"' not in reader and BOOKMARK_RENDER in reader and VERSE_BOOKMARK_JS in reader
    assert START_NEW in reader and READ_HELPERS in reader and TAGLINE_MARKUP in reader and TAGLINE_SETTINGS in reader
    assert FRESH_HTML_FETCH in (site/'sw.js').read_text()
    for page in RETIRED_PAGES:
        assert not (site/page).exists() and page not in (site/"sw.js").read_text()
    for page in CONTENT_PAGES:
        assert (site/page).is_file()
        assert same_footer((site/page).read_text(),reader)==(site/page).read_text()
        assert "'"+page+"'" in (site/"sw.js").read_text()
    assert same_footer((site/"about.html").read_text(),reader)==(site/"about.html").read_text()
    assert (site/"Interactive.html").read_text()==reader
    assert (site/"index.html").stat().st_mode & 0o777==0o644
    deploy()
    assert snapshots()==installed
    print("PASS deployment migration, exact footer, ribbon reuse, idempotence, Scripture and audio preservation")
    if "--patch-only" in sys.argv:
        sys.exit(0)

    from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
    from functools import partial
    from threading import Thread
    from playwright.sync_api import sync_playwright,expect
    server=ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=site))
    Thread(target=server.serve_forever,daemon=True).start()
    url=f"http://127.0.0.1:{server.server_port}/index.html"
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or None,args=["--no-sandbox"])
            for width in (320,375,720,801,1024,1400):
                touch=width<=720
                context=browser.new_context(viewport={"width":width,"height":850},has_touch=touch,is_mobile=touch,service_workers="block")
                page=context.new_page();errors=[]
                page.on("pageerror",lambda err:errors.append(str(err)))
                page.clock.install(time=datetime(2026,12,19,12))
                page.goto(url)
                expect(page.locator("#resume")).to_have_text("Start reading")
                expect(page.locator("#biblio-tagline")).to_be_visible()
                expect(page.locator("#londona")).to_be_hidden()
                expect(page.locator("#edition")).to_be_hidden()
                page.locator("#biblio-read").click()
                expect(page.locator("#heading")).to_have_text("John 1")
                expect(page.locator("#biblio-tagline")).to_be_hidden()
                expect(page.locator("#londona")).to_be_visible()
                expect(page.locator("#edition")).to_be_visible()
                page.locator("#brand").click()
                expect(page.locator("#resume")).to_contain_text("Continue reading · John 1:1")
                page.evaluate("""localStorage.setItem('learn10',JSON.stringify({marks:['GEN 1:1'],words:[{word:'Komenco',en:'beginning',ref:'GEN 1:1'}],recent:['GEN 1']}))""")
                page.reload()
                saved=page.locator("#library");links=page.locator("#biblio-saved-links")
                def open_saved():
                    if touch:saved.tap()
                    else:saved.hover()
                    expect(links).to_be_visible()
                def close_panel():page.locator("#panel form button").click()
                expect(page.locator("#biblio-sitebar")).to_be_visible()
                expect(page.locator("#biblio-reader-tools")).to_be_hidden()
                expect(page.locator("#biblio-github-ribbon")).to_have_count(0)
                def header_layout():
                    return page.locator("#biblio-sitebar").evaluate("""nav=>Array.from(nav.querySelectorAll('#brand,.biblio-nav-items>.biblio-nav-control,#library')).map(e=>[e.id,e.textContent.trim(),...[e.getBoundingClientRect().x,e.getBoundingClientRect().width,e.getBoundingClientRect().height].map(Math.round),getComputedStyle(e).fontFamily,getComputedStyle(e).fontSize])""")
                initial_layout=header_layout()
                outer=page.locator("#biblio-sitebar").bounding_box()
                inner=page.locator(".biblio-sitebar-inner").bounding_box()
                assert abs((inner['x']+inner['width']/2)-(outer['x']+outer['width']/2))<2
                if width>=801:
                    assert inner['width']<min(outer['width'],700)

                page.locator("#biblio-sitebar").get_by_text("About",exact=True).click()
                assert header_layout()==initial_layout
                expect(page.locator(".about-page")).to_be_visible()
                expect(page.locator("#biblio-github-ribbon")).to_be_visible()
                for title in ("FAQ",):
                    page.locator("#biblio-sitebar").get_by_text(title,exact=True).click()
                    expect(page.locator("main h1")).to_have_text(title)
                    assert header_layout()==initial_layout
                    expect(page.locator("#biblio-github-ribbon")).to_have_count(0)
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"),width
                page.locator("#biblio-read").click()
                expect(page.locator("#heading")).to_have_text("John 1")
                page.locator("#verse").select_option("6")
                page.locator("#biblio-sitebar").get_by_text("About",exact=True).click()
                page.locator("#biblio-read").click()
                expect(page.locator("#verse")).to_have_value("6")
                page.locator("#brand").click()
                page.locator("#biblio-sitebar").get_by_text("FAQ",exact=True).click()
                page.locator("#find").click()
                expect(page.locator("#query")).to_be_visible()
                for query in ("Genesis 1:1","komenco","beginning"):
                    page.locator("#query").fill(query)
                    expect(page.locator("#matches")).to_have_text("1 match")
                    expect(page.locator("#results button")).to_contain_text("Genesis 1:1")
                close_panel()
                page.locator("#biblio-sitebar").get_by_text("About",exact=True).click()
                open_saved();links.get_by_text("Words",exact=True).click()
                expect(page.locator("#words")).to_have_attribute("aria-pressed","true")
                expect(page.locator("#results")).to_contain_text("Komenco")
                close_panel()
                open_saved();links.get_by_text("History",exact=True).click()
                expect(page.locator("#clearHistory")).to_be_visible()
                page.once("dialog",lambda d:d.accept())
                page.locator("#clearHistory").click()
                expect(page.locator("#results")).to_have_text("No reading history.")
                assert page.evaluate("JSON.parse(localStorage.getItem('learn10')).marks.length")==1
                assert page.evaluate("JSON.parse(localStorage.getItem('learn10')).words.length")==1
                close_panel()
                page.locator("#oldBooks button").first.click()
                expect(page.locator("#biblio-reader-tools")).to_be_visible()
                verse=page.locator('#interlinear .unit').first
                on=verse.locator('.bookmark-verse')
                expect(on).to_have_attribute('aria-pressed','true') # pre-existing bookmark
                expect(verse.locator('.bookmark-between')).to_have_count(0)
                next_on=page.locator('#interlinear .unit').nth(1).locator('.bookmark-verse')
                next_on.click()
                expect(next_on).to_have_attribute('aria-pressed','true')
                open_saved();links.get_by_text("Verses",exact=True).click()
                expect(page.locator('#results .bookmark-open')).to_have_count(2)
                page.get_by_role('button',name="Remove bookmark on Genesis 1:2",exact=True).click()
                expect(page.locator('#results .bookmark-open')).to_have_count(1)
                close_panel()
                expect(next_on).to_have_attribute('aria-pressed','false')
                verse.locator('.num').click()
                expect(page.locator('#bookmarkAfter')).to_have_count(0)
                page.locator('#bookmark').click()
                expect(on).to_have_attribute('aria-pressed','false')
                page.locator("#settingsButton").click()
                page.locator("#biblio-toolbar-position").select_option("right")
                expect(page.locator("html")).to_have_attribute("data-tools","right")
                expect(page.locator("#biblio-sitebar")).to_be_visible()
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"),width
                assert not errors,errors
                context.close()
                print("PASS Chromium",width,"About, real search, Saved/clear history and reading tools")
            browser.close()
    finally:server.shutdown()
