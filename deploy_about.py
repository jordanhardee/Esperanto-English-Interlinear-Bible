#!/usr/bin/env python3
"""Deploy published WEB footnotes and cumulative updates to an existing Biblio site."""
import argparse
import hashlib
import json
from html import escape as escape_html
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

# Universal top navigation and independent, movable reader controls.
RIBBON_NAME = 'forkme_right_red_aa0000.png'
RIBBON_URL = 'https://blog.github.com/wp-content/uploads/2008/12/' + RIBBON_NAME
TOOL_BOOT = '''<script id="biblio-toolbar-init">
(()=>{
 let position='bottom';
 try{const saved=localStorage.getItem('biblio-toolbar-position');if(['left','right','bottom'].includes(saved))position=saved}catch{}
 document.documentElement.dataset.tools=position;
})();
</script>'''
SITE_CSS = '''/* Biblio universal navigation and movable tools */
:root{--biblio-bar-height:54px;--biblio-side-width:96px;--biblio-bottom-space:calc(58px + env(safe-area-inset-bottom,0px))}
#biblio-sitebar{
 position:sticky;top:0;z-index:15;display:flex;align-items:center;justify-content:center;
 min-height:var(--biblio-bar-height);padding:3px clamp(8px,2.5vw,24px);
 background:var(--menu,var(--banner));color:var(--menu-title,var(--banner-ink));
 border-block:3px double var(--menu-line);box-sizing:border-box;
}
#biblio-sitebar .biblio-sitebar-inner{display:flex;align-items:center;justify-content:space-between;gap:12px;width:min(100%,950px);padding-inline-end:100px}
#biblio-sitebar #brand{
 color:inherit;text-decoration:none;font:small-caps 23px Georgia,serif;letter-spacing:1px;white-space:nowrap
}
#biblio-sitebar #brand span{color:var(--star);margin-right:5px}
#biblio-sitebar #brand:hover{text-decoration:underline}
#biblio-sitebar #biblio-site-menu{position:relative;flex:none}
#biblio-sitebar #biblio-menu-toggle{
 min-height:44px;padding:6px 13px;font:small-caps 17px Georgia,serif;letter-spacing:.6px;
 background:transparent;color:var(--menu-ink);border:0;border-radius:7px;cursor:pointer;white-space:nowrap
}
#biblio-sitebar #biblio-menu-toggle:hover,#biblio-sitebar #biblio-menu-toggle[aria-expanded=true]{background:#ffffff1c}
#biblio-sitebar #biblio-menu-toggle:focus-visible,#biblio-sitebar #brand:focus-visible{outline:3px solid #ffda90;outline-offset:0}
#biblio-sitebar #biblio-menu-toggle span{font-size:.72em}
#biblio-menu-links{
 position:absolute;z-index:20;inset-block-start:100%;inset-inline-end:0;width:12rem;
 padding:5px;background:var(--paper);color:var(--ink);border:1px solid var(--line);
 border-top:3px solid var(--menu-line);border-radius:0 0 7px 7px;box-shadow:0 6px 20px #0003;
}
#biblio-menu-links a{
 display:flex;align-items:center;min-height:44px;padding:6px 12px;color:var(--accent);
 font:17px Georgia,serif;text-decoration:none;border-radius:4px
}
#biblio-menu-links a:hover,#biblio-menu-links a:focus-visible{background:var(--wash)}
#biblio-menu-links label{display:grid;gap:5px;margin:4px 0 0;padding:9px 9px 5px;border-top:1px solid var(--line);font:13px system-ui;color:var(--muted)}
#biblio-menu-links .biblio-toolbar-hint{display:none;font:12px/1.35 system-ui;color:var(--muted)}
#biblio-menu-links select{width:100%;min-height:40px;padding:6px;border:1px solid var(--line);border-radius:5px;background:var(--paper);color:var(--ink);font:15px system-ui}
#biblio-github-ribbon{
 position:absolute;z-index:16;top:0;right:0;width:149px;height:149px;display:block;
 clip-path:polygon(0 0,44% 0,100% 56%,100% 100%);
}
#biblio-github-ribbon img{display:block;width:100%;height:100%;border:0}
#biblio-github-ribbon:focus-visible{filter:brightness(1.35);outline:2px solid var(--accent);outline-offset:-3px}
#biblio-reader-tools{
 position:fixed;z-index:8;bottom:0;left:50%;transform:translateX(-50%);
 width:min(100%,610px);display:flex;gap:2px;align-items:center;
 padding:4px 5px calc(5px + env(safe-area-inset-bottom,0px));background:var(--paper);
 color:var(--ink);border:1px solid var(--line);border-bottom:0;border-radius:10px 10px 0 0;
 box-shadow:0 -4px 16px #0002;box-sizing:border-box
}
#biblio-reader-tools :is(button,a){
 flex:1;min-width:0;min-height:44px;display:flex;align-items:center;justify-content:center;
 text-decoration:none;white-space:nowrap;font:15px Georgia,serif;color:var(--accent);
 padding:5px 2px;border:0;border-radius:5px;background:transparent;cursor:pointer
}
#biblio-reader-tools :is(button,a):hover,#biblio-reader-tools button[aria-expanded=true]{background:var(--wash)}
#biblio-reader-tools :is(button,a):focus-visible{outline:2px solid var(--accent);outline-offset:-2px}
body{padding-bottom:var(--biblio-bottom-space)}
body.home #biblio-reader-tools,body.biblio-about #biblio-reader-tools{width:min(100%,350px)}
body.home #biblio-reader-tools :is(#listen,#focus,#settingsButton){display:none}
body.quiet #biblio-reader-tools button:not(#focus){display:none}
body.quiet #biblio-reader-tools{width:min(100%,125px)}
body.quiet #biblio-github-ribbon{display:none}
body.quiet .unit{scroll-margin-top:calc(var(--biblio-bar-height) + 8px)}
#player{z-index:10;bottom:var(--biblio-bottom-space);max-height:min(60dvh,calc(100dvh - 120px))}
#settings{z-index:10;top:auto;bottom:calc(var(--biblio-bottom-space) + 8px);left:50%;right:auto;transform:translateX(-50%);max-height:calc(100dvh - 132px)}
@media(min-width:801px){
 html:is([data-tools=left],[data-tools=right]){--biblio-bottom-space:0px}
 html[data-tools=left] body{padding-left:var(--biblio-side-width)}
 html[data-tools=right] body{padding-right:var(--biblio-side-width)}
 html[data-tools=left] #biblio-sitebar{margin-left:calc(-1 * var(--biblio-side-width));width:calc(100% + var(--biblio-side-width))}
 html[data-tools=right] #biblio-sitebar{margin-right:calc(-1 * var(--biblio-side-width));width:calc(100% + var(--biblio-side-width))}
 html:is([data-tools=left],[data-tools=right]) #biblio-reader-tools{
  top:calc(var(--biblio-bar-height) + 12px);bottom:auto;left:auto;right:auto;transform:none;
  flex-direction:column;width:calc(var(--biblio-side-width) - 16px);max-height:calc(100dvh - 76px);
  padding:4px;overflow:auto;border:1px solid var(--line);border-radius:8px;box-shadow:0 3px 14px #0002
 }
 html[data-tools=left] #biblio-reader-tools{left:8px}
 html[data-tools=right] #biblio-reader-tools{right:8px}
 html:is([data-tools=left],[data-tools=right]) #biblio-reader-tools :is(button,a){width:100%;flex:none}
 html:is([data-tools=left],[data-tools=right]) #settings{top:calc(var(--biblio-bar-height) + 12px);bottom:auto;transform:none;max-height:calc(100dvh - 80px)}
 html[data-tools=left] #settings{left:calc(var(--biblio-side-width) + 8px);right:auto}
 html[data-tools=right] #settings{right:calc(var(--biblio-side-width) + 8px);left:auto}
}
@media(max-width:800px){
 #biblio-menu-links .biblio-toolbar-hint{display:block}
 #biblio-sitebar .biblio-sitebar-inner{padding-inline-end:80px;gap:5px}
 #biblio-sitebar #brand{font-size:19px;letter-spacing:.4px}
 #biblio-github-ribbon{width:105px;height:105px}
}
@media(max-width:420px){
 #biblio-sitebar .biblio-sitebar-inner{padding-inline-end:60px;gap:3px}
 #biblio-sitebar #brand{font-size:16px;letter-spacing:0}
 #biblio-sitebar #brand span{margin-right:2px}
 #biblio-sitebar #biblio-menu-toggle{padding-inline:7px;font-size:15px}
 #biblio-github-ribbon{width:84px;height:84px}
 #biblio-reader-tools :is(button,a){font-size:14px}
}
@media print{#biblio-sitebar,#biblio-reader-tools,#biblio-github-ribbon{display:none!important}body{padding:0!important}}
'''
SITE_JS = '''<script id="biblio-universal-script">
(()=>{
 const menu=document.getElementById('biblio-site-menu'), toggle=document.getElementById('biblio-menu-toggle');
 const links=document.getElementById('biblio-menu-links'), position=document.getElementById('biblio-toolbar-position');
 let pinned=false;
 function show(open){
  links.hidden=!open;toggle.setAttribute('aria-expanded',String(open));
  if(!open)pinned=false;
 }
 menu.addEventListener('pointerenter',e=>{if(e.pointerType==='mouse')show(true)});
 menu.addEventListener('pointerleave',e=>{
  if(e.pointerType==='mouse'&&!pinned&&!links.contains(document.activeElement))show(false);
 });
 toggle.addEventListener('click',()=>{if(pinned&&!links.hidden){show(false);return}pinned=true;show(true)});
 document.addEventListener('pointerdown',e=>{if(!menu.contains(e.target))show(false)});
 menu.addEventListener('focusout',e=>{if(e.relatedTarget&&!menu.contains(e.relatedTarget))show(false)});
 menu.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&!links.hidden){e.preventDefault();show(false);toggle.focus()}
 });
 links.addEventListener('click',e=>{if(e.target.closest('a'))show(false)});
 window.addEventListener('hashchange',()=>show(false));
 function apply(value){
  if(!['left','right','bottom'].includes(value))value='bottom';
  document.documentElement.dataset.tools=value;position.value=value;
 }
 apply(document.documentElement.dataset.tools);
 position.addEventListener('change',()=>{
  apply(position.value);
  try{localStorage.setItem('biblio-toolbar-position',position.value)}catch{}
 });
 window.addEventListener('storage',e=>{if(e.key==='biblio-toolbar-position')apply(e.newValue)});
 // About links go to the real Search/Saved interfaces instead of a duplicate Bible app.
 const params=new URLSearchParams(location.search), panel=params.get('biblio-panel');
 const control=panel==='search'?'find':panel==='saved'?'library':null;
 if(control){
  const button=document.getElementById(control);
  if(button&&button.tagName==='BUTTON'){
   button.click();params.delete('biblio-panel');
   try{const url=new URL(location.href);url.search=params.toString();history.replaceState(null,'',url)}catch{}
  }
 }
})();
</script>'''

