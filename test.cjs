const fs=require('fs'),assert=require('assert')
class Element{
 constructor(){this.selectedIndex=0;this.children=[];this.dataset={};this.style={setProperty(){}};this.checked=true}
 append(...c){this.children.push(...c)}
 replaceChildren(...c){this.children=c}
 scrollIntoView(){}
 showModal(){} load(){} pause(){} removeAttribute(){} addEventListener(){} setAttribute(){}
}
const nodes={},document={addEventListener(){},documentElement:new Element(),getElementById:id=>nodes[id]??=new Element(),createElement:()=>new Element(),createTextNode:t=>t,querySelectorAll:()=>[]}
const location={protocol:"file:"},window={scrollTo(){}},localStorage={getItem(k){return k==='eo-verse-reader'?'{"translation":"bsb"}':'{}'},setItem(){}}
document.getElementById('count').value='5'
const js=fs.readFileSync('index.html','utf8').split('<script>')[1].split('</script>')[0]
eval(js+`
assert.equal($('translation').value,'web');
assert.equal(Object.keys(schedule).length,365)
for(const ref of Object.values(schedule)){
 const [chapter,numbers]=ref.split(':')
 const expected=[]
 for(const part of numbers.split(',')){
  const [first,last=first]=part.split('-').map(Number)
  for(let n=first;n<=last;n++)expected.push(chapter.replace(/^Psalm /,'Psalms ')+':'+n)
 }
 assert.deepEqual(passage(ref).map(v=>label(v.ref)),expected)
}
let seen=0,pages=0;
while(true){
 pages++
 const lines=$('interlinear').children
 assert(lines.length)
 for(const [i,unit] of lines.entries()){
 const v=DATA.verses[seen++],[l,en]=unit.children
 assert.equal(l.dataset.ref,v.ref)
 assert.equal(en.dataset.ref,v.ref)
 assert.equal(en.children.length,v.webRef?2:1)
 if(v.webRef)assert(en.children[1].textContent.includes("WEB Romans 14:"))
 assert.equal(l.children.slice(1).map(c=>c.children[0].textContent).join(' '),v.text.trim().replace(/\\s+/g,' '))
 if(v.web)assert.equal(en.children[0],v.web)
 else assert(en.children[0].includes('No main-text'))
 }
 if($('next').disabled)break
 move(1)
}
assert.equal(seen,31102)
function lookup(book,chapter,verse,word){
 $('book').value=book;$('book').onchange();$('chapter').value=book+' '+chapter;$('chapter').onchange()
 const row=$('interlinear').children[verse-1].children[0]
 return row.children.slice(1).find(c=>c.children[0].textContent.replace(/[.,;:!?]/g,'')===word)
}
const priest=lookup('GEN',14,18,'pastro')
assert.equal(priest.children[1].textContent,'priest')
priest.onclick()
assert($('meaning').textContent.includes('priest / pastor'))
$('glossMode').value='all';$('glossMode').oninput()
assert.equal(lookup('GEN',14,18,'pastro').children[1].textContent,'priest / pastor')
$('glossMode').value='reading';$('glossMode').oninput()
assert.equal(lookup('PSA',116,2,'klinis').children[1].textContent,'inclined')
assert.equal(lookup('JOH',8,6,'klinis').children[1].textContent,'bent down')
assert.equal(lookup('JOH',21,20,'klinis').children[1].textContent,'leaned')
$('book').value='ACT';$('book').onchange();$('chapter').value='ACT 8';$('chapter').onchange()
$('verse').value='36';$('verse').onchange()
assert.equal($('interlinear').children[36].dataset.ref,'ACT 8:37')
assert.equal(pages,1189)
for (const id of ['showASV','showGloss']){$(id).checked=false;$(id).oninput()}
assert.equal($('interlinear').className,'noEnglish noGloss')
console.log({seen,chapters:pages})
`)
