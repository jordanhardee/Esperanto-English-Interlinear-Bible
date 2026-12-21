from pathlib import Path
from html import escape as h
from collections import defaultdict
import json,zipfile
from stat import S_IFREG
from time import localtime
from deploy_about import load_web_footnotes, with_static_footnotes


def write_html(archive, name, content):
    # ZipFile.writestr otherwise defaults to owner-only permissions.
    entry = zipfile.ZipInfo(name, date_time=localtime()[:6])
    entry.create_system = 3  # Store the file mode as Unix permissions.
    entry.external_attr = (S_IFREG | 0o644) << 16
    archive.writestr(entry, content, compress_type=archive.compression)


# Visitor counting: self-hosted GoatCounter (no cookies, no stored IP addresses).
# It skips file:// pages, so offline copies are never counted.
GOATCOUNTER='<script data-goatcounter="https://biblio-stats.jordanhardee.com/count" async src="https://biblio-stats.jordanhardee.com/count.js"></script>'
def with_goatcounter(html):
 assert html.count('</body>')==1 and 'data-goatcounter' not in html
 return html.replace('</body>',GOATCOUNTER+'</body>')
raw_src=Path('index.html').read_text()
src=with_goatcounter(raw_src)
data=json.JSONDecoder().raw_decode(raw_src.split('const DATA=',1)[1])[0]
# Apocrypha verses have only the KJV; show it where the 66 books show the WEB.
for v in data['verses']:
 if v.get('ap'):v['web']=v['kjv']
chap=defaultdict(list)
for v in data['verses']:chap[v['ref'].split(':')[0]].append(v)
keys=list(chap)
web_notes=load_web_footnotes()
def filename(k):return k.replace(' ','-')+'.html'
def title(k):
 b,c=k.split()
 return data['names'][b]+' '+c
