
const schedule=__SCHEDULE__
function passage(reference){
 const [,name,chapter,parts]=reference.match(/^(.+) (\d+):(.+)$/)
 const code=books.find(b=>names[b]===(name==='Psalm'?'Psalms':name))
 const rows=groups.get(code+' '+chapter)
 return parts.split(',').flatMap(part=>{
  const [start,end=start]=part.trim().split('-').map(Number)
  return rows.slice(start-1,end)
 })
}
function refreshDaily(){
 const date=new Date()
 const day=[date.getMonth()+1,date.getDate()].map(n=>String(n).padStart(2,'0')).join('-')
 const ref=schedule[day]||schedule['02-28']
 const rows=passage(ref)
 $('today').textContent=date.toLocaleDateString('en-US',{weekday:'long',month:'long',day:'numeric'})
 $('dailyRef').textContent=ref
 $('dailyRef').onclick=$('readDaily').onclick=()=>go(rows[0].ref)
 $('listenDaily').onclick=()=>playDaily(rows)
 $('dailyMsg').textContent=''
 renderVerses(rows,$('daily'))
}
// The day's verses grouped into runs of consecutive verses, with the
// recordings that cover each run (the same choice the chapter player makes).
function dailyClips(rows){
 const runs=[]
 for(const v of rows){
  const k=v.ref.split(':')[0],n=+v.ref.split(':')[1],last=runs[runs.length-1]
  if(last&&last.k===k&&last.end===n-1)last.end=n
  else runs.push({k,start:n,end:n})
 }
 const queue=[];let missing=false
 for(const run of runs){
  const clips=[...tracks.values()].filter(t=>t.k===run.k&&t.src)
  const plan=audioPlan(clips,run.start,run.end)
  for(let n=run.start;n<=run.end;n++)if(!plan.some(t=>t.start<=n&&n<=t.end))missing=true
  queue.push(...plan)
 }
 return {queue,missing}
}
function playDaily(rows){
 const button=$('listenDaily'),msg=$('dailyMsg')
 if(button.dataset.playing){halt();return}
 halt()
 if(hostedLoading){msg.textContent='Loading recordings. Please try again in a moment.';return}
 if(listenMode()!=='eo'){playDailyMixed(rows);return}
 const {queue,missing}=dailyClips(rows)
 if(!queue.length){msg.textContent=hosted?'No recording of this reading yet.':'Recordings play on the website.';return}
 const token=serial,finish=text=>{if(token!==serial)return;halt();msg.textContent=text}
 button.dataset.playing='true';button.textContent='■ Stop'
 msg.textContent=missing?'Some verses of this reading have no recording yet.':''
 let i=0
 const next=()=>{
  if(token!==serial)return
  const t=queue[i++]
  if(!t){finish('');return}
  clearLight()
  for(const unit of $('daily').children){
   const [k,n]=(unit.dataset.ref||'').split(':')
   if(k===t.k&&+n>=t.start&&+n<=t.end)unit.classList.add('playing')
  }
  audio.src=t.src;audio.playbackRate=+$('speed').value
  audio.play().catch(e=>finish(e?.name==='NotAllowedError'?'Tap Listen again to play.':'Unable to play this recording. Please try again.'))
 }
 audio.onended=next
 audio.onerror=()=>finish('Recording unavailable. Check your connection and try again.')
 next()
}
function playDailyMixed(rows){
 const button=$('listenDaily'),msg=$('dailyMsg'),runs=[]
 for(const v of rows){
  const k=v.ref.split(':')[0],n=+v.ref.split(':')[1],last=runs[runs.length-1]
  if(last&&last.k===k&&last.end===n-1)last.end=n
  else runs.push({k,start:n,end:n})
 }
 const {queue,missing}=listenQueue(runs)
 if(!queue.length){msg.textContent='No recording of this reading yet.';return}
 button.dataset.playing='true';button.textContent='■ Stop'
 msg.textContent=missing?'Some verses of this reading have no recording yet.':''
 playQueue(queue,{
  light(it,verse){
   clearLight()
   for(const unit of $('daily').children){
    const [k,n]=(unit.dataset.ref||'').split(':')
    if(k===it.k&&(it.kind==='eo'?+n>=it.start&&+n<=it.end:+n===verse))unit.classList.add('playing')
   }
  },
  done(text){halt();msg.textContent=text}
 })
}
let midnight
// Use the existing verse selection, or a saved reading position from a previous visit.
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
function showHome(){
 halt();closeSettings();player.hidden=true
 document.body.classList.remove('quiet')
 $('focus').textContent='Focus'
 document.body.classList.add('home')
 $('home').hidden=false
 $('interlinear').replaceChildren()
 applySettings()
 document.documentElement.dataset.reading='parallel'
 $('bookTitle').textContent='La Sankta Biblio'
 $('biblio-tagline').hidden=false
 $('londona').hidden=$('edition').hidden=true
 const last=lastReadingVerse()
 $('resume').hidden=false
 $('resume').classList.toggle('is-start',!last)
 if(last){
  $('resume').textContent='Continue reading · '+label(last.ref)+' →'
  $('resume').onclick=()=>go(last.ref)
 }else{
  $('resume').textContent='Start reading'
  $('resume').onclick=()=>openChapter('JOH 1')
 }
 refreshDaily()
 const now=new Date()
 clearTimeout(midnight)
 midnight=setTimeout(showHome,now.setHours(24,0,0,0)-Date.now()+100)
}
function leaveHome(){
 if(!document.body||$('home').hidden)return
 clearTimeout(midnight)
 if($('listenDaily').dataset.playing)halt()
 $('home').hidden=true
 $('daily').replaceChildren()
 document.body.classList.remove('home')
 if(location.hash!=='#read')history.pushState(null,'','#read')
 window.scrollTo(0,0)
}
function openChapter(k){
 key=k
 render()
 window.scrollTo(0,0)
}
function setupHome(){
 const book=$('pickBook'),chapter=$('pickChapter'),verse=$('pickVerse')
 options(book,[['','Select a book'],...books.map(b=>[b,names[b]])])
 chapter.onchange=()=>{
  const rows=groups.get(chapter.value)
  verse.disabled=!rows
  options(verse,[['','All'],...(rows||[]).map(v=>[v.ref,v.ref.split(':')[1]])])
 }
 book.onchange=()=>{
  chapter.disabled=!book.value
  options(chapter,book.value?keys.filter(k=>k.startsWith(book.value+' ')).map(k=>[k,k.split(' ')[1]]):[['','—']])
  chapter.onchange()
 }
 book.onchange()
 $('jump').onsubmit=e=>{
  e.preventDefault()
  if(verse.value)go(verse.value)
  else openChapter(chapter.value)
 }
 books.forEach((b,i)=>{
  const button=el('button',names[b])
  button.onclick=()=>openChapter(keys.find(k=>k.startsWith(b+' ')))
  $(i<39?'oldBooks':i<66?'newBooks':'apocryphaBooks').append(button)
 })
 $('homeSearch').onsubmit=e=>{
  e.preventDefault()
  $('query').value=$('homeQuery').value.trim().replace(/^Psalm (?=\d)/i,'Psalms ')
  $('find').onclick()
 }
 window.addEventListener('hashchange',()=>{
  if(location.hash==='#read')resumeReading()
  else showHome()
 })
}
if(document.body)setupHome()
if(document.body&&location.hash!=='#read')showHome()
else resumeReading()
