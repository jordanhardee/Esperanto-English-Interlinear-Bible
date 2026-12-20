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
const old={marks:['GEN 1:1'],words:[{word:'test',en:'test',ref:'GEN 1:1'}],recent:['GEN 1']};
const persisted=new Map([['learn10',JSON.stringify(old)]]);
function setup(){
  const nodes=new Map();
  const $=id=>{if(!nodes.has(id))nodes.set(id,new Element('div'));return nodes.get(id)};
  const list=$('results'),panel=$('panel');
  const localStorage={getItem:k=>persisted.get(k),setItem:(k,v)=>persisted.set(k,v)};
  const context=vm.createContext({$,list,panel,names,groups:new Map([['GEN 1',verses]]),
    el:(...args)=>new Element(...args),document:{createTextNode:s=>s},localStorage,alert:()=>assert.fail('storage error'),confirm:()=>true,
    save(){},go(ref){context.lastGo=ref}});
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
let a=setup(), [on,after]=a.buttons(1);
assert.equal(on.attributes['aria-pressed'],'true');assert.equal(after.attributes['aria-pressed'],'false');
after.onclick();
assert.deepEqual(a.read().marks,old.marks);assert.deepEqual(a.read().afterMarks,['GEN 1:1']);
assert.equal(after.attributes['aria-pressed'],'true');
a=setup();[on,after]=a.buttons(1);
assert.equal(after.attributes['aria-pressed'],'true');assert.equal(on.attributes['aria-pressed'],'true');
a.context.shelf('marks');assert.equal(a.list.children.length,2);
const [open,remove]=a.list.children[1].children;
assert.equal(open.children[0].textContent,'After Genesis 1:1');
open.onclick();assert.equal(a.context.lastGo,'GEN 1:1');assert.equal(after.scrolled.block,'center');
remove.onclick();assert.deepEqual(a.read().marks,old.marks);assert.deepEqual(a.read().afterMarks,[]);
assert.equal(after.attributes['aria-pressed'],'false');
a.context.verseMenu(verses[2]);a.$('bookmarkAfter').onclick();
assert.deepEqual(a.read().afterMarks,['GEN 1:3']);
assert.equal(a.buttons(3)[1].attributes['aria-pressed'],'true');
a.buttons(2)[0].onclick();assert.deepEqual(a.read().marks,['GEN 1:2','GEN 1:1']);
a.$('clearHistory').onclick();
assert.deepEqual(a.read().recent,[]);assert.deepEqual(a.read().words,old.words);
assert.deepEqual(a.read().afterMarks,['GEN 1:3']);assert.deepEqual(a.read().marks,['GEN 1:2','GEN 1:1']);
a.context.shelf('words');assert.equal(a.list.children.length,1);
a.context.shelf('historyTab');assert.equal(a.list.textContent,'No reading history.');
assert(html.includes("unit.append(line,english);if(target.id==='interlinear')unit.append(bookmarkActions(v));target.append(unit)"));
assert(html.includes(from('function hasBookmark(','const wordPlayer=')));
console.log('PASS old storage, independent verse and place bookmarks, persistence, exact resume, removal, verse menu, history and word preservation');
