// Exercise the shipped bookmark implementation without needing a browser binary.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync(__dirname + '/learn.js','utf8');
const html = fs.readFileSync(__dirname + '/reader.html','utf8');
const from = (a,b) => {
  const i = source.indexOf(a), j = source.indexOf(b,i);
  assert(i >= 0 && j > i);
  return source.slice(i,j);
};
class Element {
  constructor(tag,text='',cls='') {
    this.tagName=tag;this.textContent=text;this.className=cls;this.dataset={};
    this.attributes={};this.children=[];this.style={};this.hidden=false;
  }
  append(...children){this.children.push(...children)}
  replaceChildren(){this.children=[];this.textContent=''}
  setAttribute(k,v){this.attributes[k]=v}
  querySelectorAll(selector){
    return this.children.filter(x=>x instanceof Element).flatMap(x=>
      [...(selector==='[data-bookmark-ref]'&&x.dataset.bookmarkRef?[x]:[]),...x.querySelectorAll(selector)]);
  }
  querySelector(selector){return this.children.find(x=>x.className===selector.slice(1))}
  scrollIntoView(options){this.scrolled=options}
  close(){this.open=false}
  showModal(){this.open=true}
}
const names={GEN:'Genesis'}, verses=[1,2,3].map(n=>({ref:'GEN 1:'+n,text:'Verse '+n,web:'English '+n,asv:'English '+n}));
const old={marks:['GEN 1:1'],afterMarks:['GEN 1:1','GEN 1:3'],words:[{word:'test',en:'test',ref:'GEN 1:1'}],recent:['GEN 1']};
const persisted=new Map([['learn10',JSON.stringify(old)]]);
function setup(){
  const nodes=new Map();
  const $=id=>{if(!nodes.has(id))nodes.set(id,new Element('div'));return nodes.get(id)};
  const list=$('results'),panel=$('panel');
  const localStorage={getItem:k=>persisted.get(k),setItem:(k,v)=>persisted.set(k,v)};
  const context=vm.createContext({$,list,panel,names,groups:new Map([['GEN 1',verses]]),
    el:(...args)=>new Element(...args),document:{createTextNode:s=>s},localStorage,alert:()=>assert.fail('storage error'),confirm:()=>true,
    save(){},webFootnoteList:()=>null,go(ref){context.lastGo=ref}});
  vm.runInContext(from('let db=','function beforeRender()') +
    from('function hasBookmark(','const wordPlayer=') +
    from('function result(','function openSaved(') +
    source.slice(source.indexOf("$('clearHistory').onclick="),source.indexOf("$('find').onclick=")),context);
  for(const v of verses){
    const unit=new Element('section');
    unit.append(new Element('div'),new Element('p'),context.bookmarkActions(v));
    $('interlinear').append(unit);
    // Mimic querySelector descending into the controls row.
    unit.querySelector=selector=>unit.children[2].querySelector(selector);
  }
  return {$,context,list,panel,buttons:n=>$('interlinear').children[n-1].children[2].children,
    read:()=>JSON.parse(persisted.get('learn10'))};
}
let a=setup(), [on]=a.buttons(1);
assert.equal(a.buttons(1).length,1);
assert.equal(on.attributes['aria-pressed'],'true');
assert.deepEqual(a.read().marks,['GEN 1:1','GEN 1:3']);
assert.equal(a.read().afterMarks,undefined);
assert.equal(a.buttons(3)[0].attributes['aria-pressed'],'true');
a.buttons(2)[0].onclick();
assert.deepEqual(a.read().marks,['GEN 1:2','GEN 1:1','GEN 1:3']);
a=setup();
assert.equal(a.buttons(2)[0].attributes['aria-pressed'],'true');
a.context.shelf('marks');assert.equal(a.list.children.length,3);
const [open,remove]=a.list.children[0].children;
assert.equal(open.children[0].textContent,'Genesis 1:2');
open.onclick();assert.equal(a.context.lastGo,'GEN 1:2');
remove.onclick();assert.deepEqual(a.read().marks,['GEN 1:1','GEN 1:3']);
assert.equal(a.buttons(2)[0].attributes['aria-pressed'],'false');
a.context.verseMenu(verses[2]);a.$('bookmark').onclick();
assert.deepEqual(a.read().marks,['GEN 1:1']);
a.$('clearHistory').onclick();
assert.deepEqual(a.read().recent,[]);assert.deepEqual(a.read().words,old.words);
assert.deepEqual(a.read().marks,['GEN 1:1']);
a.context.shelf('words');assert.equal(a.list.children.length,1);
a.context.shelf('historyTab');assert.equal(a.list.textContent,'No reading history.');
assert(html.includes("unit.append(line,english);if(target.id==='interlinear')unit.append(bookmarkActions(v));target.append(unit)"));
assert(html.includes(from('function hasBookmark(','const wordPlayer=')));
assert(!html.includes('id="bookmarkAfter"'));
console.log('PASS legacy bookmark conversion, single verse bookmark, persistence, removal, verse menu, history and word preservation');

// Exercise the actual first-visit/returning-reader shortcut logic separately.
const home=fs.readFileSync(__dirname+'/home.js','utf8');
const showHome=home.slice(home.indexOf('function lastReadingVerse(){'),home.indexOf('function leaveHome(){'));
function shortcut(previous,verseValue=''){
  const nodes=new Map(), classes=new Set();
  const $=id=>{if(!nodes.has(id))nodes.set(id,new Element('div'));return nodes.get(id)};
  $('verse').value=verseValue;
  $('resume').classList={toggle:(name,on)=>on?classes.add(name):classes.delete(name)};
  const ctx=vm.createContext({$,saved:previous,key:'GEN 1',keys:['GEN 1','JOH 1'],
    groups:new Map([['GEN 1',verses]]),current:()=>verses[Number(verseValue)],
    player:{},document:{body:{classList:{add(){},remove(){}}},documentElement:{dataset:{}}},
    halt(){},closeSettings(){},applySettings(){},refreshDaily(){},clearTimeout(){},setTimeout(){},
    label:r=>r,go:r=>{ctx.destination=r},openChapter:k=>{ctx.destination=k}});
  vm.runInContext('let midnight;'+showHome+';showHome()',ctx);
  assert.equal($('biblio-tagline').hidden,false);
  assert.equal($('londona').hidden,true);assert.equal($('edition').hidden,true);
  const button=$('resume');button.onclick();
  const initial=ctx.destination;ctx.destination=null;ctx.resumeReading();assert.equal(ctx.destination,initial);
  return {text:button.textContent,hidden:button.hidden,start:classes.has('is-start'),dest:ctx.destination};
}
assert.deepEqual(shortcut({key:'GEN 1',verse:''}),{text:'Start reading',hidden:false,start:true,dest:'JOH 1'});
assert.deepEqual(shortcut({}),{text:'Start reading',hidden:false,start:true,dest:'JOH 1'});
assert.deepEqual(shortcut({key:'GEN 1',verse:'1'}),{text:'Continue reading · GEN 1:2 →',hidden:false,start:false,dest:'GEN 1:2'});
assert.deepEqual(shortcut({},'2'),{text:'Continue reading · GEN 1:3 →',hidden:false,start:false,dest:'GEN 1:3'});
console.log('PASS Read and home shortcut open John 1 for first visits and resume the saved verse');