def sitebar(about=False):
    home = 'index.html' if about else '#'
    active = ' aria-current="page"' if about else ''
    return f'''<nav id="biblio-sitebar" aria-label="Site navigation">
 <div class="biblio-sitebar-inner">
  <a id="brand" href="{home}" lang="eo" aria-label="La Sankta Biblio home"><span aria-hidden="true">★</span> La Sankta Biblio</a>
  <div id="biblio-site-menu">
   <button id="biblio-menu-toggle" type="button" aria-expanded="false" aria-controls="biblio-menu-links">Menu <span aria-hidden="true">▾</span></button>
   <div id="biblio-menu-links" hidden>
    <a href="{home}">Home</a>
    <a href="about.html"{active}>About</a>
    <label for="biblio-toolbar-position">Toolbar position
     <select id="biblio-toolbar-position"><option value="bottom">Bottom</option><option value="left">Left</option><option value="right">Right</option></select>
     <small class="biblio-toolbar-hint">Side positions apply on wider screens.</small>
    </label>
   </div>
  </div>
 </div>
</nav>
<a id="biblio-github-ribbon" href="{GITHUB_URL}"><img src="{RIBBON_NAME}" width="149" height="149" alt="Fork me on GitHub"></a>
'''

def toolbar(controls):
    return '<nav id="biblio-reader-tools" aria-label="Reading tools">\n ' + controls + '\n</nav>'

def universal_reader(html):
    if 'id="biblio-universal-script"' in html:
        return html
    nav = NAV.search(html)
    if nav is None:
        raise ValueError("Unrecognized existing Biblio toolbar; no files changed.")
    buttons = [m[0] for m in re.finditer(r'<button\b[^>]*>.*?</button>', nav[0], re.I | re.S)
               if 'id="biblio-menu-toggle"' not in m[0]]
    if not all(any(f'id="{key}"' in b for b in buttons) for key in ('find','library','listen','focus','settingsButton')):
        raise ValueError("Incomplete existing Biblio toolbar; no files changed.")
    html = html[:nav.start()] + sitebar() + toolbar(''.join(buttons)) + html[nav.end():]
    html = html.replace('\n'+NAV_CSS, '', 1)
    html = re.sub(r'<script id="biblio-nav-script">.*?</script>', '', html, count=1, flags=re.S)
    html = html.replace('<style>', TOOL_BOOT+'<style>', 1)
    html = html.replace('</style>', '\n'+SITE_CSS+'</style>', 1)
    return html.replace('</body>', SITE_JS+'</body>', 1)

def validate_ribbon(data):
    # PNG signature and IHDR dimensions from GitHub's original published 149x149 image.
    if not 33<=len(data)<=1000000 or data[:8]!=b'\x89PNG\r\n\x1a\n' or data[12:16]!=b'IHDR' or data[16:24]!=b'\x00\x00\x00\x95\x00\x00\x00\x95':
        raise ValueError("Expected GitHub's 149x149 PNG ribbon; no files changed.")
    return data

