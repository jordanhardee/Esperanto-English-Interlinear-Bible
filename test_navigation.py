"""Test universal navigation, placement, and non-destructive deployments."""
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
from deploy_about import (with_reader, validate_ribbon, NAV_HTML, NAV_CSS, NAV_JS,
                          SITE_CSS, SITE_JS, TOOL_BOOT, RIBBON_NAME, GITHUB_URL)

ROOT = Path(__file__).resolve().parent
template = (ROOT / "reader.html").read_text()
about = (ROOT / "about.html").read_text()
assert with_reader(template) == template
for html in (template, about):
    assert SITE_CSS in html and SITE_JS in html and TOOL_BOOT in html
    assert html.index(TOOL_BOOT) < html.index("<style>")
    assert html.count('id="biblio-sitebar"') == html.count('id="biblio-reader-tools"') == 1
    assert f'href="{GITHUB_URL}"><img src="{RIBBON_NAME}"' in html
    assert 'id="biblio-about-nav"' not in html
assert 'href="index.html?biblio-panel=search"' in about
assert 'href="index.html?biblio-panel=saved"' in about

# Generate a transparent valid PNG fixture with the original ribbon's dimensions.
def chunk(tag, data):
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag+data))
png = (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',149,149,8,6,0,0,0))+
       chunk(b'IDAT',zlib.compress((b'\0'+b'\0'*149*4)*149))+chunk(b'IEND',b''))
assert validate_ribbon(png) == png

# Enough synthetic text to run the existing reader on the fixed date.
names = {"GEN": "Genesis", "LUK": "Luke"}
verses = [dict(ref=f"{book} 1:{n}", text="Testo", web="Test", asv="Test", g=[0])
          for book, total in [("GEN", 5), ("LUK", 80)] for n in range(1,total+1)]
data = json.dumps(dict(names=names, verses=verses, entries=[["test", "noun"]]))
html = template.replace("__DATA__", data)
# Restore the former single dock, then exercise the actual deployment migration.
old = re.sub(r'<nav id="biblio-sitebar".*?</nav>\s*<a id="biblio-github-ribbon".*?</a>\s*<nav id="biblio-reader-tools".*?</nav>',
             '<nav class="dock" aria-label="Reader"><strong lang="eo"><a href="#" id="brand">La Sankta Biblio</a></strong>'
             '<button id="find">Search</button><button id="library">Saved</button><button id="listen">Listen</button>'
             '<button id="focus">Focus</button><button id="settingsButton" aria-expanded="false">Aa</button>'+NAV_HTML+'</nav>',
             html,count=1,flags=re.S)
old = old.replace(TOOL_BOOT,"").replace("\n"+SITE_CSS,"\n"+NAV_CSS).replace(SITE_JS,NAV_JS)
assert 'id="biblio-about-nav"' in old

