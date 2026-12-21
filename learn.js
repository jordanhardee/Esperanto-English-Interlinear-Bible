function closeSettings(){
 $('settings').hidden=true
 $('settingsButton').setAttribute('aria-expanded','false')
}
const list=$('results'),panel=$('panel'),audio=$('sound'),player=$('player'),books=Object.keys(names),tracks=new Map(),speech=window.speechSynthesis;
let db={marks:[],words:[],recent:[]},active=null,serial=0,blobURL=null,readStart=null;
try{Object.assign(db,JSON.parse(localStorage.getItem('learn10')||'{}'))}catch{}
if(!Array.isArray(db.marks))db.marks=[]
if(Object.prototype.hasOwnProperty.call(db,'afterMarks')){
 db.marks=[...new Set([...db.marks,...(Array.isArray(db.afterMarks)?db.afterMarks:[])])]
 delete db.afterMarks
 try{localStorage.setItem('learn10',JSON.stringify(db))}catch{}
}
function store(){try{localStorage.setItem('learn10',JSON.stringify(db))}catch{alert('Changes are only available until reload. Browser storage is unavailable.')}}
const label=r=>names[r.split(' ')[0]]+' '+r.split(' ')[1], current=()=>groups.get(key)[+$('verse').value||0]
function beforeRender(){leaveHome();halt();closeSettings()}
function afterRender(){
 if(db.recent[0]!==key){db.recent=[key,...db.recent.filter(k=>k!==key)].slice(0,50);store()}
 $('mode').value=$('showGloss').checked?'Beginner':$('showASV').checked?'Intermediate':'Advanced'
}
function go(r){key=r.split(':')[0];render();$('verse').value=String(+r.split(':')[1]-1);$('verse').onchange()}
function hasBookmark(ref){return db.marks.includes(ref)}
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
function englishText(v){const t=$('translation').value;return t==='asv'?v.asv:t==='kjv'?v.kjv:v.web}
function verseMenu(v){
 $('verse').value=String(+v.ref.split(':')[1]-1);save()
 $('vtitle').textContent=label(v.ref);$('reveal').textContent=englishText(v)||'No main-text verse at this number.'
 if($('translation').value==='web'&&v.webRef)$('reveal').append(el('small',' · WEB '+label(v.webRef),'muted'))
 const webNoteReveal=$('webNoteReveal')
 webNoteReveal.replaceChildren()
 if($('translation').value==='web'){
  const footnotes=webFootnoteList(v)
  if(footnotes)webNoteReveal.append(footnotes)
 }
 const button=$('bookmark')
 paintBookmark(button,v.ref,true)
 button.onclick=()=>{toggleBookmark(v.ref);$('verseActions').close()}
 $('hear').onclick=()=>{$('verseActions').close();openPlayer();playLimit=+v.ref.split(':')[1];listenFrom(v)}
 $('verseActions').showModal()
}
const wordPlayer=new Audio();wordPlayer.preload='none'
let pronunciationIndex=null,wordMenuSerial=0
function wordRecordings(){
 if(!pronunciationIndex)pronunciationIndex=(async()=>{
  if(!['http:','https:'].includes(location.protocol))return {}
  try{
   const response=await fetch('word-audio-index.json',{cache:'no-store'})
   if(!response.ok||!response.headers.get('content-type')?.includes('json'))return {}
   const data=await response.json()
   return data.version===1&&data.words&&typeof data.words==='object'?data.words:{}
  }catch{return {}}
 })()
 return pronunciationIndex
}
function wordMenu(v,eo,en){
 let word=eo.normalize('NFC').replace(/^[^\p{L}]+|[^\p{L}]+$/gu,'')
 const test=t=>t.word===word&&t.ref===v.ref,on=db.words.some(test)
 $('voiceMsg').textContent=''
 $('keepWord').textContent=on?'Remove word':'Save word'
 $('keepWord').onclick=()=>{db.words=on?db.words.filter(t=>!test(t)):[{word,en,ref:v.ref},...db.words];store();$('dict').close()}
 const speak=$('speakWord'),menuToken=++wordMenuSerial
 const deviceVoice=()=>speech?.getVoices().some(x=>/^eo(-|$)/i.test(x.lang))
 const stillOpen=()=>menuToken===wordMenuSerial&&$('dict').open
 const tell=text=>{if(stillOpen())$('voiceMsg').textContent=text}
 // Recorded pronunciations come first; the device voice is only a fallback.
 speak.hidden=!word||!(hosted||deviceVoice())
 if(word&&hosted)wordRecordings()
 speak.onclick=async()=>{
  halt()
  const src=word&&hosted?wordSource(await wordRecordings(),word):null
  if(!stillOpen())return
  if(src){
   wordPlayer.src=src
   wordPlayer.onerror=()=>tell('Recording unavailable. Please try again later.')
   wordPlayer.play().catch(e=>tell(e?.name==='NotAllowedError'?'Tap Hear word again to play.':'Unable to play this recording. Please try again.'))
   return
  }
  if(deviceVoice()){say(word,null,false);return}
  tell(hosted?'No recording of this word yet.':'Word recordings play on the website. No Esperanto voice is installed on this device.')
 }
}
function wordSource(index,word){
 const key=word.toLowerCase(),src=Object.hasOwn(index,key)?index[key]:null
 return typeof src==='string'&&/^word-audio\/[a-f0-9]{2}\/[a-f0-9]{64}\.mp3$/.test(src)?src:null
}
$('dict').addEventListener('close',()=>{wordMenuSerial++;wordPlayer.pause();wordPlayer.onerror=null;wordPlayer.removeAttribute('src')})
// Choosing an English translation always shows the English text.
const renderTranslation=$('translation').oninput
$('translation').oninput=()=>{
 if($('reading').value==='eo')$('reading').value='parallel'
 if(!$('showASV').checked){$('showASV').checked=true;$('mode').value=$('showGloss').checked?'Beginner':'Intermediate'}
 renderTranslation()
 $('editionPick').value=$('translation').value
}
// The chapter heading shows the English translation as a picker of its own.
$('editionPick').value=$('translation').value
$('editionPick').onchange=()=>{$('translation').value=$('editionPick').value;$('translation').oninput()}
$('mode').onchange=()=>{let m=$('mode').value;$('showASV').checked=m!=='Advanced';$('showGloss').checked=m==='Beginner';applySettings();save()}
for(const id of ['showASV','showGloss'])$(id).oninput=()=>{applySettings();afterRender();save()}
$('focus').onclick=()=>{closeSettings();$('focus').textContent=document.body.classList.toggle('quiet')?'Exit focus':'Focus'}
function openPanel(find){closeSettings();$('searchBox').hidden=!find;$('tabs').hidden=find;$('clearHistory').hidden=true;$('ptitle').textContent=find?'Search':'Saved';list.replaceChildren();panel.showModal()}
function result(r,heading,text){
 let btn=el('button');btn.append(el('b',heading),document.createTextNode(text));btn.onclick=()=>{panel.close();go(r)};list.append(btn)
}
function shelf(id){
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
function openSaved(id='marks'){openPanel(false);shelf(id)}
for(let id of ['marks','words','historyTab'])$(id).onclick=()=>shelf(id)
$('clearHistory').onclick=()=>{
 if(db.recent.length&&confirm('Clear your reading history? Saved verses and words will be kept.')){
  db.recent=[];store();shelf('historyTab')
 }
}
$('find').onclick=e=>{e?.preventDefault();openPanel(true);$('query').focus();search()}
const fold=x=>x.toLowerCase().normalize('NFD').replace(/\p{M}/gu,'')
let searchIndex
function search(){
 list.replaceChildren();let q=fold($('query').value.trim())
 if(!q){$('matches').textContent='Search both languages, or enter a reference like John 3:16.';return}
 searchIndex??=DATA.verses.map(v=>[label(v.ref),v.text,v.web,v.asv,v.webRef?label(v.webRef):"",v.kjv||""] .map(fold))
 let total=0
 const preferred={asv:3,kjv:5}[$('translation').value]
 searchIndex.forEach((a,i)=>{let n=a.findIndex(s=>s.includes(q));if(n<0||++total>60)return
 if(n>1&&preferred&&a[preferred].includes(q))n=preferred
 let v=DATA.verses[i];result(v.ref,label(v.ref),(n===2||n===4)?v.web+(v.webRef?' (WEB '+label(v.webRef)+')':' (WEB)'):n===3?v.asv+' (ASV)':n===5?v.kjv+' (KJV)':v.text)})
 $('matches').textContent=total+(total===1?' match':' matches')+(total>60?' · first 60 shown':'')
}
$('query').oninput=search
let touch
$('interlinear').addEventListener('touchstart',e=>touch=e.touches.length===1?e.touches[0]:null,{passive:true})
$('interlinear').addEventListener('touchend',e=>{if(!touch)return;let p=e.changedTouches[0],dx=p.clientX-touch.clientX;if(Math.abs(dx)>90&&Math.abs(p.clientY-touch.clientY)<45&&!window.getSelection().toString())move(dx>0?-1:1);touch=null})
function readTrack(name,read,src){
 const f=name.split('/').pop().toLowerCase().replace(/(-mp3)?\.mp3$/,'').replace('-o1-','-01-').replace('-1a-','-01-')
 const no=+f.slice(0,2),book=books[no-1]
 if(!book)return
 let nums=f.slice(3).match(/\d+(?:-\d+)*$/)?.[0].split('-').map(Number)
 if(!nums)return
 if([31,57].includes(no)&&nums.length===2)nums.unshift(1)
 let [c,start=1,end]=nums,k=book+' '+c,rows=groups.get(k)
 if(!rows)return
 end=Math.min(end??(nums.length===1?rows.length:start),rows.length)
 if(start<1||start>end)return
 if(!tracks.has(f)||src)tracks.set(f,{k,start,end,read,src})
}
async function directory(file){
 const bytes=async(at,n)=>new DataView(await file.slice(at,at+n).arrayBuffer())
 const tail=await bytes(Math.max(file.size-65557,0),65557)
 let j=tail.byteLength-22
 while(j>=0&&tail.getUint32(j,true)!==0x06054b50)j--
 if(j<0)throw Error('ZIP directory missing')
 const len=tail.getUint32(j+12,true),at=tail.getUint32(j+16,true)
 if(len>4000000||at+len>file.size)throw Error('Unsupported ZIP')
 const dir=await bytes(at,len)
 for(let p=0;p<len;){
  if(dir.getUint32(p,true)!==0x02014b50)throw Error('Invalid directory')
  const u=i=>dir.getUint16(p+i,true),d=i=>dir.getUint32(p+i,true)
  const name=new TextDecoder().decode(new Uint8Array(dir.buffer,p+46,u(28))),offset=d(42),size=d(20),raw=d(24),method=u(10)
  if(/\.mp3$/i.test(name)&&[0,8].includes(method)&&raw<=80000000&&size<=80000000&&!(u(8)&1)){
   readTrack(name,async()=>{
    let h=await bytes(offset,30)
    if(h.getUint32(0,true)!==0x04034b50)throw Error('Invalid track')
    let pos=offset+30+h.getUint16(26,true)+h.getUint16(28,true),part=file.slice(pos,pos+size,'audio/mpeg')
    if(!method)return part
    if(!window.DecompressionStream)throw Error('Extract the MP3s first on this browser.')
    const stream=part.stream().pipeThrough(new DecompressionStream('deflate-raw')).getReader()
    let chunks=[],used=0
    for(;;){let {value,done}=await stream.read();if(done)break
     if((used+=value.length)>raw){await stream.cancel();throw Error('Oversized track')}
     chunks.push(value)}
    if(used!==raw)throw Error('Incomplete track')
    return new Blob(chunks,{type:'audio/mpeg'})
   })
  }
  p+=46+u(28)+u(30)+u(32)
 }
}
$('music').onchange=async e=>{
 let bad=0
 for(const file of e.target.files)try{
  if(/\.zip$/i.test(file.name))await directory(file)
  else if(/\.mp3$/i.test(file.name))readTrack(file.name,async()=>file)
 }catch{bad++}
 $('stats').textContent=tracks.size+' tracks'+(bad?' · '+bad+' unreadable archives':'')
 $('feedback').textContent=tracks.size?'Choose a verse number or press Play here.':'Select the original ZIP or named MP3 files.'
 if(tracks.size&&!bad)$('importer').open=false
 sectionOptions()
}
function openPlayer(){player.hidden=false;closeSettings();$('importer').open=!tracks.size}
$('listen').onclick=()=>{if(!player.hidden)player.hidden=true;else openPlayer()}
function clearLight(){document.querySelectorAll('.playing,.sounding').forEach(e=>e.classList.remove('playing','sounding'))}
function halt(){
 wordPlayer.pause();wordPlayer.onerror=null;wordPlayer.removeAttribute('src');
 serial++;speech?.cancel();audio.pause();audio.onended=null;audio.onerror=null;audio.removeAttribute('src');audio.load()
 if(blobURL)URL.revokeObjectURL(blobURL)
 blobURL=null;active=null;$('listen').textContent='Listen';clearLight();$('now').textContent='Esperanto audio';$('feedback').textContent=''
 const daily=$('listenDaily');if(daily?.dataset.playing){delete daily.dataset.playing;daily.textContent='▶ Listen'}
}
$('hidePlayer').onclick=()=>{halt();player.hidden=true}
$('stop').onclick=halt
$('speed').onchange=()=>audio.playbackRate=+$('speed').value
function highlight(s,e){
 const [start,end]=range();if(s<start||e>end){$('sectionRange').value='all';applyRange()}
 clearLight();const rows=$('interlinear').children
 for(let i=s-1;i<e;i++)rows[i].classList.add('playing')
 rows[s-1].scrollIntoView({block:'start'});$('verse').value=String(s-1);save()
 $('now').textContent=label(key+':'+s)+(s===e?'':'–'+e)
}
function say(text,v,continuous){
 halt();let token=serial,voice=speech?.getVoices().find(x=>/^eo(-|$)/i.test(x.lang))
 let msg=v?$('feedback'):$('voiceMsg')
 if(!voice){if(v)msg.textContent='No recording for this verse or Esperanto voice installed. Add a ZIP or MP3 above.';else $('speakWord').hidden=true;return}
 let u=new SpeechSynthesisUtterance(text);u.voice=voice;u.lang=voice.lang;u.rate=+$('speed').value
 msg.textContent='Device voice · '+voice.name
 if(v){
  let n=+v.ref.split(':')[1];highlight(n,n)
  u.onboundary=e=>{if(serial!==token||e.name!=='word')return
   let i=text.slice(0,e.charIndex).split(/\s+/).length
   document.querySelectorAll('.sounding').forEach(b=>b.classList.remove('sounding'))
   $('interlinear').children[n-1].children[0].children[i]?.classList.add('sounding')}
  u.onend=()=>{if(token!==serial)return;let next=$('repeat').checked?v:continuous&&n<playLimit&&groups.get(key)[n];if(next)say(next.text,next,true);else halt()}
 }
 u.onerror=()=>{if(token===serial)msg.textContent='Unable to play this voice.'}
 speech.speak(u)
}
// Choose the sequence that covers the longest uninterrupted stretch, then
// minimizes repeated/extraneous verses and prefers non-provisional recordings.
// No audio timestamps are inferred; overlapping clips play in full.
function audioPlan(clips,n,limit){
 const memo=new Map()
 function best(v){
  if(v>limit)return {end:limit,extra:0,uncertain:0,items:[]}
  if(memo.has(v))return memo.get(v)
  let result={end:v-1,extra:0,uncertain:0,items:[]}
  for(const t of clips){
   if(t.start>v||t.end<v)continue
   const tail=best(t.end+1)
   const candidate={end:Math.min(limit,Math.max(t.end,tail.end)),extra:v-t.start+Math.max(0,t.end-limit)+tail.extra,uncertain:Number(!!t.provisional)+tail.uncertain,items:[t,...tail.items]}
   if(candidate.end>result.end || candidate.end===result.end&&(candidate.extra<result.extra||candidate.extra===result.extra&&(candidate.uncertain<result.uncertain||candidate.uncertain===result.uncertain&&candidate.items.length<result.items.length)))result=candidate
  }
  memo.set(v,result);return result
 }
 return best(n).items
}
const chapterTracks=()=>[...tracks.values()].filter(t=>t.k===key)
function trackAt(n,limit){return audioPlan(chapterTracks(),n,Math.min(limit,groups.get(key).length))[0]}
async function playAt(v,continuing=false){
 halt();let n=+v.ref.split(':')[1],t=trackAt(n,playLimit)
 if(!t){if(hostedLoading){$('feedback').textContent='Loading recording index. Please try again in a moment.';return}if(hosted||tracks.size){$('feedback').textContent=tracks.size?'No recording available for this passage.':'Recording index unavailable. Check your connection and reload.';return}$('importer').open=true;say(v.text,v,true);return}
 let token=serial
 try{
  let src=t.src
  if(!src){let blob=await t.read();if(token!==serial)return;src=blobURL=URL.createObjectURL(blob)}
  active=t;audio.src=src;audio.playbackRate=+$('speed').value
  $('listen').textContent='Audio'
  audio.onerror=()=>{if(token===serial){clearLight();$('feedback').textContent='Recording unavailable. Check your connection and try again.';$('listen').textContent='Listen'}}
  highlight(t.start,t.end)
  const messages=[]
   if(continuing&&t.start<n)messages.push('Recording ranges overlap; some verses may repeat.')
  else if(t.start<n||t.end>playLimit)messages.push('Playing the complete recorded clip; it includes verses outside your selection.')
  $('feedback').textContent=messages.join(' ')||'Recorded Esperanto audio'
  audio.onended=()=>{if(token!==serial)return
   if($('repeat').checked){audio.currentTime=0;audio.play().catch(()=>{});return}
   const next=t.end<playLimit&&t.end<groups.get(key).length&&trackAt(t.end+1,playLimit)
   if(next)playAt(groups.get(key)[t.end],true);else{clearLight();$('listen').textContent='Listen';$('feedback').textContent=t.end>=playLimit?'End of passage.':t.end===groups.get(key).length?'End of chapter.':'No following track loaded.'}}
  await audio.play()
 }catch(e){if(token===serial)$('feedback').textContent=e.name==='NotAllowedError'?'Press play in the audio controls.':'Cannot play this recording. Please try again.'}
}
$('playHere').onclick=()=>playAt(current())
if(location.protocol!=='file:'&&'serviceWorker' in navigator){
 // After an update, reload once so a copy cached by an older service worker is replaced.
 const hadController=!!navigator.serviceWorker.controller;let reloading=false
 navigator.serviceWorker.addEventListener('controllerchange',()=>{if(hadController&&!reloading){reloading=true;location.reload()}})
 navigator.serviceWorker.register('sw.js',{updateViaCache:'none'}).then(r=>r.update()).catch(()=>{})
}

// Light dismissal for modal backdrops, plus non-modal panels.
if(document.querySelectorAll){
 for(const d of document.querySelectorAll('dialog'))d.addEventListener('click',e=>{
  if(e.target!==d)return
  const r=d.getBoundingClientRect()
  if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)d.close()
 })
 document.addEventListener('pointerdown',e=>{
  if(!player.hidden&&!player.contains(e.target)&&!$('listen').contains(e.target)&&!e.target.closest('dialog')){
   player.hidden=true // Playback continues when reading.
  }
  if(!$('settings').hidden&&!$('settings').contains(e.target)&&!$('settingsButton').contains(e.target))closeSettings()
 })
 document.addEventListener('keydown',e=>{if(e.key==='Escape'){player.hidden=true;closeSettings()}})
}
function sectionOptions(){
 const vs=groups.get(key),sel=$('sectionRange'),prior=sel.value
 const clips=chapterTracks()
 let ranges=[],n=1
 while(n<=vs.length){
  const t=audioPlan(clips,n,vs.length)[0]
  if(t){ranges.push([t.start,t.end,'']);n=t.end+1}
  else{
   const next=Math.min(vs.length+1,...clips.filter(t=>t.start>n).map(t=>t.start))
   const end=Math.min(n+9,next-1);ranges.push([n,end,tracks.size?' · no audio':'']);n=end+1
  }
 }
 options(sel,[['all','Entire chapter'],...ranges.map(([a,b,note])=>[a+'-'+b,(a===b?'Verse '+a:'Verses '+a+'–'+b)+note])])
 sel.value=[...sel.children].some(x=>x.value===prior)?prior:'all'
 applyRange()
}
function range(){let s=$('sectionRange').value;return s&&s!=='all'?s.split('-').map(Number):[1,groups.get(key).length]}
function applyRange(){
 let [s,e]=range()
 Array.from($('interlinear').children).forEach((row,i)=>row.hidden=i<s-1||i>e-1)
 $('prevRange').disabled=$('sectionRange').selectedIndex<=1
 $('nextRange').disabled=$('sectionRange').selectedIndex===$('sectionRange').children.length-1
}
$('sectionRange').onchange=()=>{halt();applyRange();$('verse').value=String(range()[0]-1)}
function stepRange(d){let sel=$('sectionRange');sel.selectedIndex=Math.max(0,Math.min(sel.children.length-1,sel.selectedIndex+d));sel.onchange()}
$('prevRange').onclick=()=>stepRange(-1)
$('nextRange').onclick=()=>stepRange(1)
const previousAfter=afterRender
afterRender=()=>{previousAfter();$('sectionRange').value='all';sectionOptions()}
$('folderChoice').onchange=async e=>{for(const f of e.target.files)if(/\.mp3$/i.test(f.name))readTrack(f.name,async()=>f);loadedTracks()}
function loadedTracks(){
 $('stats').textContent=tracks.size+' tracks ready'
 $('feedback').textContent=tracks.size?'Choose Play chapter or Play passage.':'No matching recordings found.'
 if(tracks.size)$('importer').open=false
 sectionOptions()
}
// Supported browser folder access. Never upload recordings.
const audioDB=()=>new Promise((resolve,reject)=>{const r=indexedDB.open('biblio-audio',1);r.onupgradeneeded=()=>r.result.createObjectStore('folders');r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error)});
async function folderRecord(value){
 const db=await audioDB();
 return new Promise((resolve,reject)=>{const tx=db.transaction('folders',value?'readwrite':'readonly'),store=tx.objectStore('folders'),r=value?store.put(value,'audio'):store.get('audio');tx.oncomplete=()=>{db.close();resolve(r.result)};tx.onerror=()=>{db.close();reject(tx.error)}})
}
async function walkFolder(dir){for await(const [name,entry] of dir.entries()){if(entry.kind==='directory')await walkFolder(entry);else if(/\.mp3$/i.test(name))readTrack(name,()=>entry.getFile())}}
$('localAudio').onclick=async()=>{
 try{
  if(!window.showDirectoryPicker){$('folderChoice').click();return}
  let dir;try{dir=await folderRecord()}catch{}
  if(dir&&await dir.queryPermission({mode:'read'})!=='granted'&&await dir.requestPermission({mode:'read'})!=='granted')dir=null
  if(!dir)dir=await window.showDirectoryPicker({mode:'read'})
  await walkFolder(dir);try{await folderRecord(dir)}catch{}
  loadedTracks()
 }catch(e){if(e.name!=='AbortError')$('feedback').textContent=e.message}
}
const hosted=location.protocol==='https:'||location.protocol==='http:'
let hostedLoading=hosted
$('importer').hidden=hosted
function loadHosted(items){
 if(!Array.isArray(items))return
 for(const item of items){
  // The manifest contains raw relative filesystem paths, never external URLs.
  const src=typeof item==='string'?item:item?.src
  if(typeof src!=='string'||!src.startsWith('audio/')||!/[.]mp3$/i.test(src)||src.split('/').some(p=>!p||p==='.'||p==='..'||p.includes('\\')))continue
  const url=src.split('/').map(encodeURIComponent).join('/')
  if(typeof item==='string')readTrack(src,null,url)
  else{
   const {k,start,end}=item,rows=groups.get(k)
   if(!rows||!Number.isInteger(start)||!Number.isInteger(end)||start<1||end<start||end>rows.length)continue
   tracks.set('hosted:'+src,{k,start,end,src:url,provisional:item.provisional===true})
  }
 }
 if(tracks.size)loadedTracks()
}
if(typeof window.addEventListener==='function')window.addEventListener('load',async()=>{
 try{
  if(hosted){
   const res=await fetch('audio-index.json',{cache:'no-store'});
   if(res.ok&&res.headers.get('content-type')?.includes('json')){
    const items=await res.json();
    loadHosted(Array.isArray(items)?items:items?.tracks)
   }
  }
 }catch{}finally{hostedLoading=false}
 try{
  if(!hosted&&!tracks.size&&window.showDirectoryPicker){const dir=await folderRecord();if(dir&&await dir.queryPermission({mode:'read'})==='granted'){await walkFolder(dir);loadedTracks()}else if(dir)$('localAudio').textContent='Reconnect audio folder'}
 }catch{}
})
let playLimit=Infinity
$('playHere').onclick=()=>{ $('sectionRange').value='all';applyRange();playLimit=Infinity;listenFrom(groups.get(key)[0]) }
function playSelection(){
 const [s,e]=range();playLimit=e;openPlayer();listenFrom(groups.get(key)[s-1])
}
$('playPassage').onclick=playSelection
$('playSelection').onclick=playSelection