# Keep the site bar the same everywhere. Only Saved needs a dropdown.
SIMPLE_CSS = '''/* Biblio direct navigation and reading tools */
:root{--biblio-bar-height:54px;--biblio-side-width:96px;--biblio-bottom-space:calc(58px + env(safe-area-inset-bottom,0px))}
#biblio-sitebar{
 position:sticky;top:0;z-index:15;display:flex;align-items:center;justify-content:center;
 min-height:var(--biblio-bar-height);padding:3px clamp(8px,2.5vw,24px);
 background:var(--menu,var(--banner));color:var(--menu-title,var(--banner-ink));
 border-block:3px double var(--menu-line);box-sizing:border-box;
}
#biblio-sitebar .biblio-sitebar-inner{
 display:flex;align-items:center;justify-content:center;gap:clamp(12px,5vw,76px);width:min(100%,950px)
}
#biblio-sitebar #brand{color:inherit;text-decoration:none;font:small-caps 23px Georgia,serif;letter-spacing:1px;white-space:nowrap}
#biblio-sitebar #brand span{color:var(--star);margin-right:5px}
#biblio-sitebar #brand:hover{text-decoration:underline}
#biblio-sitebar .biblio-nav-items{display:flex;align-items:center;gap:4px}
#biblio-sitebar .biblio-nav-control{
 display:inline-flex;align-items:center;justify-content:center;gap:4px;min-height:44px;padding:6px 13px;
 background:transparent;color:var(--menu-ink);border:0;border-radius:7px;
 text-decoration:none;font:small-caps 17px Georgia,serif;letter-spacing:.6px;cursor:pointer;white-space:nowrap
}
#biblio-sitebar .biblio-nav-control:hover,#biblio-sitebar .biblio-nav-control[aria-expanded=true],#biblio-sitebar .biblio-nav-control[aria-current=page]{background:#ffffff1c}
#biblio-sitebar .biblio-nav-control:focus-visible,#biblio-sitebar #brand:focus-visible{outline:3px solid #ffda90;outline-offset:0}
#biblio-saved-menu{position:relative;flex:none}
#library span{font-size:.72em}
#biblio-saved-links{
 position:absolute;z-index:20;inset-block-start:100%;inset-inline-end:0;width:11rem;
 padding:5px;background:var(--paper);color:var(--ink);border:1px solid var(--line);
 border-top:3px solid var(--menu-line);border-radius:0 0 7px 7px;box-shadow:0 6px 20px #0003;
}
#biblio-saved-links :is(a,button){
 display:flex;align-items:center;width:100%;min-height:44px;padding:6px 12px;
 color:var(--accent);font:17px Georgia,serif;text-decoration:none;text-align:left;
 border:0;border-radius:4px;background:transparent;cursor:pointer
}
#biblio-saved-links :is(a,button):hover,#biblio-saved-links :is(a,button):focus-visible{background:var(--wash)}
#biblio-github-ribbon{
 position:absolute;z-index:16;top:0;right:0;width:149px;height:149px;display:block;
 clip-path:polygon(0 0,44% 0,100% 56%,100% 100%);
}
#biblio-github-ribbon img{display:block;width:100%;height:100%;border:0}
#biblio-github-ribbon:focus-visible{filter:brightness(1.35);outline:2px solid var(--accent);outline-offset:-3px}
#biblio-reader-tools{
 position:fixed;z-index:8;bottom:0;left:50%;transform:translateX(-50%);
 width:min(100%,360px);display:flex;gap:2px;align-items:center;
 padding:4px 5px calc(5px + env(safe-area-inset-bottom,0px));background:var(--paper);
 color:var(--ink);border:1px solid var(--line);border-bottom:0;border-radius:10px 10px 0 0;
 box-shadow:0 -4px 16px #0002;box-sizing:border-box
}
#biblio-reader-tools button{
 flex:1;min-width:0;min-height:44px;display:flex;align-items:center;justify-content:center;
 white-space:nowrap;font:15px Georgia,serif;color:var(--accent);
 padding:5px 2px;border:0;border-radius:5px;background:transparent;cursor:pointer
}
#biblio-reader-tools button:hover,#biblio-reader-tools button[aria-expanded=true]{background:var(--wash)}
#biblio-reader-tools button:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}
body:not(.home):not(.biblio-about){padding-bottom:var(--biblio-bottom-space)}
body.home #biblio-reader-tools,body.biblio-about #biblio-reader-tools{display:none}
body.quiet #biblio-reader-tools button:not(#focus){display:none}
body.quiet #biblio-reader-tools{width:min(100%,125px)}
body.quiet .unit{scroll-margin-top:calc(var(--biblio-bar-height) + 8px)}
#clearHistory{margin:8px 0 4px;color:var(--accent);font-size:14px}
#settings .biblio-toolbar-hint{display:none;font:12px/1.35 system-ui;color:var(--muted);margin:0}
#player{z-index:10;bottom:var(--biblio-bottom-space);max-height:min(60dvh,calc(100dvh - 120px))}
#settings{z-index:10;top:auto;bottom:calc(var(--biblio-bottom-space) + 8px);left:50%;right:auto;transform:translateX(-50%);max-height:calc(100dvh - 132px)}
@media(min-width:801px){
 html:is([data-tools=left],[data-tools=right]){--biblio-bottom-space:0px}
 html[data-tools=left] body:not(.home):not(.biblio-about){padding-left:var(--biblio-side-width)}
 html[data-tools=right] body:not(.home):not(.biblio-about){padding-right:var(--biblio-side-width)}
 html[data-tools=left] body:not(.home):not(.biblio-about) #biblio-sitebar{margin-left:calc(-1 * var(--biblio-side-width));width:calc(100% + var(--biblio-side-width))}
 html[data-tools=right] body:not(.home):not(.biblio-about) #biblio-sitebar{margin-right:calc(-1 * var(--biblio-side-width));width:calc(100% + var(--biblio-side-width))}
 html:is([data-tools=left],[data-tools=right]) #biblio-reader-tools{
  top:calc(var(--biblio-bar-height) + 12px);bottom:auto;left:auto;right:auto;transform:none;
  flex-direction:column;width:calc(var(--biblio-side-width) - 16px);max-height:calc(100dvh - 76px);
  padding:4px;overflow:auto;border:1px solid var(--line);border-radius:8px;box-shadow:0 3px 14px #0002
 }
 html[data-tools=left] #biblio-reader-tools{left:8px}
 html[data-tools=right] #biblio-reader-tools{right:8px}
 html:is([data-tools=left],[data-tools=right]) #biblio-reader-tools button{width:100%;flex:none}
 html:is([data-tools=left],[data-tools=right]) #settings{top:calc(var(--biblio-bar-height) + 12px);bottom:auto;transform:none;max-height:calc(100dvh - 80px)}
 html[data-tools=left] #settings{left:calc(var(--biblio-side-width) + 8px);right:auto}
 html[data-tools=right] #settings{right:calc(var(--biblio-side-width) + 8px);left:auto}
}
@media(max-width:800px){
 #settings .biblio-toolbar-hint{display:block}
 #biblio-sitebar #brand{font-size:20px}
 #biblio-github-ribbon{width:105px;height:105px}
}
@media(max-width:720px){
 :root{--biblio-bar-height:84px}
 #biblio-sitebar .biblio-sitebar-inner{flex-wrap:wrap;gap:0}
 #biblio-sitebar #brand{width:100%;text-align:center;font-size:19px;letter-spacing:.4px}
 #biblio-sitebar .biblio-nav-items{justify-content:center;gap:3px}
 #biblio-sitebar .biblio-nav-control{padding-inline:10px;font-size:16px}
 #biblio-github-ribbon{width:84px;height:84px}
}
@media(max-width:360px){
 #biblio-sitebar #brand{font-size:18px;letter-spacing:0}
 #biblio-sitebar .biblio-nav-control{padding-inline:8px;font-size:15px}
 #biblio-github-ribbon{width:72px;height:72px}
}
@media print{#biblio-sitebar,#biblio-reader-tools,#biblio-github-ribbon{display:none!important}body{padding:0!important}}
'''
SIMPLE_JS = '''<script id="biblio-direct-script">
(()=>{
 const menu=document.getElementById('biblio-saved-menu'), toggle=document.getElementById('library');
 const links=document.getElementById('biblio-saved-links'), position=document.getElementById('biblio-toolbar-position');
 const tools=document.getElementById('biblio-reader-tools');
 let pinned=false;
 function show(open){
  links.hidden=!open;toggle.setAttribute('aria-expanded',String(open));
  if(!open)pinned=false;
 }
 menu.addEventListener('pointerenter',e=>{if(e.pointerType==='mouse')show(true)});
 menu.addEventListener('pointerleave',e=>{
  if(e.pointerType==='mouse'&&!pinned&&!links.contains(document.activeElement))show(false);
 });
 toggle.addEventListener('click',()=>{if(pinned&&!links.hidden){show(false);return}pinned=true;show(true)});
 document.addEventListener('pointerdown',e=>{if(!menu.contains(e.target))show(false)});
 menu.addEventListener('focusout',e=>{if(e.relatedTarget&&!menu.contains(e.relatedTarget))show(false)});
 menu.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&!links.hidden){e.preventDefault();show(false);toggle.focus()}
 });
 links.addEventListener('click',e=>{
  const choice=e.target.closest('[data-shelf]');
  if(choice&&typeof openSaved==='function'){show(false);openSaved(choice.dataset.shelf)}
  else if(e.target.closest('a'))show(false);
 });
 window.addEventListener('hashchange',()=>show(false));
 if(position){
  function apply(value){
   if(!['left','right','bottom'].includes(value))value='bottom';
   document.documentElement.dataset.tools=value;position.value=value;
  }
  apply(document.documentElement.dataset.tools);
  position.addEventListener('change',()=>{
   apply(position.value);
   try{localStorage.setItem('biblio-toolbar-position',position.value)}catch{}
  });
  window.addEventListener('storage',e=>{if(e.key==='biblio-toolbar-position')apply(e.newValue)});
 }
 if(tools)tools.hidden=false;
 // From About, enter the actual reader's full-corpus search or selected saved shelf.
 const params=new URLSearchParams(location.search), destination=params.get('biblio-panel');
 const shelfName={saved:'marks',verses:'marks',words:'words',history:'historyTab'}[destination];
 const finder=document.getElementById('find');
 if(finder&&finder.tagName==='BUTTON'&&(destination==='search'||shelfName)){
  if(destination==='search')finder.click();
  else openSaved(shelfName);
  params.delete('biblio-panel');
  try{const url=new URL(location.href);url.search=params.toString();history.replaceState(null,'',url)}catch{}
 }
})();
</script>'''
TOOL_POSITION = '''<label>Toolbar position <select id="biblio-toolbar-position"><option value="bottom">Bottom</option><option value="left">Left</option><option value="right">Right</option></select></label><p class="biblio-toolbar-hint">Side positions apply on wider screens.</p>'''
CLEAR_HISTORY = '<button id="clearHistory" type="button" hidden>Clear history</button>'
SHELF_JS = '''function openPanel(find){closeSettings();$('searchBox').hidden=!find;$('tabs').hidden=find;$('clearHistory').hidden=true;$('ptitle').textContent=find?'Search':'Saved';list.replaceChildren();panel.showModal()}
function result(r,heading,text){
 let btn=el('button');btn.append(el('b',heading),document.createTextNode(text));btn.onclick=()=>{panel.close();go(r)};list.append(btn)
}
function shelf(id){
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
function openSaved(id='marks'){openPanel(false);shelf(id)}
for(let id of ['marks','words','historyTab'])$(id).onclick=()=>shelf(id)
$('clearHistory').onclick=()=>{
 if(db.recent.length&&confirm('Clear your reading history? Saved verses and words will be kept.')){
  db.recent=[];store();shelf('historyTab')
 }
}
$('find').onclick=()=>{openPanel(true);$('query').focus();search()}
'''

def with_shelf_actions(html):
    if 'function openSaved(' in html:
        return html
    pattern = re.compile(r"function openPanel\(find\)\{.*?\$\('find'\)\.onclick=\(\)=>\{openPanel\(true\);\$\('query'\)\.focus\(\);search\(\)\}\n", re.S)
    match = pattern.search(html)
    if not match or 'function shelf(' not in match[0] or 'db.recent' not in match[0]:
        raise ValueError("Unrecognized Saved and Search implementation; no files changed.")
    return html[:match.start()] + SHELF_JS + html[match.end():]

CONTENT_PAGES = {'about.html':'About', 'faq.html':'FAQ'}
RETIRED_PAGES = ('esperanto-101.html','bible-101.html')

def direct_sitebar(about=False, current_page=None):
    if about and current_page is None:
        current_page = 'about.html'
    content_links = '\n   '.join(
        f'<a class="biblio-nav-control" href="{filename}"'+(' aria-current="page"' if current_page == filename else '')+f'>{title}</a>'
        for filename,title in CONTENT_PAGES.items())
    choices = []
    for title,key,route in [('Verses','marks','verses'),('Words','words','words'),('History','historyTab','history')]:
        choices.append(f'<a href="index.html?biblio-panel={route}" data-shelf="{key}">{title}</a>')
    options = '\n    '.join(choices)
    return f'''<nav id="biblio-sitebar" aria-label="Site navigation">
 <div class="biblio-sitebar-inner">
  <a id="brand" href="index.html" lang="eo" aria-label="La Sankta Biblio home"><span aria-hidden="true">★</span> La Sankta Biblio</a>
  <div class="biblio-nav-items">
   <a id="biblio-read" class="biblio-nav-control" href="index.html#read">Read</a>
   {content_links}
   <div id="biblio-saved-menu">
    <button id="library" class="biblio-nav-control" type="button" aria-expanded="false" aria-controls="biblio-saved-links">Saved <span aria-hidden="true">▾</span></button>
    <div id="biblio-saved-links" hidden>
    {options}
    </div>
   </div>
   <a id="find" class="biblio-nav-control" href="index.html?biblio-panel=search" aria-label="Search" title="Search"><span class="biblio-search-icon" aria-hidden="true"></span></a>
  </div>
 </div>
</nav>
'''