with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);site=root/"site";site.mkdir(); deploy_dir=root/"deploy";deploy_dir.mkdir()
    for name in ("deploy_about.py","about.html"):
        shutil.copyfile(ROOT/name,deploy_dir/name)
    (deploy_dir/RIBBON_NAME).write_bytes(png)
    for name in ("index.html","Interactive.html"):
        (site/name).write_text(old)
        (site/name).chmod(0o644)
    (site/"sw.js").write_text((ROOT/"sw.js").read_text().replace("'"+RIBBON_NAME+"',",""))
    (site/"audio-index.json").write_text('{"fixture":true}')
    (site/"recording.mp3").write_bytes(b"untouched")
    (site/"word-audio-index.json").write_text('{"fixture":true}')
    def snapshots():
        return {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in site.iterdir()}
    def deploy(*args):
        return subprocess.check_output([sys.executable,str(deploy_dir/"deploy_about.py"),str(site),*args],text=True)
    before=snapshots()
    deploy("--check")
    assert snapshots()==before
    deploy()
    installed=snapshots()
    for name in ("recording.mp3","audio-index.json","word-audio-index.json"):
        assert before[name]==installed[name]
    assert data in (site/"index.html").read_text()
    assert 'word-audio-index.json' in (site/"index.html").read_text() if 'word-audio-index.json' in html else True
    assert (site/"index.html").read_text()==(site/"Interactive.html").read_text()
    assert RIBBON_NAME in (site/"sw.js").read_text()
    assert (site/RIBBON_NAME).read_bytes()==png
    assert (site/"index.html").stat().st_mode & 0o777==0o644
    deploy()
    assert snapshots()==installed
    print("PASS: previous reader migration, ribbon, cache, idempotence, corpus and audio preservation")
    if "--patch-only" in sys.argv:
        sys.exit(0)

    # Full navigation/layout checks when Chromium is installed.
    from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
    from functools import partial
    from threading import Thread
    from playwright.sync_api import sync_playwright, expect
    server=ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=site))
    Thread(target=server.serve_forever,daemon=True).start()
    url=f"http://127.0.0.1:{server.server_port}/index.html"
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or None,args=["--no-sandbox"])
            for width in (320,375,800,801,1024,1400):
                mobile=width<=800
                context=browser.new_context(viewport={"width":width,"height":850},has_touch=mobile,is_mobile=mobile,service_workers="block")
                page=context.new_page()
                errors=[]
                page.on("pageerror",lambda err:errors.append(str(err)))
                page.clock.install(time=datetime(2026,12,19,12))
                page.goto(url)
                menu=page.locator("#biblio-menu-toggle")
                links=page.locator("#biblio-menu-links")
                tools=page.locator("#biblio-reader-tools")
                def open_menu():
                    if mobile:menu.tap()
                    else:menu.hover()
                    expect(links).to_be_visible()
                def pick_position(pos):
                    open_menu()
                    page.locator("#biblio-toolbar-position").select_option(pos)
                    expect(page.locator("html")).to_have_attribute("data-tools",pos)
                    page.locator("#biblio-menu-toggle").press("Escape")
                    expect(links).to_be_hidden()
                def check_bottom():
                    b=tools.bounding_box()
                    assert b["y"]+b["height"]>=848,(width,b)
                expect(menu).to_be_visible()
                expect(page.locator("#find")).to_be_visible()
                expect(page.locator("#library")).to_be_visible()
                expect(page.locator("#listen")).to_be_hidden()
                check_bottom()
                pick_position("left")
                b=tools.bounding_box()
                if mobile:check_bottom()
                else:assert b["x"]<20 and b["y"]>50,(width,b)
                page.reload()
                expect(page.locator("html")).to_have_attribute("data-tools","left")
                open_menu()
                links.get_by_text("About",exact=True).click()
                expect(page.locator("h1")).to_have_text("About")
                expect(menu).to_be_visible()
                expect(page.locator("#find")).to_be_visible()
                expect(page.locator("#library")).to_be_visible()
                page.locator("#find").click()
                expect(page.locator("#panel")).to_be_visible()
                expect(page.locator("#ptitle")).to_have_text("Search")
                page.locator("#panel form button").click()
                open_menu();links.get_by_text("About",exact=True).click()
                page.locator("#library").click()
                expect(page.locator("#ptitle")).to_have_text("Saved")
                page.locator("#panel form button").click()
                page.locator("#oldBooks button").first.click()
                expect(menu).to_be_visible()
                for key in ("find","library","listen","focus","settingsButton"):expect(page.locator("#"+key)).to_be_visible()
                pick_position("right")
                if mobile:check_bottom()
                else:
                    b=tools.bounding_box()
                    assert b["x"]+b["width"]>width-20,(width,b)
                page.locator("#focus").click()
                expect(menu).to_be_visible()
                expect(page.locator("#find")).to_be_hidden()
                page.locator("#focus").click()
                pick_position("bottom")
                check_bottom()
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"),width
                assert not errors,errors
                context.close()
                print("PASS Chromium",width,"universal Menu, search/saved, saved placement, focus")
            browser.close()
    finally:
        server.shutdown()