// English recordings: David Williams' public-domain WEB reading, one MP3 per
// chapter. english-audio-index.json gives each verse's [start, end] seconds.
const LISTEN_MODES={eo:'Esperanto audio',en:'English audio','eo-en':'Esperanto, then English','en-eo':'English, then Esperanto'}
let english=null,englishTimer=null,englishSrc=null
function listenMode(){const m=$('listenLang').value;return english&&LISTEN_MODES[m]?m:'eo'}
try{const m=localStorage.getItem('listenLang');if(LISTEN_MODES[m])$('listenLang').value=m}catch{}
$('listenLang').onchange=()=>{halt();try{localStorage.setItem('listenLang',$('listenLang').value)}catch{}}
const englishFile=src=>typeof src==='string'&&/^english-audio\/\d{2}_[A-Za-z0-9_]+\.mp3$/.test(src)
function loadEnglish(data){
 const chapters=data?.chapters,ok={}
 if(!chapters||typeof chapters!=='object')return
 for(const [k,c] of Object.entries(chapters)){
  if(!groups.has(k)&&!DATA.verses.some(v=>v.webRef?.startsWith(k+':')))continue
  if(!englishFile(c?.src)||!Array.isArray(c.t))continue
  // A verse can be read in a neighbouring chapter's file: [start, end, src].
  ok[k]={src:c.src,t:c.t.map(x=>Array.isArray(x)&&(x.length===2||x.length===3&&englishFile(x[2]))&&Number.isFinite(x[0])&&Number.isFinite(x[1])&&x[0]>=0&&x[1]>x[0]?x:null)}
 }
 if(!Object.keys(ok).length)return
 english=ok;$('listenInRow').hidden=false
}
// Where a reader verse is in the English recording, by its WEB reference.
function englishAt(v){
 if(!english||!v?.web)return null
 const [k,n]=(v.webRef||v.ref).split(':'),c=english[k],t=c?.t[+n-1]
 return t?{src:t[2]||c.src,from:t[0],to:t[1]}:null
}
// English segments for reader verses a..b of chapter k: consecutive verses
// that follow each other in one file play as one stretch.
function englishItems(k,a,b){
 const rows=groups.get(k),items=[];let missing=false
 for(let n=a;n<=b;n++){
  const v=rows[n-1],t=englishAt(v)
  if(!t){if(v?.web)missing=true;continue}
  const last=items[items.length-1]
  if(last&&last.src===t.src&&Math.abs(last.to-t.from)<0.05&&last.end===n-1){last.to=t.to;last.end=n;last.verses.push([n,t.from,t.to])}
  else items.push({kind:'en',k,start:n,end:n,src:t.src,from:t.from,to:t.to,verses:[[n,t.from,t.to]]})
 }
 return {items,missing}
}
// The listening order for runs of reader verses [{k,start,end}] in the chosen mode.
// Alternating modes pair each Esperanto recording with the same verses in English.
function listenQueue(runs,mode=listenMode()){
 const queue=[];let missing=false
 const en=(k,a,b)=>{const r=englishItems(k,a,b);if(r.missing)missing=true;return r.items}
 for(const {k,start,end} of runs){
  if(mode==='en'){queue.push(...en(k,start,end));continue}
  const clips=[...tracks.values()].filter(t=>t.k===k&&(t.src||t.read))
  let p=start
  while(p<=end){
   const plan=audioPlan(clips,p,end)
   if(!plan.length){
    const next=Math.min(end+1,...clips.filter(t=>t.start>p&&t.start<=end).map(t=>t.start))
    queue.push(...en(k,p,next-1));missing=true;p=next;continue
   }
   for(const t of plan){
    const eo={kind:'eo',k,start:t.start,end:t.end,track:t},pair=en(k,Math.max(t.start,p),Math.min(t.end,end))
    queue.push(...(mode==='en-eo'?[...pair,eo]:[eo,...pair]))
    p=Math.max(p,t.end+1)
   }
  }
 }
 return {queue,missing}
}
// Plays a queue made by listenQueue. light(item, verse) marks what is playing;
// done(text) runs once at the end.
function playQueue(queue,{light,done}){
 const token=serial
 let i=0,item=null
 const finish=text=>{if(token===serial)done(text)}
 const fail=e=>finish(e?.name==='NotAllowedError'?'Tap Listen again to play.':'Unable to play this recording. Please try again.')
 const next=()=>{
  if(token!==serial)return
  clearTimeout(englishTimer);audio.ontimeupdate=null
  if(!$('repeat').checked||!item)item=queue[i++]
  if(!item){finish('');return}
  if(item.kind==='eo')playEo(item);else playEn(item)
 }
 async function playEo(it){
  let src=it.track.src
  if(!src){const blob=await it.track.read();if(token!==serial)return;if(blobURL)URL.revokeObjectURL(blobURL);src=blobURL=URL.createObjectURL(blob)}
  active=it.track;englishSrc=null;light(it,it.start);audio.src=src;audio.playbackRate=+$('speed').value
  audio.onended=next;audio.play().catch(fail)
 }
 function playEn(it){
  active=it;light(it,it.start)
  const url=it.src.split('/').map(encodeURIComponent).join('/')
  let lit=it.start
  audio.ontimeupdate=()=>{
   if(token!==serial)return
   const now=audio.currentTime
   if(now<it.from-0.5||now>it.to+0.5)return // still seeking
   const v=it.verses.find(([,a,b])=>now>=a&&now<b)
   if(v&&v[0]!==lit){lit=v[0];light(it,lit)}
   // timeupdate fires about every quarter second: stop on a timer near the end.
   const left=(it.to-now)/(audio.playbackRate||1)
   if(left<=0.35){audio.ontimeupdate=null;clearTimeout(englishTimer);englishTimer=setTimeout(()=>{if(token===serial){audio.pause();next()}},Math.max(0,left*1000))}
  }
  audio.onended=next
  // Call play() straight away so phones keep the tap's permission to play.
  if(englishSrc===url&&audio.readyState>=1)audio.currentTime=it.from
  else{
   englishSrc=url
   audio.onloadedmetadata=()=>{audio.onloadedmetadata=null;if(token===serial&&Math.abs(audio.currentTime-it.from)>0.3)audio.currentTime=it.from}
   audio.src=url+'#t='+it.from
  }
  audio.playbackRate=+$('speed').value
  audio.play().catch(fail)
 }
 audio.onerror=()=>finish('Recording unavailable. Check your connection and try again.')
 next()
}
function listenFrom(v){
 const mode=listenMode()
 if(mode==='eo')return playAt(v)
 halt()
 if(hostedLoading){$('feedback').textContent='Loading recordings. Please try again in a moment.';return}
 const n=+v.ref.split(':')[1],end=Math.min(playLimit,groups.get(key).length),k=key
 const {queue,missing}=listenQueue([{k,start:n,end}],mode)
 if(!queue.length){$('feedback').textContent='No recording available for this passage.';return}
 $('listen').textContent='Audio'
 const note=missing?(mode==='en'?' · some verses have no English recording':' · some verses have no Esperanto recording, so they play in English only'):''
 playQueue(queue,{
  light(it,verse){
   if(k!==key)return
   if(it.kind==='eo')highlight(it.start,it.end);else highlight(verse,verse)
   $('now').textContent+=it.kind==='eo'?' · Esperanto':' · English'
   $('feedback').textContent=LISTEN_MODES[mode]+note
  },
  done(text){clearLight();$('listen').textContent='Listen';$('feedback').textContent=text||(end<groups.get(k).length?'End of passage.':'End of chapter.')}
 })
}
{
 const previousHalt=halt
 halt=function(){
  clearTimeout(englishTimer);audio.ontimeupdate=null;audio.onloadedmetadata=null;englishSrc=null
  previousHalt()
  if(english)$('now').textContent=LISTEN_MODES[listenMode()]
 }
}
if(typeof window.addEventListener==='function'&&hosted)window.addEventListener('load',async()=>{
 try{
  const res=await fetch('english-audio-index.json',{cache:'no-store'})
  if(res.ok&&res.headers.get('content-type')?.includes('json'))loadEnglish(await res.json())
 }catch{}
})