def direct_reader(html):
    if 'id="biblio-direct-script"' in html:
        return html
    current_nav = re.search(r'<nav id="biblio-sitebar"[^>]*>.*?</nav>', html, re.S)
    current_tools = re.search(r'<nav id="biblio-reader-tools"[^>]*>.*?</nav>', html, re.S)
    old_nav = current_nav or NAV.search(html)
    if old_nav is None:
        raise ValueError("Unrecognized Biblio navigation; no files changed.")
    controls = (current_tools or old_nav)[0]
    buttons = [m[0] for m in re.finditer(r'<button\b[^>]*>.*?</button>', controls, re.I | re.S)
               if not any(f'id="{key}"' in m[0] for key in ('find','library','biblio-menu-toggle'))]
    if not all(any(f'id="{key}"' in b for b in buttons) for key in ('listen','focus','settingsButton')):
        raise ValueError("Incomplete reading controls; no files changed.")
    replacement = direct_sitebar() + '<nav id="biblio-reader-tools" aria-label="Reading tools" hidden>\n ' + ''.join(buttons) + '\n</nav>'
    edits = [(old_nav.start(),old_nav.end(),replacement)]
    if current_tools:
        edits.append((current_tools.start(),current_tools.end(),''))
    ribbon = re.search(r'<a id="biblio-github-ribbon"[^>]*>.*?</a>', html, re.S)
    if ribbon:
        edits.append((ribbon.start(),ribbon.end(),''))
    for start,end,repl in sorted(edits,reverse=True):
        html=html[:start]+repl+html[end:]
    html=html.replace('\n'+NAV_CSS,'',1).replace('\n'+SITE_CSS,'',1)
    # Also handle previously deployed formatting of the universal stylesheet.
    if '/* Biblio universal navigation and movable tools */' in html:
        html,n=re.subn(r'/\* Biblio universal navigation and movable tools \*/.*?@media print\{#biblio-sitebar,#biblio-reader-tools,#biblio-github-ribbon\{display:none!important\}body\{padding:0!important\}\}\n?', '', html, count=1, flags=re.S)
        if n!=1:
            raise ValueError("Unrecognized previous navigation stylesheet; no files changed.")
    html=re.sub(r'<script id="biblio-(?:nav|universal)-script">.*?</script>', '', html, flags=re.S)
    if 'id="biblio-toolbar-init"' not in html:
        html=html.replace('<style>',TOOL_BOOT+'<style>',1)
    html=html.replace('</style>','\n'+SIMPLE_CSS+'</style>',1)
    settings=re.search(r'<section id="settings"[^>]*>.*?</section>',html,re.S)
    if not settings:
        raise ValueError("Unrecognized reading settings; no files changed.")
    if 'id="biblio-toolbar-position"' not in settings[0]:
        html=html[:settings.end()-len('</section>')]+TOOL_POSITION+html[settings.end()-len('</section>'):]
    if 'id="clearHistory"' not in html:
        tabs=re.search(r'<div id="tabs"[^>]*>.*?</div>',html,re.S)
        if not tabs:
            raise ValueError("Unrecognized Saved tabs; no files changed.")
        html=html[:tabs.end()]+CLEAR_HISTORY+html[tabs.end():]
    html=with_shelf_actions(html)
    return html.replace('</body>',SIMPLE_JS+'</body>',1)

def same_footer(about,reader):
    footer=re.search(r'<footer id="biblio-footer"[^>]*>.*?</footer>',reader,re.S)
    if not footer:
        raise ValueError("Reader acknowledgement footer not found; no files changed.")
    result,n=FOOTER.subn(lambda _:footer[0],about,count=1)
    if n!=1:
        raise ValueError("About acknowledgement footer not found; no files changed.")
    return result

# The two bookmark types share the existing local storage record. Older verse
# bookmarks remain strings in marks; afterMarks is an independent list.
BOOKMARK_CSS = """/* Biblio bookmarks */
.bookmark-actions{
 display:flex;flex-wrap:wrap;align-items:center;justify-content:flex-end;
 gap:2px 12px;margin-top:5px
}
.bookmark-actions button{
 display:inline-flex;align-items:center;gap:5px;padding:3px 6px;
 min-height:34px;max-width:100%;border:1px solid transparent;
 border-radius:4px;background:transparent;color:var(--muted);
 font:12px/1.3 system-ui;text-align:start;scroll-margin-block:90px 70px
}
.bookmark-actions button::before{
 content:"";display:inline-block;flex:none;width:10px;height:14px;
 background:currentColor;clip-path:polygon(0 0,100% 0,100% 100%,50% 72%,0 100%,0 0,18% 13%,18% 73%,50% 55%,82% 73%,82% 13%,18% 13%)
}
.bookmark-actions button[aria-pressed="true"]{color:var(--accent);background:var(--wash);border-color:var(--line);font-weight:600}
.bookmark-actions button[aria-pressed="true"]::before{clip-path:polygon(0 0,100% 0,100% 100%,50% 72%,0 100%)}
.bookmark-actions button:hover,.bookmark-actions button:focus-visible{color:var(--accent);border-color:var(--accent)}
.bookmark-entry{display:flex;align-items:stretch;gap:6px}
#results .bookmark-entry .bookmark-open{flex:1;min-width:0;overflow-wrap:anywhere}
#results .bookmark-entry .bookmark-remove{width:auto;flex:none;align-self:center;text-align:center;font-size:12px;min-height:36px}
@media print{.bookmark-actions{display:none!important}}
"""

BOOKMARK_JS = """function hasBookmark(ref,after){return db[after?'afterMarks':'marks'].includes(ref)}
function paintBookmark(button,ref,after,menu=false){
 const on=hasBookmark(ref,after)
 button.setAttribute('aria-pressed',String(on))
 button.setAttribute('aria-label',(on?'Remove':'Save')+' bookmark '+(after?'after ':'on ')+label(ref))
 button.textContent=menu?(on?'Remove':'Save')+(after?' bookmark after verse':' verse bookmark'):(on?(after?'Place saved':'Verse saved'):(after?'Bookmark after':'Bookmark verse'))
}
function toggleBookmark(ref,after){
 const field=after?'afterMarks':'marks'
 db[field]=hasBookmark(ref,after)?db[field].filter(r=>r!==ref):[ref,...db[field]]
 store()
 for(const button of $('interlinear').querySelectorAll('[data-bookmark-ref]')){
  if(button.dataset.bookmarkRef===ref)paintBookmark(button,ref,button.dataset.bookmarkKind==='after')
 }
}
function bookmarkActions(v){
 const row=el('div',undefined,'bookmark-actions')
 for(const after of [false,true]){
  const button=el('button',undefined,after?'bookmark-between':'bookmark-verse')
  button.type='button';button.dataset.bookmarkRef=v.ref;button.dataset.bookmarkKind=after?'after':'verse'
  paintBookmark(button,v.ref,after)
  button.onclick=()=>toggleBookmark(v.ref,after)
  row.append(button)
 }
 return row
}
function goBookmark(ref,after){
 go(ref)
 if(after){
  const unit=$('interlinear').children[+ref.split(':')[1]-1]
  unit?.querySelector('.bookmark-between')?.scrollIntoView({block:'center'})
 }
}
function bookmarkResult(verse,after){
 const ref=verse.ref,row=el('div',undefined,'bookmark-entry'),open=el('button',undefined,'bookmark-open'),remove=el('button','Remove','bookmark-remove')
 open.type=remove.type='button'
 open.append(el('b',(after?'After ':'')+label(ref)),document.createTextNode(verse.text))
 open.onclick=()=>{panel.close();goBookmark(ref,after)}
 remove.setAttribute('aria-label','Remove bookmark '+(after?'after ':'on ')+label(ref))
 remove.onclick=()=>{toggleBookmark(ref,after);shelf('marks')}
 row.append(open,remove);list.append(row)
}
"""

