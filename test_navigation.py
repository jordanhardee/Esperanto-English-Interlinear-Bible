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
                          BOOKMARK_MENU_OLD, BOOKMARK_BUTTON, BOOKMARK_RENDER, BOOKMARK_SHELF)

ROOT = Path(__file__).resolve().parent
template = (ROOT / "reader.html").read_text()
about = (ROOT / "about.html").read_text()
assert with_reader(template) == template
assert same_footer(about,template) == about
for s in (template,about):
    assert SIMPLE_CSS in s and SIMPLE_JS in s
    assert s.count('id="biblio-sitebar"') == 1
    assert s.count('id="biblio-saved-links"') == 1
    assert 'id="biblio-menu-toggle"' not in s
    assert 'id="biblio-about-nav"' not in s
assert 'class="page about-page"' in about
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
names={"GEN":"Genesis","LUK":"Luke"}
verses=[dict(ref=f"{b} 1:{i}",text="Testo",web="Test",asv="Test",g=[0])
        for b,n in [("GEN",5),("LUK",80)] for i in range(1,n+1)]
verses[0].update(text="Komenco",web="Beginning",asv="Beginning")
data=json.dumps(dict(names=names,verses=verses,entries=[["test","noun"]]))
html=template.replace("__DATA__", data)
# Simulate a VPS that has not installed the new bookmarks or the last navigation update.
pre_bookmarks=(html.replace("\n"+BOOKMARK_CSS,"").replace(BOOKMARK_JS,"")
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
    for name in ("deploy_about.py","about.html"):
        shutil.copyfile(ROOT/name,deploy_dir/name)
    # Test reuse of the already-installed ribbon instead of a new download.
    (site/RIBBON_NAME).write_bytes(png)
    for name in ("index.html","Interactive.html"):
        (site/name).write_text(old)
        (site/name).chmod(0o644)
    (site/"sw.js").write_text((ROOT/"sw.js").read_text().replace("v25-bookmarks","v23-universal-navigation"))
    (site/"audio-index.json").write_text('{"fixture":true}')
    (site/"recording.mp3").write_bytes(b"untouched")
    (site/"word-audio-index.json").write_text('{"fixture":true}')
    def snapshots():return {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in site.iterdir()}
    def deploy(*args):return subprocess.check_output([sys.executable,str(deploy_dir/"deploy_about.py"),str(site),*args],text=True)
    before=snapshots()
    deploy("--check")
    assert snapshots()==before
    deploy()
    installed=snapshots()
    for name in ("recording.mp3","audio-index.json","word-audio-index.json",RIBBON_NAME):
        assert before[name]==installed[name]
    reader=(site/"index.html").read_text()
    assert data in reader and 'id="biblio-github-ribbon"' not in reader
    assert 'id="clearHistory"' in reader and "function openSaved(" in reader
    assert 'id="bookmarkAfter"' in reader and BOOKMARK_RENDER in reader and BOOKMARK_JS in reader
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
                page.locator("#biblio-sitebar").get_by_text("About",exact=True).click()
                expect(page.locator(".about-page")).to_be_visible()
                expect(page.locator("#biblio-github-ribbon")).to_be_visible()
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
                on=verse.locator('.bookmark-verse');after=verse.locator('.bookmark-between')
                expect(on).to_have_attribute('aria-pressed','true') # pre-existing bookmark
                expect(after).to_have_attribute('aria-pressed','false')
                after.click()
                expect(after).to_have_attribute('aria-pressed','true')
                page.reload()
                # The reader may start at home, so use Saved to resume the exact place.
                open_saved();links.get_by_text("Verses",exact=True).click()
                expect(page.locator('#results .bookmark-open')).to_have_count(2)
                page.locator('#results .bookmark-open').filter(has_text="After Genesis 1:1").click()
                expect(after).to_have_attribute('aria-pressed','true')
                expect(on).to_have_attribute('aria-pressed','true')
                # Removing the place does not remove the verse bookmark.
                open_saved();links.get_by_text("Verses",exact=True).click()
                page.get_by_role('button',name="Remove bookmark after Genesis 1:1",exact=True).click()
                expect(page.locator('#results .bookmark-open')).to_have_count(1)
                close_panel()
                expect(after).to_have_attribute('aria-pressed','false')
                expect(on).to_have_attribute('aria-pressed','true')
                verse.locator('.num').click()
                page.locator('#bookmarkAfter').click()
                expect(after).to_have_attribute('aria-pressed','true')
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
