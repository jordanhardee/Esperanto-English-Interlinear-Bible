#!/usr/bin/env python3
"""Deploy the About page, navigation, theme and footer to an existing static Biblio site."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import stat
import tempfile

# Both the build and the VPS hotfix use the same navigation.
LEGACY = re.compile(r'<p\b(?=[^>]*\bid=["\x27]biblio-about-link["\x27])[^>]*>.*?</p>\s*', re.I | re.S)
NAV = re.compile(r'<nav\b(?=[^>]*\bclass=["\x27][^"\x27]*\bdock\b[^"\x27]*["\x27])[^>]*>.*?</nav>', re.I | re.S)
NAV_HTML = '''<!-- biblio-navigation -->
 <a id="biblio-about-nav" href="about.html">About</a>
 <div id="biblio-site-menu">
  <button id="biblio-menu-toggle" type="button" aria-expanded="false" aria-controls="biblio-menu-links">Menu <span aria-hidden="true">▾</span></button>
  <div id="biblio-menu-links" hidden>
   <a href="#">Home</a>
   <a href="about.html">About</a>
  </div>
 </div>
'''
NAV_CSS = '''/* Biblio site navigation */
.dock #biblio-about-nav{
 display:inline-flex;align-items:center;justify-content:center;min-height:44px;border-radius:7px;
 color:var(--menu-ink);text-decoration:none;padding-inline:clamp(8px,1.4vw,26px);
 font:small-caps 17px Georgia,serif;letter-spacing:.6px;white-space:nowrap
}
.dock #biblio-about-nav:hover{background:#ffffff1c}
.dock #biblio-about-nav:focus-visible,.dock #biblio-menu-links a:focus-visible{
 outline:3px solid #ffda90;outline-offset:-3px
}
.dock #biblio-site-menu{position:relative;flex:none}
.dock #biblio-menu-toggle{white-space:nowrap}
.dock #biblio-menu-toggle span{font-size:.72em}
.dock #biblio-menu-links{
 position:absolute;z-index:10;inset-block-start:100%;inset-inline-end:0;
 min-width:10rem;padding:5px;background:var(--paper);color:var(--ink);
 border:1px solid var(--line);border-top:3px solid var(--menu-line);
 border-radius:0 0 7px 7px;box-shadow:0 6px 20px #0003;text-align:left
}
.dock #biblio-menu-links a{
 display:flex;align-items:center;min-height:44px;padding:6px 14px;
 color:var(--accent);font:17px Georgia,serif;text-decoration:none;border-radius:4px
}
.dock #biblio-menu-links a:hover,.dock #biblio-menu-links a:focus-visible{background:var(--wash)}
body:not(.home) .dock #biblio-about-nav,.home .dock #biblio-site-menu,
.quiet .dock #biblio-site-menu,.quiet .dock #biblio-about-nav{display:none}
@media(min-width:801px){.dock:has(#biblio-site-menu) strong{margin-right:clamp(12px,4vw,80px)}}
@media(min-width:621px) and (max-width:800px){
 .dock:has(#biblio-site-menu) button,.dock #biblio-about-nav{padding-inline:5px;font-size:15px}
 .dock:has(#biblio-site-menu) strong{margin-right:auto;letter-spacing:0}
 .dock:has(#biblio-site-menu){padding-inline:1%}
}
@media(max-width:620px){
 .dock #biblio-about-nav,.dock #biblio-site-menu{flex:1;min-width:0}
 .dock #biblio-about-nav,.dock #biblio-menu-toggle{padding-inline:2px;font-size:15px}
 .dock #biblio-menu-toggle{width:100%}
}
@media(max-width:360px){
 .dock:has(#biblio-site-menu) button,.dock #biblio-about-nav{font-size:14px;letter-spacing:0}
 .dock #biblio-menu-toggle span{display:none}
}
'''
NAV_JS = '''<script id="biblio-nav-script">
(()=>{
 const menu=document.getElementById('biblio-site-menu');
 const toggle=document.getElementById('biblio-menu-toggle');
 const links=document.getElementById('biblio-menu-links');
 let pinned=false;
 function show(open){
  links.hidden=!open;
  toggle.setAttribute('aria-expanded',String(open));
  if(!open)pinned=false;
 }
 menu.addEventListener('pointerenter',event=>{
  if(event.pointerType==='mouse')show(true);
 });
 menu.addEventListener('pointerleave',event=>{
  if(event.pointerType==='mouse'&&!pinned&&!links.contains(document.activeElement))show(false);
 });
 toggle.addEventListener('click',()=>{
  if(pinned&&!links.hidden){show(false);return;}
  pinned=true;show(true);
 });
 document.addEventListener('pointerdown',event=>{
  if(!menu.contains(event.target))show(false);
 });
 menu.addEventListener('focusout',event=>{
  if(!menu.contains(event.relatedTarget))show(false);
 });
 menu.addEventListener('keydown',event=>{
  if(event.key==='Escape'&&!links.hidden){event.preventDefault();show(false);toggle.focus();}
 });
 links.addEventListener('click',event=>{
  if(event.target.closest('a'))show(false);
 });
 window.addEventListener('hashchange',()=>show(false));
})();
</script>'''

def with_link(html):
    # Remove the old standalone link; never insert a new one above the search.
    html = LEGACY.sub('', html)
    if 'id="biblio-site-menu"' in html:
        if all(marker in html for marker in ('id="biblio-about-nav"', 'id="biblio-nav-script"', '/* Biblio site navigation */')):
            return html
        raise ValueError("An incomplete navigation patch is present.")
    nav = NAV.search(html)
    if not nav or not all(f'id="{name}"' in nav[0] for name in ('brand', 'find', 'library', 'listen', 'focus', 'settingsButton')):
        raise ValueError("Unrecognized Biblio top toolbar; no files changed.")
    if not re.search(r'<section\b[^>]*\bid=["\x27]home["\x27]', html, re.I):
        raise ValueError("Unrecognized Biblio homepage; no files changed.")
    html = html[:nav.end()-len('</nav>')] + NAV_HTML + html[nav.end()-len('</nav>'):]
    if '</style>' not in html or '</body>' not in html:
        raise ValueError("Missing reader style or body closing tag.")
    html = html.replace('</style>', '\n'+NAV_CSS+'</style>', 1)
    return html.rsplit('</body>', 1)[0] + NAV_JS + '</body>' + html.rsplit('</body>', 1)[1]

# Resolve the saved theme in the head, before the browser paints any CSS.
# Match the reader's existing migration from legacy "light" to burgundy.
THEME_META = '<meta id="themeColor" name="theme-color" content="#501625">'
THEME_BOOT = '''<script id="biblio-theme-init">
(()=>{
 let theme='burgundy';
 try{
  const saved=JSON.parse(localStorage.getItem('eo-verse-reader')||'{}')||{};
  if(['burgundy','light','dark'].includes(saved.theme)&&!(saved.theme==='light'&&!saved.reading))theme=saved.theme;
 }catch{}
 document.documentElement.dataset.theme=theme;
 document.getElementById('themeColor').setAttribute('content',theme==='burgundy'?'#501625':'#075337');
})();
</script>'''
GITHUB_URL = 'https://github.com/jordanhardee/Esperanto-English-Interlinear-Bible'
GITHUB_LINK = f'<a href="{GITHUB_URL}">GitHub</a>'
FOOTER = re.compile(r'<footer\b[^>]*>(.*?)</footer>', re.I | re.S)
FOOTER_CSS = '''/* Biblio consolidated footer */
footer#biblio-footer{
 max-width:950px;padding:14px clamp(12px,3vw,32px) 24px;
 border-top:1px solid var(--line);color:var(--muted);
}
#biblio-footer h3{margin:0 0 .4rem}
#biblio-footer p{margin:0 0 .45rem}
#biblio-footer .biblio-footer-links{font-size:13px;line-height:1.5;margin:0}
'''

def with_polish(html):
    if 'id="biblio-theme-init"' not in html:
        # Change the HTML default as well, so even a blocked script cannot flash green.
        head_end = html.index('</head>')
        head = html[:head_end]
        tail = html[head_end:]
        def set_default(match):
            tag = re.sub(r'\s+data-theme\s*=\s*(?:"[^"]*"|\x27[^\x27]*\x27)', '', match[0], flags=re.I)
            return tag[:-1] + ' data-theme="burgundy">'
        head, count = re.subn(r'<html\b[^>]*>', set_default, head, count=1, flags=re.I)
        if count != 1 or '<style' not in head:
            raise ValueError("Unrecognized reader head; no files changed.")
        # Move the existing browser-chrome color meta before the bootstrap script.
        head = re.sub(r'<meta\b(?=[^>]*\bname=["\x27]theme-color["\x27])[^>]*>', '', head, flags=re.I)
        pos = re.search(r'<style\b', head, re.I).start()
        head = head[:pos] + THEME_META + THEME_BOOT + head[pos:]
        html = head + tail
        # Keep the late settings restore consistent with the early theme selection.
        html = html.replace("if(id==='theme'&&saved.theme==='light'&&!saved.reading)continue;",
                            "if(id==='theme'){e.value=document.documentElement.dataset.theme;continue;}")
    if 'id="biblio-footer"' not in html:
        footers = list(FOOTER.finditer(html))
        primary = next((f for f in footers if 'creativecommons.org/licenses/by-sa/4.0/' in f[1]), None)
        dictionary = next((f for f in footers if 'reta-vortaro.de' in f[1] and 'Parseo' in f[1]), None)
        if primary is None or dictionary is None:
            raise ValueError("Unrecognized Biblio credits; no files changed.")
        primary_body = primary[1]
        if primary.start() == dictionary.start():
            # Already combined in a downstream version: preserve all credits.
            merged = primary_body
            if GITHUB_URL not in merged:
                merged += f'<div class="biblio-footer-links">{GITHUB_LINK}</div>'
        else:
            checks = dictionary[1].strip()
            if GITHUB_URL not in primary_body and GITHUB_URL not in checks:
                checks += ' · ' + GITHUB_LINK
            merged = primary_body + f'<div class="biblio-footer-links">{checks}</div>'
        replacements = [(primary.start(), primary.end(), '<footer id="biblio-footer">' + merged + '</footer>')]
        if primary.start() != dictionary.start():
            replacements.append((dictionary.start(), dictionary.end(), ''))
        for start, end, replacement in sorted(replacements, reverse=True):
            html = html[:start] + replacement + html[end:]
        html = html.replace('</style>', '\n' + FOOTER_CSS + '</style>', 1)
    return html

def with_reader(html):
    return with_polish(with_link(html))

CACHE = re.compile(r"(\bcacheName\s*=\s*prefix\s*\+\s*)(['\"])([^'\"]+)\2")

def with_cache(sw, digest):
    if not CACHE.search(sw):
        raise ValueError("Unrecognized service worker cache format; no files changed.")
    def version(match):
        base = re.sub(r'-(?:about|nav)-[0-9a-f]{12}$', '', match[3])
        return match[1] + match[2] + base + '-nav-' + digest + match[2]
    sw = CACHE.sub(version, sw, count=1)
    # Both known Biblio versions list Interactive.html in the pre-cache
    # and in the cache-first fetch handler. Preserve all existing entries.
    if "'about.html'" not in sw and "'Interactive.html'," in sw:
        sw = sw.replace("'Interactive.html',", "'Interactive.html','about.html',")
    return sw

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path, help="Existing static website directory")
    parser.add_argument("--check", action="store_true", help="Validate without writing")
    args = parser.parse_args()
    site = args.site.resolve(strict=True)
    page = Path(__file__).resolve().with_name("about.html").read_bytes()
    assert b'30,839 verses' in page and b'263 verses' in page
    digest = hashlib.sha256(page + Path(__file__).read_bytes()).hexdigest()[:12]
    if not (site / "index.html").is_file():
        raise SystemExit("Missing existing index.html; refusing to deploy.")
    edits = {}
    for name in ("index.html", "Interactive.html"):
        path = site / name
        if path.is_symlink():
            raise SystemExit(f"Unexpected symlink: {path}")
        if path.is_file():
            html = path.read_bytes().decode("utf-8")
            if "const DATA=" not in html and "La Sankta Biblio" not in html:
                raise SystemExit(f"Not a recognized Biblio reader: {path}")
            edits[path] = with_reader(html).encode("utf-8")
    sw = site / "sw.js"
    if sw.is_symlink():
        raise SystemExit(f"Unexpected symlink: {sw}")
    if sw.is_file():
        edits[sw] = with_cache(sw.read_bytes().decode("utf-8"), digest).encode("utf-8")
    about = site / "about.html"
    if about.is_symlink():
        raise SystemExit(f"Unexpected symlink: {about}")
    # Install page before its links, service worker last.
    edits = {about: page, **edits}
    if sw in edits:
        edits[sw] = edits.pop(sw)
    for path in edits:
        if path.exists() and not path.is_file():
            raise SystemExit(f"Not a regular file: {path}")
    changed = {p: data for p, data in edits.items()
               if not p.exists() or p.read_bytes() != data}
    if args.check:
        print("Validated; would update:", ", ".join(p.name for p in changed) or "nothing")
        return
    staged = {}
    try:
        # Prepare all writes before touching any live file.
        for path, data in changed.items():
            mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644
            with tempfile.NamedTemporaryFile(dir=site, prefix=".biblio-about-", delete=False) as f:
                temp = Path(f.name)
                staged[path] = temp
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            os.chmod(temp, mode)
        for path, temp in staged.items():
            os.replace(temp, path)
            print(f"Updated {path}")
    finally:
        for temp in staged.values():
            temp.unlink(missing_ok=True)
    print("Theme, navigation and credits deployed. Audio, manifests, Scripture data and server configuration untouched.")

if __name__ == "__main__":
    main()