BOOKMARK_MENU_OLD = """ let on=db.marks.includes(v.ref)
 $('bookmark').textContent=on?'Remove bookmark':'Bookmark'
 $('bookmark').onclick=()=>{db.marks=on?db.marks.filter(r=>r!==v.ref):[v.ref,...db.marks];store();$('verseActions').close()}
"""
BOOKMARK_MENU = """ for(const after of [false,true]){
  const button=$(after?'bookmarkAfter':'bookmark')
  paintBookmark(button,v.ref,after,true)
  button.onclick=()=>{toggleBookmark(v.ref,after);$('verseActions').close()}
 }
"""
BOOKMARK_SHELF = """function shelf(id){
 list.replaceChildren()
 for(const tab of ['marks','words','historyTab'])$(tab).setAttribute('aria-pressed',String(id===tab))
 const clear=$('clearHistory');clear.hidden=id!=='historyTab';clear.disabled=!db.recent.length
 if(id==='words'){
  for(const t of db.words){if(groups.get(t.ref.split(':')[0])?.[+t.ref.split(':')[1]-1])result(t.ref,t.word+' · '+t.en,label(t.ref))}
 }else if(id==='marks'){
  for(const [refs,after] of [[db.marks,false],[db.afterMarks,true]]){
   for(const ref of refs){
    const verse=groups.get(ref.split(':')[0])?.[+ref.split(':')[1]-1]
    if(verse)bookmarkResult(verse,after)
   }
  }
 }else{
  for(const ref of db.recent.map(k=>k+':1')){
   const verse=groups.get(ref.split(':')[0])?.[+ref.split(':')[1]-1]
   if(verse)result(ref,label(ref),verse.text)
  }
 }
 if(!list.children.length)list.textContent=id==='marks'?'Bookmark a verse, or save your place just after it.':id==='words'?'Tap a word to save it here.':'No reading history.'
}
"""
BOOKMARK_INIT = "if(!Array.isArray(db.afterMarks))db.afterMarks=[]\n"
BOOKMARK_BUTTON = '<button id="bookmarkAfter" type="button"></button>'
BOOKMARK_RENDER = "unit.append(line,english);if(target.id==='interlinear')unit.append(bookmarkActions(v));target.append(unit)"

def replace_bookmark_part(source, old, new, description):
    if source.count(old) != 1:
        raise ValueError(f"Unrecognized {description}; no files changed.")
    return source.replace(old, new, 1)

# Convert previously saved between-verse positions to their reference verse.
# That makes removal of the redundant control non-destructive and idempotent.
VERSE_BOOKMARK_INIT = """if(!Array.isArray(db.marks))db.marks=[]
if(Object.prototype.hasOwnProperty.call(db,'afterMarks')){
 db.marks=[...new Set([...db.marks,...(Array.isArray(db.afterMarks)?db.afterMarks:[])])]
 delete db.afterMarks
 try{localStorage.setItem('learn10',JSON.stringify(db))}catch{}
}
"""
VERSE_BOOKMARK_JS = """function hasBookmark(ref){return db.marks.includes(ref)}
function paintBookmark(button,ref,menu=false){
 const on=hasBookmark(ref)
 button.setAttribute('aria-pressed',String(on))
 button.setAttribute('aria-label',(on?'Remove':'Save')+' bookmark on '+label(ref))
 button.textContent=menu?(on?'Remove verse bookmark':'Bookmark verse'):(on?'Verse saved':'Bookmark verse')
}
function toggleBookmark(ref){
 db.marks=hasBookmark(ref)?db.marks.filter(r=>r!==ref):[ref,...db.marks]
 store()
 for(const button of $('interlinear').querySelectorAll('[data-bookmark-ref]')){
  if(button.dataset.bookmarkRef===ref)paintBookmark(button,ref)
 }
}
function bookmarkActions(v){
 const row=el('div',undefined,'bookmark-actions'),button=el('button',undefined,'bookmark-verse')
 button.type='button';button.dataset.bookmarkRef=v.ref
 paintBookmark(button,v.ref)
 button.onclick=()=>toggleBookmark(v.ref)
 row.append(button)
 return row
}
function bookmarkResult(verse){
 const ref=verse.ref,row=el('div',undefined,'bookmark-entry'),open=el('button',undefined,'bookmark-open'),remove=el('button','Remove','bookmark-remove')
 open.type=remove.type='button'
 open.append(el('b',label(ref)),document.createTextNode(verse.text))
 open.onclick=()=>{panel.close();go(ref)}
 remove.setAttribute('aria-label','Remove bookmark on '+label(ref))
 remove.onclick=()=>{toggleBookmark(ref);shelf('marks')}
 row.append(open,remove);list.append(row)
}
"""
VERSE_BOOKMARK_MENU = """ const button=$('bookmark')
 paintBookmark(button,v.ref,true)
 button.onclick=()=>{toggleBookmark(v.ref);$('verseActions').close()}
"""
VERSE_BOOKMARK_SHELF = """function shelf(id){
 list.replaceChildren()
 for(const tab of ['marks','words','historyTab'])$(tab).setAttribute('aria-pressed',String(id===tab))
 const clear=$('clearHistory');clear.hidden=id!=='historyTab';clear.disabled=!db.recent.length
 if(id==='words'){
  for(const t of db.words){if(groups.get(t.ref.split(':')[0])?.[+t.ref.split(':')[1]-1])result(t.ref,t.word+' · '+t.en,label(t.ref))}
 }else if(id==='marks'){
  for(const ref of db.marks){
   const verse=groups.get(ref.split(':')[0])?.[+ref.split(':')[1]-1]
   if(verse)bookmarkResult(verse)
  }
 }else{
  for(const ref of db.recent.map(k=>k+':1')){
   const verse=groups.get(ref.split(':')[0])?.[+ref.split(':')[1]-1]
   if(verse)result(ref,label(ref),verse.text)
  }
 }
 if(!list.children.length)list.textContent=id==='marks'?'Bookmark a verse to save it here.':id==='words'?'Tap a word to save it here.':'No reading history.'
}
"""

def with_bookmark_logic(source):
    if 'function hasBookmark(ref){' in source:
        return source
    if 'function hasBookmark(ref,after)' in source:
        source = replace_bookmark_part(source, 'let db={marks:[],afterMarks:[],words:[],recent:[]}', 'let db={marks:[],words:[],recent:[]}', 'bookmark storage')
        source = replace_bookmark_part(source, BOOKMARK_INIT, VERSE_BOOKMARK_INIT, 'previous bookmark initialization')
        source = replace_bookmark_part(source, BOOKMARK_JS, VERSE_BOOKMARK_JS, 'previous bookmark controls')
        source = replace_bookmark_part(source, BOOKMARK_MENU, VERSE_BOOKMARK_MENU, 'previous verse menu')
    else:
        source = replace_bookmark_part(source, "try{Object.assign(db,JSON.parse(localStorage.getItem('learn10')||'{}'))}catch{}\n", "try{Object.assign(db,JSON.parse(localStorage.getItem('learn10')||'{}'))}catch{}\n"+VERSE_BOOKMARK_INIT, 'bookmark storage loading')
        source = replace_bookmark_part(source, BOOKMARK_MENU_OLD, VERSE_BOOKMARK_MENU, 'verse bookmark dialog')
        source = replace_bookmark_part(source, 'function verseMenu(v){', VERSE_BOOKMARK_JS+'function verseMenu(v){', 'verse menu')
    source, n = re.subn(r'function shelf\(id\)\{.*?(?=function openSaved\()', lambda _: VERSE_BOOKMARK_SHELF, source, count=1, flags=re.S)
    if n != 1:
        raise ValueError("Unrecognized Saved bookmark list; no files changed.")
    return source

def with_bookmarks(html):
    html = with_bookmark_logic(html)
    if 'id="bookmarkAfter"' in html:
        html = replace_bookmark_part(html, ' '+BOOKMARK_BUTTON, '', 'redundant bookmark dialog control')
    if BOOKMARK_RENDER not in html:
        html = replace_bookmark_part(html, 'unit.append(line,english);target.append(unit)', BOOKMARK_RENDER, 'interlinear verse rendering')
    if '/* Biblio bookmarks */' not in html:
        html = html.replace('</style>', '\n'+BOOKMARK_CSS+'</style>', 1)
    return html

