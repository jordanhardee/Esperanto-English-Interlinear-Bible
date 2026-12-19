"""Exercise the navigation in Chromium, without a full corpus rebuild."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from datetime import datetime
from deploy_about import with_reader, THEME_META, THEME_BOOT, FOOTER_CSS, GITHUB_URL, GITHUB_LINK

ROOT = Path(__file__).resolve().parent

# Use enough synthetic text to run the real generated reader on the fixed date.
names = {"GEN": "Genesis", "LUK": "Luke"}
verses = [dict(ref=f"{book} 1:{n}", text="Testo", web="Test", asv="Test", g=[0])
          for book, total in [("GEN", 5), ("LUK", 80)] for n in range(1, total+1)]
data = json.dumps(dict(names=names, verses=verses, entries=[["test", "noun"]]))
template = (ROOT / "reader.html").read_text()
assert with_reader(template) == template
about_html = (ROOT / "about.html").read_text()
assert THEME_BOOT in about_html and THEME_BOOT in template
assert template.index(THEME_BOOT) < template.index("<style>") < template.index("const DATA=")
assert about_html.index(THEME_BOOT) < about_html.index("<style>")
assert 'href="index.html">Home</a>' in about_html
assert f'href="{GITHUB_URL}">Fork me on GitHub</a>' in about_html
assert f'href="{GITHUB_URL}">GitHub</a></footer>' in about_html

with tempfile.TemporaryDirectory() as tmp:
    site = Path(tmp)
    html = template.replace("__DATA__", data)
    # Test hotfix migration from the previous placement as well as fresh builds.
    legacy = (ROOT / "home.html").read_text().replace(
        '<section id="home" hidden>', '<section id="home" hidden>\n'
        '<p id="biblio-about-link"><a href="about.html">About Biblio</a></p>')
    # Remove the current fragments from the reader and restore the old link.
    from deploy_about import NAV_HTML, NAV_CSS, NAV_JS
    old = html.replace(NAV_HTML, "").replace("\n"+NAV_CSS, "").replace(NAV_JS, "")
    old = old.replace((ROOT / "home.html").read_text(), legacy)
    assert 'id="biblio-about-link"' in old
    # Restore the old theme initialization and the two separate footers.
    old = old.replace(THEME_META+THEME_BOOT, "").replace(' data-theme="burgundy"', '', 1)
    old = old.replace('</head>', THEME_META+'</head>', 1)
    old = old.replace("if(id==='theme'){e.value=document.documentElement.dataset.theme;continue;}",
                      "if(id==='theme'&&saved.theme==='light'&&!saved.reading)continue;")
    old = old.replace("\n"+FOOTER_CSS, "")
    import re
    match = re.search(r'<footer id="biblio-footer">(.*?)<div class="biblio-footer-links">(.*?)</div></footer>', old, re.S)
    assert match
    checks = match[2].replace(' · '+GITHUB_LINK, '')
    old = old[:match.start()] + "<footer>" + match[1] + "</footer>" + old[match.end():]
    old = old.replace('</body>', '<footer style="padding:1em;text-align:center">'+checks+'</footer></body>', 1)
    assert with_reader(old).count('<footer') == 1
    assert 'CC BY-SA 4.0' in with_reader(old) and 'Dictionary checks with' in with_reader(old)
    for name in ("index.html", "Interactive.html"):
        (site / name).write_text(old)
        (site / name).chmod(0o644)
    (site / "sw.js").write_text((ROOT / "sw.js").read_text().replace("v20-navigation", "v19-about"))
    (site / "audio-index.json").write_text('{"test":"untouched"}')
    (site / "recording.mp3").write_bytes(b"untouched")
    def snapshots():
        return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in site.iterdir()}
    def deploy(*args):
        return subprocess.check_output([sys.executable, str(ROOT / "deploy_about.py"), str(site), *args], text=True)
    original = snapshots()
    deploy("--check")
    assert snapshots() == original
    deploy()
    installed = snapshots()
    assert installed["recording.mp3"] == original["recording.mp3"]
    assert installed["audio-index.json"] == original["audio-index.json"]
    assert 'id="biblio-about-link"' not in (site / "index.html").read_text()
    assert (site / "index.html").read_text() == (site / "Interactive.html").read_text()
    assert (site / "index.html").stat().st_mode & 0o777 == 0o644
    deploy()
    assert snapshots() == installed, "Deployment must be idempotent"

    patched = (site / "index.html").read_text()
    assert data in patched
    assert patched.count("<footer") == 1 and GITHUB_LINK in patched
    assert 'CC BY-SA 4.0' in patched and 'Dictionary checks with' in patched
    assert 'data-theme="burgundy"' in patched and THEME_BOOT in patched
    print("PASS: deployment check, idempotence, unchanged embedded text, audio and manifests")
    if "--patch-only" in sys.argv:
        sys.exit(0)

    from playwright.sync_api import sync_playwright, expect
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or None,
                                    args=["--no-sandbox"])
        for width in (320, 375, 620, 621, 768, 801, 1024, 1400):
            touch = width <= 620
            page = browser.new_page(viewport={"width": width, "height": 850},
                                    has_touch=touch, is_mobile=touch)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.clock.install(time=datetime(2026, 12, 19, 12))
            url = (site / "index.html").as_uri()
            page.goto(url)
            about = page.locator("#biblio-about-nav")
            menu = page.locator("#biblio-menu-toggle")
            links = page.locator("#biblio-menu-links")
            expect(about).to_be_visible()
            expect(menu).to_be_hidden()
            assert about.evaluate("e=>e.closest('nav').classList.contains('dock')")
            about.click()
            assert page.url.endswith("/about.html")
            expect(menu).to_be_visible()
            expect(page.locator(".github-fork")).to_have_attribute("href", GITHUB_URL)
            if touch:
                menu.tap()
            else:
                menu.hover()
            expect(links).to_be_visible()
            bounds=links.bounding_box()
            assert bounds["x"] >= -1 and bounds["x"]+bounds["width"] <= width+1, (width,bounds)
            links.get_by_text("Home", exact=True).click()
            expect(about).to_be_visible()
            assert page.url.endswith("/index.html")
            page.goto(url)
            page.locator("#oldBooks button").first.click()
            expect(menu).to_be_visible()
            expect(about).to_be_hidden()
            for control in ("find","library","listen","focus","settingsButton"):
                expect(page.locator("#"+control)).to_be_visible()
            assert page.url.endswith("#read")
            assert page.locator(".dock").evaluate("e=>e.scrollWidth <= e.clientWidth+1"), f"Toolbar overflow at {width}"
            if touch:
                menu.tap()
            else:
                menu.hover()
            expect(links).to_be_visible()
            expect(menu).to_have_attribute("aria-expanded", "true")
            bounds=links.bounding_box()
            assert bounds["x"] >= -1 and bounds["x"]+bounds["width"] <= width+1, (width,bounds)
            if not touch:
                links.get_by_text("Home", exact=True).hover()
                expect(links).to_be_visible()
                page.locator("#bookTitle").hover()
                expect(links).to_be_hidden()
                menu.focus()
                page.keyboard.press("Enter")
                expect(links).to_be_visible()
                page.keyboard.press("Tab")
                expect(links.get_by_text("Home",exact=True)).to_be_focused()
                page.keyboard.press("Escape")
                expect(links).to_be_hidden()
                expect(menu).to_be_focused()
                menu.hover()
                # Clicking the hovered menu must not close it unexpectedly.
                menu.click()
            else:
                page.locator("#bookTitle").tap()
                expect(links).to_be_hidden()
                menu.tap()
            expect(links).to_be_visible()
            links.get_by_text("Home", exact=True).click()
            expect(about).to_be_visible()
            expect(menu).to_be_hidden()
            page.locator("#oldBooks button").first.click()
            if touch: menu.tap()
            else: menu.hover()
            links.get_by_text("About", exact=True).click()
            assert page.url.endswith("/about.html")
            page.goto(url+"#read")
            page.locator("#focus").click()
            expect(menu).to_be_hidden()
            page.locator("#focus").click()
            expect(menu).to_be_visible()
            assert not errors, errors
            page.close()
            print(f"PASS {width}px: home, reader, menu, focus, About, {'touch' if touch else 'hover and keyboard'}")
        browser.close()