head='''<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><style>
:root{color-scheme:light dark;--paper:#fffdf6;--ink:#222d29;--accent:#24634d;--sub:#58594e;--line:#d9d6ca}
@media(prefers-color-scheme:dark){:root{--paper:#151e1a;--ink:#f1eee0;--accent:#9bd4ae;--sub:#cccac1;--line:#42504b}}
body{max-width:48rem;margin:2em auto;background:var(--paper);color:var(--ink);padding:0 5%;font:1.13rem/1.6 Georgia,serif}
a,sup{color:var(--accent)}a{display:inline-block;padding:.4em .6em}nav,aside,small,label,summary{font: .88rem/1.6 system-ui;color:var(--sub)}nav{display:flex;justify-content:space-between;flex-wrap:wrap;border-block:1px solid var(--line)}h1,h2{font-weight:400;margin-bottom:.4em}h2{font-size:1.35rem}section{border-bottom:1px solid var(--line);padding:1rem 0}div{display:flex;flex-wrap:wrap;gap:.55em .7em;margin:.9em 0}b{display:flex;flex-direction:column;align-items:center;max-width:100%;font:1.24em/1.3 Georgia,serif;overflow-wrap:anywhere}small{max-width:13em;text-align:center}strong{font:600 .7rem system-ui;color:var(--accent);letter-spacing:.09em;margin-right:.4rem}section{break-inside:avoid;padding:.5rem 0}sup{font: .75rem system-ui}#gl:not(:checked)~section small,#as:not(:checked)~section article{display:none}input{accent-color:var(--accent)}label{margin-right:1rem}summary{cursor:pointer}p{margin:.45em 0}aside{margin:1rem 0}details.word{max-width:100%;min-width:0}details.word summary{list-style:none;cursor:pointer;color:var(--ink)}details.word summary::-webkit-details-marker{display:none}details.word[open]{flex-basis:100%;border:1px solid var(--line);padding:.5em}details.word[open] summary{display:inline-block}details.word p{white-space:pre-line;font:.85rem/1.5 system-ui;overflow-wrap:anywhere}</style>'''
foot='<aside>Esperanto · Londona Biblio &nbsp; / &nbsp; English · World English Bible (US) (<a href="https://ebible.org/engwebp/copyright.htm">public domain</a>)<br>Small English words are draft vocabulary meanings, not a translation. Tap a word for its meaning. Slashes around sounds show the pronunciation of the word beside them. Adapted from Paul Denisowski’s ESPDIC via Zach Low · <a href="https://creativecommons.org/licenses/by/3.0/">CC BY 3.0</a>. Adapted headwords, pronunciations and meanings from <a href="https://en.wiktionary.org/wiki/Category:Esperanto_lemmas">English Wiktionary contributors</a> via <a href="https://kaikki.org/dictionary/Esperanto/">Kaikki</a> · <a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a>. Dictionary checks with <a href="https://reta-vortaro.de/">ReVo</a> · Word analysis with <a href="https://github.com/Rieselhilfe/parseo">Parseo</a> · <a href="https://github.com/jordanhardee/Esperanto-English-Interlinear-Bible">GitHub</a></aside>'
old_credit='Esperanto · Londona Biblio &nbsp; / &nbsp; English · World English Bible (US) (<a href="https://ebible.org/engwebp/copyright.htm">public domain</a>)'
assert foot.count(old_credit)==1
apfoot=foot.replace(old_credit,'Esperanto · <a href="https://archive.org/details/esperanto-the-apocrypha">The Apocrypha</a> (Free Gospel Tracts, 2023, public domain) &nbsp; / &nbsp; English · King James Version (public domain)')
idx=head+'<title>La Sankta Biblio</title><h1>La Sankta Biblio</h1><p>Esperanto · English &nbsp; / &nbsp; 66 books</p><aside>Choose a chapter below for the basic reader. For font sliders and dictionary lookups, open the <a href="Interactive.html">interactive reader</a>.</aside>'
with zipfile.ZipFile('Biblio-By-Verse.zip','w',8) as z:
 write_html(z,'Interactive.html',src)
 for b,name in data['names'].items():
  if b in ('GEN','MAT'):idx+='<h2>'+('Old' if b=='GEN' else 'New')+' Testament</h2>'
  if b=='1ES':idx+='<h2>Apocrypha</h2><aside>Esperanto · <a href="https://archive.org/details/esperanto-the-apocrypha">The Apocrypha</a> (Free Gospel Tracts, 2023, public domain) &nbsp; / &nbsp; English · King James Version (public domain)</aside>'
  idx+=f'<details id="{b}"><summary style="font-size:1rem;padding:.6em 0;border-top:1px solid var(--line)">{name}</summary>'+''.join(f'<a href="chapters/{filename(k)}">{k.split()[1]}</a>' for k in keys if k.startswith(b+' '))+'</details>'
 write_html(z,'Chapters.html',idx+foot)
 # Old bookmarks and existing deployments should open the current reader.
 write_html(z,'Start.html','<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0;url=index.html"><title>La Sankta Biblio</title><a href="index.html">La Sankta Biblio</a>')
 write_html(z,'index.html',src)
 for page in ('about.html','faq.html'):
  write_html(z,page,with_goatcounter(Path(page).read_text(encoding='utf-8')))
 for file in ('sw.js','reader.webmanifest','icon192.png','icon512.png','og-image.jpg','forkme_right_red_aa0000.png','world-map.svg'):z.write(file)
 for i,k in enumerate(keys):
  nav='<nav><a href="../Chapters.html">All books</a>'+''.join(f'<a href="{filename(keys[j])}">{title(keys[j])} {arrow}</a>' for j,arrow in [(i-1,'←'),(i+1,'→')] if 0<=j<len(keys))+'</nav>'
  english='King James Version (1769)' if chap[k][0].get('ap') else 'World English Bible (US)'
  page=head+f'<title>{title(k)}</title>'+nav+f'<h1>{title(k)}</h1><input id=gl type=checkbox checked><label for=gl>Vocabulary glosses</label><input id=as type=checkbox checked><label for=as>English · {english}</label>'
  for a in range(0,len(chap[k]),1):
   top=bottom=''
   for v in chap[k][a:a+1]:
    r=v['ref'];num='<sup>'+r.split(':')[1]+'</sup> '
    top+='<div lang=eo>'+num
    for j,w in enumerate(v['text'].split()):
     g,status=data['entries'][v['g'][j]]
     brief=v.get('short',{}).get(str(j))
     if brief:
      status='Dictionary options — '+g+('\n'+status if status else '')
      g=brief
     top+=f'<details class=word><summary><b>{h(w)}<small lang=en>{h(g)}</small></b></summary><p class=definition lang=en>{h(status or g)}</p></details>'
    top+='</div>'
    bottom+='<p>'+(h(v['web']) or '<em>No main-text verse at this number in the English source. The Esperanto text is retained above.</em>')+('<small> · WEB '+h(title(v['webRef'].split(':')[0])+':'+v['webRef'].split(':')[1])+'</small>' if v.get('webRef') else '')+'</p>'
   page+='<section>'+top+'<article>'+bottom+'</article></section>'
  write_html(z,'chapters/'+filename(k),with_static_footnotes(page+nav+(apfoot if chap[k][0].get('ap') else foot),k,web_notes))