START_OLD = """ $('resume').hidden=!last
 if(last){
  $('resume').textContent='Continue reading · '+label(last.ref)+' →'
  $('resume').onclick=()=>go(last.ref)
 }
"""
START_NEW = """ $('resume').hidden=false
 $('resume').classList.toggle('is-start',!last)
 if(last){
  $('resume').textContent='Continue reading · '+label(last.ref)+' →'
  $('resume').onclick=()=>go(last.ref)
 }else{
  $('resume').textContent='Start reading'
  $('resume').onclick=()=>openChapter('JOH 1')
 }
"""
START_CSS = """/* Biblio first-visit reading button */
#home #resume.is-start{background:var(--menu);color:var(--menu-title);border:1px solid var(--menu-line);border-radius:5px;padding:6px 16px;min-height:44px;font:small-caps 18px Georgia,serif}
"""
# All six direct navigation options fit on one row on wide displays; on
# phones the brand sits above a compact three-column grid.
CONTENT_NAV_CSS = """/* Biblio content page navigation */
#biblio-sitebar .biblio-sitebar-inner{gap:clamp(12px,2vw,30px);width:min(100%,1100px)}
#biblio-sitebar .biblio-nav-items{gap:2px;min-width:0}
#biblio-sitebar .biblio-nav-control{padding-inline:9px;letter-spacing:.25px}
#interlinear .unit{scroll-margin-top:calc(var(--biblio-bar-height) + 12px)}
@media(max-width:1100px){
 :root{--biblio-bar-height:84px}
 #biblio-sitebar .biblio-sitebar-inner{flex-wrap:wrap;gap:0}
 #biblio-sitebar #brand{width:100%;text-align:center;font-size:20px}
 #biblio-sitebar .biblio-nav-items{justify-content:center;flex-wrap:wrap}
}
@media(max-width:560px){
 :root{--biblio-bar-height:112px}
 #biblio-sitebar #brand{font-size:18px;line-height:1.5}
 #biblio-sitebar .biblio-nav-items{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));width:100%;gap:1px}
 #biblio-sitebar .biblio-nav-control{min-height:36px;width:100%;padding:3px 4px;font-size:15px;letter-spacing:0}
 #biblio-github-ribbon{width:54px;height:54px}
}
"""
SHARED_HEADER_CSS = """/* Biblio shared header */
:root{--biblio-bar-height:56px;scrollbar-gutter:stable}
#biblio-sitebar{
 box-sizing:border-box;height:var(--biblio-bar-height);min-height:var(--biblio-bar-height);
 padding:3px clamp(10px,2.5vw,26px);background:linear-gradient(100deg,#053723,#096641 50%,#053b27);color:#fffefa;
 --menu-ink:#fffefa;--star:#fffefa;--menu-line:#c6ac70;
 font:16px/1.2 Georgia,serif
}
html[data-theme=burgundy] #biblio-sitebar{
 background:linear-gradient(100deg,#39101b,#711f2d 50%,#40101b);color:#ffe6af;
 --menu-ink:#fff1d2;--star:#efc478;--menu-line:#d6a65b
}
#biblio-sitebar .biblio-sitebar-inner{
 display:flex;align-items:center;justify-content:space-between;flex-wrap:nowrap;gap:12px;width:100%;max-width:none
}
#biblio-sitebar #brand{
 width:auto;text-align:left;flex:none;white-space:nowrap;letter-spacing:.35px;font:small-caps 22px/1.2 Georgia,serif;text-decoration:none
}
#biblio-sitebar .biblio-nav-items{display:flex;align-items:center;justify-content:flex-end;flex-wrap:nowrap;gap:3px;min-width:0}
#biblio-sitebar .biblio-nav-control{
 box-sizing:border-box;min-height:44px;height:44px;width:auto;padding:0 12px;margin:0;
 font:small-caps 17px/1.2 Georgia,serif;letter-spacing:.2px;white-space:nowrap;text-decoration:none;overflow-wrap:normal
}
#biblio-sitebar .biblio-nav-control[aria-current=page]:not(:hover):not(:focus-visible){background:transparent}
#biblio-sitebar #find{width:44px;flex:none;padding:0}
.biblio-search-icon{
 position:relative;display:block;flex:none;width:15px;height:15px;border:2px solid currentColor;border-radius:50%;margin:0 3px 3px 0
}
.biblio-search-icon::after{
 content:"";position:absolute;width:8px;height:2px;right:-6px;bottom:-3px;transform:rotate(45deg);background:currentColor;border-radius:1px
}
#biblio-saved-links :is(a,button){font:17px/1.25 Georgia,serif;box-sizing:border-box}
#biblio-github-ribbon{top:var(--biblio-bar-height);z-index:14}
#interlinear .unit{scroll-margin-top:calc(var(--biblio-bar-height) + 12px)}
@media(max-width:650px){
 :root{--biblio-bar-height:86px}
 #biblio-sitebar{padding:2px 10px}
 #biblio-sitebar .biblio-sitebar-inner{flex-direction:column;gap:0}
 #biblio-sitebar #brand{width:100%;text-align:center;font:small-caps 20px/1.3 Georgia,serif}
 #biblio-sitebar .biblio-nav-items{width:100%;justify-content:space-between;gap:1px}
 #biblio-sitebar .biblio-nav-control{padding-inline:8px;font:small-caps 16px/1.2 Georgia,serif;letter-spacing:0}
 #biblio-github-ribbon{width:80px;height:80px}
}
@media(max-width:360px){
 #biblio-sitebar .biblio-nav-control{padding-inline:5px;font-size:15px}
 #biblio-github-ribbon{width:65px;height:65px}
}
"""

CENTERED_HEADER_CSS = """/* Biblio centered shared header */
:root{--biblio-bar-height:56px;scrollbar-gutter:stable}
#biblio-sitebar{
 box-sizing:border-box;height:var(--biblio-bar-height);min-height:var(--biblio-bar-height);
 padding:3px clamp(10px,2.5vw,26px);background:linear-gradient(100deg,#053723,#096641 50%,#053b27);color:#fffefa;
 --menu-ink:#fffefa;--star:#fffefa;--menu-line:#c6ac70;
 font:16px/1.2 Georgia,serif
}
html[data-theme=burgundy] #biblio-sitebar{
 background:linear-gradient(100deg,#39101b,#711f2d 50%,#40101b);color:#ffe6af;
 --menu-ink:#fff1d2;--star:#efc478;--menu-line:#d6a65b
}
#biblio-sitebar .biblio-sitebar-inner{
 display:flex;align-items:center;justify-content:center;flex-wrap:nowrap;gap:clamp(14px,2.5vw,28px);width:max-content;max-width:100%
}
#biblio-sitebar #brand{
 width:auto;text-align:left;flex:none;white-space:nowrap;letter-spacing:.35px;font:small-caps 22px/1.2 Georgia,serif;text-decoration:none
}
#biblio-sitebar .biblio-nav-items{display:flex;align-items:center;justify-content:center;flex-wrap:nowrap;gap:3px;min-width:0}
#biblio-sitebar .biblio-nav-control{
 box-sizing:border-box;min-height:44px;height:44px;width:auto;padding:0 12px;margin:0;
 font:small-caps 17px/1.2 Georgia,serif;letter-spacing:.2px;white-space:nowrap;text-decoration:none;overflow-wrap:normal
}
#biblio-sitebar .biblio-nav-control[aria-current=page]:not(:hover):not(:focus-visible){background:transparent}
#biblio-sitebar #find{width:44px;flex:none;padding:0}
.biblio-search-icon{
 position:relative;display:block;flex:none;width:15px;height:15px;border:2px solid currentColor;border-radius:50%;margin:0 3px 3px 0
}
.biblio-search-icon::after{
 content:"";position:absolute;width:8px;height:2px;right:-6px;bottom:-3px;transform:rotate(45deg);background:currentColor;border-radius:1px
}
#biblio-saved-links :is(a,button){font:17px/1.25 Georgia,serif;box-sizing:border-box}
#biblio-github-ribbon{top:var(--biblio-bar-height);z-index:14}
#interlinear .unit{scroll-margin-top:calc(var(--biblio-bar-height) + 12px)}
@media(max-width:650px){
 :root{--biblio-bar-height:86px}
 #biblio-sitebar{padding:2px 10px}
 #biblio-sitebar .biblio-sitebar-inner{flex-direction:column;gap:0;width:100%}
 #biblio-sitebar #brand{width:100%;text-align:center;font:small-caps 20px/1.3 Georgia,serif}
 #biblio-sitebar .biblio-nav-items{width:auto;max-width:100%;justify-content:center;gap:1px}
 #biblio-sitebar .biblio-nav-control{padding-inline:8px;font:small-caps 16px/1.2 Georgia,serif;letter-spacing:0}
 #biblio-github-ribbon{width:80px;height:80px}
}
@media(max-width:360px){
 #biblio-sitebar .biblio-nav-control{padding-inline:5px;font-size:15px}
 #biblio-github-ribbon{width:65px;height:65px}
}
"""

SEARCH_HANDLER_OLD = "$('find').onclick=()=>{openPanel(true);$('query').focus();search()}"
SEARCH_HANDLER_NEW = "$('find').onclick=e=>{e?.preventDefault();openPanel(true);$('query').focus();search()}"
SHARED_HEADER_JS = (SIMPLE_JS
 .replace("if(choice&&typeof openSaved==='function'){show(false);openSaved(choice.dataset.shelf)}",
          "if(choice&&typeof openSaved==='function'){e.preventDefault();show(false);openSaved(choice.dataset.shelf)}")
 .replace(" if(tools)tools.hidden=false;", """ if(tools){
  tools.hidden=false;
  document.getElementById('biblio-read').addEventListener('click',e=>{
   e.preventDefault();resumeReading()
  });
  document.getElementById('brand').addEventListener('click',e=>{
   e.preventDefault();
   if(location.hash){const url=new URL(location.href);url.hash='';history.pushState(null,'',url)}
   showHome();window.scrollTo(0,0)
  });
 }else if(location.protocol!=='file:'&&'serviceWorker' in navigator){
  navigator.serviceWorker.register('sw.js',{updateViaCache:'none'}).then(r=>r.update()).catch(()=>{})
 }""")
 .replace("if(finder&&finder.tagName==='BUTTON'&&(destination==='search'||shelfName))",
          "if(finder&&typeof openSaved==='function'&&(destination==='search'||shelfName))"))
