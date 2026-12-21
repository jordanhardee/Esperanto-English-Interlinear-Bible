import json
from pathlib import Path
s=Path('base9.html').read_text()
s=s.replace('</style>',Path('learn.css').read_text()+'</style><link rel="apple-touch-icon" href="icon192.png"><link rel="manifest" href="reader.webmanifest"><meta id="themeColor" name="theme-color" content="#501625">')
s=s.replace('<article class="page">','<div id="passageBar"><label for="sectionRange">Read</label><select id="sectionRange"><option value="all">Entire chapter</option></select><button id="prevRange" aria-label="Previous passage">‹</button><button id="nextRange" aria-label="Next passage">›</button><button id="playSelection" aria-label="Listen to selected passage">▶ Listen</button></div><article class="page">')
s=s.replace('<dialog id="dict">',Path('tools.html').read_text()+'<dialog id="dict">').replace('<p id="meaning"></p>','<p id="meaning"></p><button id="keepWord">Save word</button> <button id="speakWord" hidden>Hear word</button><p id="voiceMsg" role="status"></p>')
s=s.replace('class="settings" hidden>', '''class="settings" hidden><label id="translationPicker">English translation <select id="translation"><option value="web">World English Bible (WEB)</option><option value="kjv">King James Version (KJV)</option><option value="asv">American Standard Version (ASV)</option></select></label><label>Learning mode <select id="mode"><option>Beginner</option><option>Intermediate</option><option>Advanced</option></select></label>''')
s=s.replace("line.append(el('span',v.ref.split(':')[1],'num'));","const num=el('button',v.ref.split(':')[1],'num');num.title=target.id==='daily'?'Open in chapter':'Save, listen or show English';num.onclick=()=>target.id==='daily'?go(v.ref):verseMenu(v);line.append(num);")
s=s.replace("pair.onclick=()=>{","pair.onclick=()=>{wordMenu(v,eo,en);")
s=s.replace("const item=items[Number($('verse').value)];","const item=items[Number($('verse').value)];if(item.hidden){$('sectionRange').value='all';applyRange()}")
s=s.replace("function render(){","function render(){beforeRender();").replace('applySettings();save()}\nfunction renderVerses','applySettings();save();afterRender()}\nfunction renderVerses')
schedule=json.loads(Path('bible-gateway-votd-2026.json').read_text())
home=Path('home.js').read_text().replace('__SCHEDULE__',json.dumps(schedule).replace('<',r'\u003c'))
s=s.replace('<main>','<main>'+Path('home.html').read_text())
s=s.replace('/* HOME_AND_READER */',Path('learn.js').read_text()+'\n'+home)
from deploy_about import with_reader
Path('reader.html').write_text(with_reader(s))