with zipfile.ZipFile('Biblio-By-Verse.zip') as z:
 assert z.testzip() is None and len(z.namelist())==1202+sum(1 for k in keys if chap[k][0].get('ap'))
 assert b'id="biblio-sitebar"' in z.read('index.html') and b'id="biblio-reader-tools"' in z.read('index.html')
 assert b'id="biblio-about-link"' not in z.read('index.html') and b'30,839 verses' in z.read('about.html')
 assert b'id="biblio-theme-init"' in z.read('index.html') and b'id="biblio-footer"' in z.read('index.html')
 assert b'id="biblio-saved-menu"' in z.read('about.html') and b'id="biblio-reader-tools"' not in z.read('about.html') and b'Fork me on GitHub' in z.read('about.html') and b'id="biblio-visitors"' in z.read('about.html')
 assert b'id="biblio-github-ribbon"' not in z.read('index.html') and b'id="clearHistory"' in z.read('index.html')
 assert b'id="bookmarkAfter"' not in z.read('index.html') and b'function hasBookmark(ref)' in z.read('index.html')
 for page in ('faq.html',):
  assert ('href="'+page+'"').encode() in z.read('index.html') and b'id="biblio-sitebar"' in z.read(page)
 assert b'id="biblio-read"' in z.read('index.html') and b'class="biblio-search-icon"' in z.read('index.html')
 assert 'esperanto-101.html' not in z.namelist() and 'bible-101.html' not in z.namelist()
 assert b'id="biblio-web-footnotes"' in z.read('index.html')
 assert 'TR adds “and set him over the works of your hands”' in z.read('chapters/HEB-2.html').decode()
 assert z.read('index.html') == z.read('Interactive.html') == src.encode()
 assert 'Start.html' not in src and b'url=index.html' in z.read('Start.html')
 for page in ('index.html','about.html','faq.html'):
  assert z.read(page).count(GOATCOUNTER.encode())==1
 assert b'data-goatcounter' not in z.read('Chapters.html') and z.read('world-map.svg').startswith(b'<svg')
 assert all(entry.external_attr >> 16 == (S_IFREG | 0o644)
            for entry in z.infolist() if entry.filename.endswith('.html'))
 n=m=0
 for k in keys:
  x=z.read('chapters/'+filename(k)).decode()
  assert '<script' not in x and x.count('<div lang=eo>')==len(chap[k])==x.count('<article><p>')
  m+=x.count('No main-text verse')
  assert x.count('<section>')==len(chap[k])
  for v,unit in zip(chap[k],x.split('<section>')[1:]):
   assert "<article><p>"+h(v["web"]) in unit if v["web"] else "No main-text verse" in unit
   assert "ASV" not in unit.split("<article>")[1].split("</article>")[0] and unit.index('<div lang=eo>')<unit.index('<article>')
   n+=1
 print(n,m)