READ_LAST_OLD = """ const last=$('verse').value!==''&&$('verse').value!=null?current():keys.includes(saved.key)?groups.get(key)[Number(saved.verse)||0]:null
"""
READ_LAST_NEW = """ const last=lastReadingVerse()
"""
READ_HELPERS = """// Use the existing verse selection, or a saved reading position from a previous visit.
function lastReadingVerse(){
 const selected=$('verse').value
 if(selected!==''&&selected!=null){
  const verse=groups.get(key)?.[Number(selected)]
  if(verse)return verse
 }
 if(keys.includes(saved.key)&&saved.verse!==''&&saved.verse!=null)return groups.get(saved.key)?.[Number(saved.verse)]||null
 return null
}
function resumeReading(){
 const last=lastReadingVerse()
 if(last)go(last.ref)
 else openChapter('JOH 1')
}
"""
READ_HASH_OLD = """  if(location.hash==='#read'){
   const v=current()
   if(v)go(v.ref)
   else openChapter(key)
  }else showHome()
"""
READ_HASH_NEW = """  if(location.hash==='#read')resumeReading()
  else showHome()
"""
READ_INITIAL_OLD = """else {
 render()
 if(Number(saved.verse)>0&&Number(saved.verse)<groups.get(key).length){$('verse').value=saved.verse;$('verse').onchange()}
}
"""
READ_INITIAL_NEW = """else resumeReading()
"""
def with_read_route(source):
    if 'function resumeReading(){' in source:
        return source
    source=replace_bookmark_part(source,READ_LAST_OLD,READ_LAST_NEW,'last reading position')
    source=replace_bookmark_part(source,'function showHome(){',READ_HELPERS+'function showHome(){','home reading helper')
    source=replace_bookmark_part(source,READ_HASH_OLD,READ_HASH_NEW,'reader hash navigation')
    source=replace_bookmark_part(source,READ_INITIAL_OLD,READ_INITIAL_NEW,'direct Read navigation')
    return source

def with_search_link(source):
    if SEARCH_HANDLER_NEW in source:
        return source
    return replace_bookmark_part(source,SEARCH_HANDLER_OLD,SEARCH_HANDLER_NEW,'Search link handler')

def with_start_reading(source):
    if 'classList.toggle(\'is-start\'' not in source:
        source = replace_bookmark_part(source, START_OLD, START_NEW, 'home reading shortcut')
    return source

def with_content_nav(html, page=None):
    nav=re.search(r'<nav id="biblio-sitebar"[^>]*>.*?</nav>',html,re.S)
    if nav is None:
        raise ValueError("Missing site navigation; no files changed.")
    html=html[:nav.start()]+direct_sitebar(about=page is not None,current_page=page).rstrip()+html[nav.end():]
    html=html.replace('\n'+CONTENT_NAV_CSS,'',1)
    html=html.replace('\n'+SHARED_HEADER_CSS,'',1)
    if '/* Biblio centered shared header */' not in html:
        html=html.replace('</style>', '\n'+CENTERED_HEADER_CSS+'</style>',1)
    script=re.search(r'<script id="biblio-direct-script">.*?</script>',html,re.S)
    if not script:
        raise ValueError("Missing shared navigation script; no files changed.")
    html=html[:script.start()]+SHARED_HEADER_JS+html[script.end():]
    return html

TAGLINE = "Learn Esperanto as you learn the Bible"
TAGLINE_MARKUP_OLD = '<div class="editions"><span id="londona">Londona Biblio</span><span id="edition"></span></div>'
TAGLINE_MARKUP = '<div class="editions"><span id="biblio-tagline" hidden>'+TAGLINE+'</span><span id="londona" hidden>Londona Biblio</span><span id="edition" hidden></span></div>'
TAGLINE_SETTINGS_OLD = """$('bookTitle').textContent=names[key.split(' ')[0]];
$('londona').hidden=english;
$('edition').hidden=esperanto;"""
TAGLINE_SETTINGS = """const isHome=document.body.classList.contains('home');
$('bookTitle').textContent=isHome?'La Sankta Biblio':names[key.split(' ')[0]];
$('biblio-tagline').hidden=!isHome;
$('londona').hidden=isHome||english;
$('edition').hidden=isHome||esperanto;"""
TAGLINE_HOME_OLD = """ $('bookTitle').textContent='La Sankta Biblio'
 $('londona').hidden=$('edition').hidden=false
"""
TAGLINE_HOME = """ $('bookTitle').textContent='La Sankta Biblio'
 $('biblio-tagline').hidden=false
 $('londona').hidden=$('edition').hidden=true
"""
def with_home_tagline(source):
    if TAGLINE_HOME not in source:
        source=replace_bookmark_part(source,TAGLINE_HOME_OLD,TAGLINE_HOME,'homepage subtitle')
    return source

def with_tagline(html):
    if 'id="biblio-tagline"' not in html:
        html=replace_bookmark_part(html,TAGLINE_MARKUP_OLD,TAGLINE_MARKUP,'subtitle markup')
    if TAGLINE_SETTINGS not in html:
        html=replace_bookmark_part(html,TAGLINE_SETTINGS_OLD,TAGLINE_SETTINGS,'chapter subtitle logic')
    return with_home_tagline(html)

# This published snapshot is independently sourced from eBible's USFX notes.
# It stays separate from the Scripture JSON and is embedded for offline reading.
WEB_NOTES_FILE = 'web-footnotes.json'
WEB_NOTES_CSS = """/* Biblio published WEB footnotes */
.web-footnotes{margin:.4rem 0 0;color:var(--muted);font:clamp(12px,calc(var(--english) * .8),16px)/1.5 system-ui,sans-serif;overflow-wrap:anywhere}
.web-footnote{margin:.28rem 0}
.web-footnote strong{font-weight:600}
.noEnglish .web-footnotes{display:none!important}
"""
WEB_NOTES_JS = """function webFootnoteList(v){
 const notes=WEB_FOOTNOTES[v.ref]
 if(!notes||!notes.length)return null
 const box=el('div',undefined,'web-footnotes')
 box.lang='en'
 for(const note of notes){
  const p=el('p',undefined,'web-footnote')
  const title=note.sourceRef.endsWith(':0')?'WEB heading footnote':note.sourceRef!==(v.webRef||v.ref)?'WEB footnote ('+note.sourceRef.split(' ')[1]+')':'WEB footnote'
  p.append(el('strong',title+': '),document.createTextNode(note.text))
  box.append(p)
 }
 return box
}
"""
WEB_NOTE_RENDER = """\nif(useWeb){
 const footnotes=webFootnoteList(v)
 if(footnotes)english.after(footnotes)
}
"""
WEB_NOTE_MODAL_OLD = """ const button=$('bookmark')
 paintBookmark(button,v.ref,true)"""
WEB_NOTE_MODAL_NEW = """ const webNoteReveal=$('webNoteReveal')
 webNoteReveal.replaceChildren()
 if($('translation').value==='web'){
  const footnotes=webFootnoteList(v)
  if(footnotes)webNoteReveal.append(footnotes)
 }
 const button=$('bookmark')
 paintBookmark(button,v.ref,true)"""
WEB_NOTE_DIALOG_OLD = '<p id="reveal" lang="en"></p></dialog>'
WEB_NOTE_DIALOG_NEW = '<p id="reveal" lang="en"></p><div id="webNoteReveal"></div></dialog>'

def load_web_footnotes():
    data=json.loads(Path(__file__).resolve().with_name(WEB_NOTES_FILE).read_text(encoding='utf-8'))
    notes=data.get('notes',{})
    if (data.get('version')!=1 or data.get('footnoteCount')!=1231
            or len(notes)!=data.get('verseCount') or sum(map(len,notes.values()))!=1231):
        raise ValueError("Invalid published WEB footnote snapshot.")
    for ref,group in notes.items():
        if not re.fullmatch(r'[1-3A-Z]{3} \d+:\d+',ref) or not group:
            raise ValueError(f"Invalid footnote reference {ref}.")
        for note in group:
            if not re.fullmatch(r'[1-3A-Z]{3} \d+:\d+',note['sourceRef']) or not isinstance(note['text'],str) or not note['text']:
                raise ValueError(f"Invalid footnote at {ref}.")
    return notes

