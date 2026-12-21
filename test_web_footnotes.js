// Verify actual embedded note data and the shipped renderer without requiring a browser.
const fs=require('node:fs'),assert=require('node:assert/strict'),vm=require('node:vm');
const html=fs.readFileSync(__dirname+'/reader.html','utf8');
const data=JSON.parse(fs.readFileSync(__dirname+'/web-footnotes.json','utf8'));
const script=html.match(/<script id="biblio-web-footnotes">const WEB_FOOTNOTES=(.*?);<\/script>/s);
assert(script);assert.deepEqual(JSON.parse(script[1]),data.notes);
assert.equal(Object.values(data.notes).flat().length,1231);
assert.equal(Object.keys(data.notes).length,1116);
assert.equal(data.headingNoteCount,3);
assert.equal(data.excludedCrossReferences,340);
for(const ref of ['LUK 17:36','ACT 8:37','ACT 15:34','ACT 24:7'])assert(data.notes[ref]?.length>0);
class Element{
 constructor(tag,text='',cls=''){this.tag=tag;this.textContent=text;this.className=cls;this.children=[];this.dataset={};this.parent=null}
 append(...nodes){for(const n of nodes){this.children.push(n);if(n instanceof Element)n.parent=this}}
 after(node){const index=this.parent.children.indexOf(this);this.parent.children.splice(index+1,0,node);node.parent=this.parent}
 replaceChildren(){this.children=[]}
}
const elements=new Map(),$=id=>{if(!elements.has(id))elements.set(id,new Element('div'));return elements.get(id)};
$('translation').value='web';$('glossMode').value='all';
const target=new Element('div');target.id='interlinear';
const context=vm.createContext({WEB_FOOTNOTES:data.notes,DATA:{entries:[['English','test']]},
 $,names:{HEB:'Hebrews',PSA:'Psalms',ACT:'Acts',ROM:'Romans',GEN:'Genesis'},
 el:(...args)=>new Element(...args),document:{createTextNode:text=>text},bookmarkActions:()=>new Element('div','','bookmark-actions')});
const renderer=html.slice(html.indexOf('function webFootnoteList(v){'),html.indexOf('function applySettings(){'));
vm.runInContext(renderer,context);
function verse(ref,extra={}){return {ref,text:'Testo',g:[0],web:'English',asv:'ASV',...extra}}
const expected='TR adds “and set him over the works of your hands”';
const heb=verse('HEB 2:7');
context.renderVerses([heb],target);
assert.deepEqual(target.children[0].children.map(n=>n.className),['verse','asv','web-footnotes','bookmark-actions']);
let note=target.children[0].children[2].children[0];
assert.equal(note.children[0].textContent,'WEB footnote: ');
assert.equal(note.children[1],expected);
const gap=verse('ACT 8:37',{web:''});
context.renderVerses([gap],target);
assert(target.children[0].children[1].children[0].startsWith('No main-text verse'));
assert(target.children[0].children[2].children[0].children[1].includes('Philip said'));
let heading=context.webFootnoteList(verse('PSA 46:1'));
assert.equal(heading.children[0].children[0].textContent,'WEB heading footnote: ');
const moved=context.webFootnoteList(verse('ROM 16:25',{webRef:'ROM 14:24'}));
assert.equal(moved.children[0].children[0].textContent,'WEB footnote (16:25): ');
assert.equal(context.webFootnoteList(verse('ROM 16:27',{webRef:'ROM 14:26'})).children[0].children[0].textContent,'WEB footnote: ');
assert.equal(context.webFootnoteList(verse('GEN 1:2')),null);
$('translation').value='asv';context.renderVerses([heb],target);
assert.deepEqual(target.children[0].children.map(n=>n.className),['verse','asv','bookmark-actions']);
assert.equal(target.children[0].children[1].children[0],'ASV');
$('translation').value='kjv';target.replaceChildren();context.renderVerses([{...heb,kjv:'KJV'}],target);
assert.deepEqual(target.children[0].children.map(n=>n.className),['verse','asv','bookmark-actions']);
assert.equal(target.children[0].children[1].children[0],'KJV');
$('translation').value='web';target.id='daily';context.renderVerses([heb],target);
assert.deepEqual(target.children[0].children.map(n=>n.className),['verse','asv','web-footnotes']);
assert(html.includes('.noEnglish .web-footnotes{display:none!important}'));
console.log('PASS all 1,231 published notes embedded, correct placement, four blank-verse notes, Psalm heading, Romans mapping, ASV, KJV and daily display');