def with_footnotes(html):
    notes=load_web_footnotes()
    data=json.dumps(notes,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
    script='<script id="biblio-web-footnotes">const WEB_FOOTNOTES='+data+';</script>'
    if 'id="biblio-web-footnotes"' in html:
        html,n=re.subn(r'<script id="biblio-web-footnotes">.*?</script>',lambda _:script,html,count=1,flags=re.S)
        if n!=1:raise ValueError("Unrecognized WEB footnote data.")
    else:
        html=replace_bookmark_part(html,'</head>',script+'</head>','footnote data location')
    if 'function webFootnoteList(v)' not in html:
        html=replace_bookmark_part(html,'function renderVerses(verses,target){',WEB_NOTES_JS+'function renderVerses(verses,target){','footnote renderer')
    if WEB_NOTE_RENDER not in html:
        html=replace_bookmark_part(html,BOOKMARK_RENDER,BOOKMARK_RENDER+WEB_NOTE_RENDER,'inline footnote placement')
    if WEB_NOTE_DIALOG_NEW not in html:
        html=replace_bookmark_part(html,WEB_NOTE_DIALOG_OLD,WEB_NOTE_DIALOG_NEW,'verse dialog footnotes')
    if WEB_NOTE_MODAL_NEW not in html:
        html=replace_bookmark_part(html,WEB_NOTE_MODAL_OLD,WEB_NOTE_MODAL_NEW,'verse dialog footnote renderer')
    # Always keep this stylesheet last, including when migrating older navigation.
    html=html.replace('\n'+WEB_NOTES_CSS,'',1)
    return html.replace('</style>','\n'+WEB_NOTES_CSS+'</style>',1)

STATIC_NOTE_CSS = """/* Biblio published WEB footnotes */
.web-footnotes{display:block;margin:.4em 0 0;gap:0;color:var(--sub);font:.83em/1.5 system-ui,sans-serif;overflow-wrap:anywhere}
.web-footnotes p{margin:.28em 0}
.web-footnotes strong{font:inherit;font-weight:600;color:inherit;letter-spacing:0;margin:0}
"""
def static_footnote_html(ref,notes):
    source=({f'ROM 16:{i}':f'ROM 14:{i-1}' for i in range(25,28)}).get(ref,ref)
    lines=[]
    for n in notes.get(ref,[]):
        nref=n['sourceRef']
        label='WEB heading footnote' if nref.endswith(':0') else 'WEB footnote'+(' ('+nref.split(' ')[1]+')' if nref!=source else '')
        lines.append('<p class="web-footnote"><strong>'+escape_html(label)+': </strong>'+escape_html(n['text'])+'</p>')
    return '<div class="web-footnotes" lang="en">'+''.join(lines)+'</div>' if lines else ''

def with_static_footnotes(html,chapter,notes):
    required={ref for ref in notes if ref.split(':')[0]==chapter}
    if not required:return html
    seen=set()
    def section(match):
        block=match[0]
        verse=re.match(r'<section><div lang=eo><sup>(\d+)</sup>',block)
        if not verse:return block
        ref=chapter+':'+verse[1]
        if ref not in required:return block
        if ref in seen:raise ValueError(f"Duplicate static verse {ref}.")
        seen.add(ref)
        block=re.sub(r'<div class="web-footnotes" lang="en">.*?</div>','',block,flags=re.S)
        if '</article></section>' not in block:raise ValueError(f"Unexpected static verse structure at {ref}.")
        return block.replace('</article></section>',static_footnote_html(ref,notes)+'</article></section>',1)
    html=re.sub(r'<section>.*?</section>',section,html,flags=re.S)
    if seen!=required:
        raise ValueError(f"Static chapter format not recognized at {chapter}: {sorted(required-seen)}.")
    if '/* Biblio published WEB footnotes */' not in html:
        html=html.replace('</style>','\n'+STATIC_NOTE_CSS+'</style>',1)
    return html

def with_reader(html):
    if 'id="biblio-direct-script"' not in html:
        if 'id="biblio-sitebar"' in html:
            html = direct_reader(with_polish(html))
        else:
            html = direct_reader(with_polish(with_link(html)))
    html = with_bookmarks(html)
    html = with_start_reading(html)
    html = with_read_route(html)
    html = with_search_link(html)
    html = with_tagline(html)
    if '/* Biblio first-visit reading button */' not in html:
        html=html.replace('</style>', '\n'+START_CSS+'</style>',1)
    return with_footnotes(with_content_nav(html))

CACHE = re.compile(r"(\bcacheName\s*=\s*prefix\s*\+\s*)(['\"])([^'\"]+)\2")

FRESH_HTML_FETCH = """ // Biblio online-first HTML: do not let old About/FAQ pages outlive the reader.
 if(['Interactive.html','about.html','faq.html','Chapters.html'].includes(name)){
  e.respondWith(caches.open(cacheName).then(async c=>{
   try{
    const response=await fetch(e.request,{cache:'no-cache'});
    if(response.ok)e.waitUntil(c.put(name,response.clone()).catch(()=>{}));
    return response
   }catch{return (await c.match(name))||Response.error()}
  }));return
 }
"""
PRECACHE = r"c\.addAll\((\[[^\]]*\])\)"
def fresh_precache(match):
    # A missing optional icon/old chapter index must not block a new service
    # worker forever. Core reader/About/FAQ are required for offline use.
    return """/* Biblio fresh precache */Promise.all("""+match[1]+""".map(async name=>{
 const core=['Interactive.html','about.html','faq.html'].includes(name);
 try{
  const url=new URL(name==='Interactive.html'?'index.html':name,self.registration.scope);
  const response=await fetch(url,{cache:'reload'});
  if(!response.ok)throw Error('Unable to cache '+name);
  await c.put(name,response)
 }catch(error){if(core)throw error}
}))"""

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
    if "'" + RIBBON_NAME + "'" not in sw:
        sw = sw.replace("'about.html',", "'about.html','" + RIBBON_NAME + "',")
    # Add pages to both the precache and cache-first lists.
    for filename in CONTENT_PAGES:
        if "'"+filename+"'" not in sw:
            sw=sw.replace("'about.html',", "'about.html','"+filename+"',")
    for filename in RETIRED_PAGES:
        sw=sw.replace("\x27"+filename+"\x27,","")
    if '/* Biblio fresh precache */' not in sw:
        sw,n=re.subn(PRECACHE,fresh_precache,sw,count=1)
        if n!=1:
            raise ValueError("Unrecognized Biblio precache; no files changed.")
    if 'Biblio online-first HTML' not in sw:
        match=re.search(r"(?m)^\s*if\(\['Interactive\.html'[^\n]*\.includes\(name\)\)e\.respondWith",sw)
        if not match:
            raise ValueError("Unrecognized Biblio static fetch handler; no files changed.")
        sw=sw[:match.start()]+FRESH_HTML_FETCH+sw[match.start():]
    sw=sw.replace("fetch(e.request).catch(()=>Response.redirect(new URL('../Interactive.html',e.request.url)))","fetch(e.request,{cache:'no-cache'}).catch(()=>Response.redirect(new URL('../Interactive.html',e.request.url)))")
    return sw

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path, help="Existing static website directory")
    parser.add_argument("--check", action="store_true", help="Validate without writing")
    args = parser.parse_args()
    site = args.site.resolve(strict=True)
    page = Path(__file__).resolve().with_name("about.html").read_bytes()
    assert b'30,839 verses' in page and b'263 verses' in page
    ribbon_path = Path(__file__).resolve().with_name(RIBBON_NAME)
    if not ribbon_path.is_file():
        ribbon_path = site / RIBBON_NAME
    ribbon = validate_ribbon(ribbon_path.read_bytes())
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
    # Content files are independently editable; copy only their shared nav and
    # acknowledgements, keeping the supplied article text unchanged.
    reader = edits[site / "index.html"].decode("utf-8")
    pages = {}
    for filename in CONTENT_PAGES:
        source = Path(__file__).resolve().with_name(filename)
        target = site / filename
        if target.is_symlink():
            raise SystemExit(f"Unexpected symlink: {target}")
        pages[target] = same_footer(with_content_nav(source.read_text(encoding="utf-8"), filename),reader).encode("utf-8")
    notes=load_web_footnotes()
    notes_path=Path(__file__).resolve().with_name(WEB_NOTES_FILE)
    digest = hashlib.sha256(b"".join(pages.values()) + ribbon + Path(__file__).read_bytes() + notes_path.read_bytes()).hexdigest()[:12]
    chapters=site/"chapters"
    if chapters.is_symlink():
        raise SystemExit(f"Unexpected symlink: {chapters}")
    if chapters.is_dir():
        for chapter in sorted({ref.split(':')[0] for ref in notes}):
            path=chapters/(chapter.replace(' ','-')+'.html')
            if path.is_symlink():
                raise SystemExit(f"Unexpected symlink: {path}")
            if path.is_file():
                html=path.read_text(encoding="utf-8")
                edits[path]=with_static_footnotes(html,chapter,notes).encode("utf-8")
    sw = site / "sw.js"
    if sw.is_symlink():
        raise SystemExit(f"Unexpected symlink: {sw}")
    if sw.is_file():
        edits[sw] = with_cache(sw.read_bytes().decode("utf-8"), digest).encode("utf-8")
    about = site / "about.html"
    if about.is_symlink():
        raise SystemExit(f"Unexpected symlink: {about}")
    # Install page before its links, service worker last.
    ribbon_target = site / RIBBON_NAME
    if ribbon_target.is_symlink():
        raise SystemExit(f"Unexpected symlink: {ribbon_target}")
    edits = {ribbon_target: ribbon, **pages, **edits}
    if sw in edits:
        edits[sw] = edits.pop(sw)
    for path in edits:
        if path.exists() and not path.is_file():
            raise SystemExit(f"Not a regular file: {path}")
    changed = {p: data for p, data in edits.items()
               if not p.exists() or p.read_bytes() != data}
    retired=[]
    for name in RETIRED_PAGES:
        path=site/name
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise SystemExit(f"Unexpected retired page type: {path}")
        if path.is_file():
            retired.append(path)
    if args.check:
        print("Validated; would update:", ", ".join(p.name for p in changed) or "nothing")
        print("Would remove:", ", ".join(p.name for p in retired) or "nothing")
        return
    staged = {}
    try:
        # Prepare all writes before touching any live file.
        for path, data in changed.items():
            mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644
            with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".biblio-about-", delete=False) as f:
                temp = Path(f.name)
                staged[path] = temp
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            os.chmod(temp, mode)
        for path, temp in staged.items():
            os.replace(temp, path)
            print(f"Updated {path}")
        for path in retired:
            path.unlink()
            print(f"Removed {path}")
    finally:
        for temp in staged.values():
            temp.unlink(missing_ok=True)
    print("Published WEB footnotes and cumulative site updates deployed. Audio, manifests, Scripture data and server configuration untouched.")

if __name__ == "__main__":
    main()
