const fs=require('fs'),assert=require('assert')
class Element{
 constructor(){this.selectedIndex=0;this.children=[];this.dataset={};this.style={setProperty(){}};this.checked=false;this.classList={add(){},remove(){}}}
 append(...c){this.children.push(...c)}
 replaceChildren(...c){this.children=c}
 scrollIntoView(){}
 showModal(){} load(){} pause(){} play(){return Promise.resolve()} removeAttribute(k){delete this[k]} addEventListener(){} setAttribute(){}
}
const nodes={},document={addEventListener(){},documentElement:new Element(),getElementById:id=>nodes[id]??=new Element(),createElement:()=>new Element(),createTextNode:t=>t,querySelectorAll:()=>[]}
const location={protocol:"file:"},window={scrollTo(){}},localStorage={getItem(k){return k==='eo-verse-reader'?'{"translation":"bsb"}':'{}'},setItem(){}}
document.getElementById('count').value='5'
const js=fs.readFileSync('index.html','utf8').split('<script>')[1].split('</script>')[0]
eval(js+`
(async()=>{
 $('book').value='GEN';$('book').onchange();$('chapter').value='GEN 50';$('chapter').onchange()
 const src='audio/Collection #1/01-genezo-50-'
 loadHosted([
  {k:'GEN 50',start:1,end:11,src:src+'01-11.mp3'},
  {k:'GEN 50',start:12,end:21,src:src+'12-21.mp3'},
  {k:'GEN 50',start:22,end:26,src:src+'22-26.MP3'},
  {k:'GEN 50',start:27,end:28,src:src+'27-28.mp3'},
  {k:'GEN 50',start:1,end:1,src:'audio/../bad.mp3'},
  {k:'GEN 50',start:1,end:1,src:'https://example.org/f.mp3'}
 ])
 assert.equal(tracks.size,3)
 assert.deepEqual($('sectionRange').children.map(x=>x.value),['all','1-11','12-21','22-26'])
 $('sectionRange').value='12-21';$('sectionRange').onchange()
 $('playSelection').onclick()
 assert.equal(active.start,12);assert.equal(active.end,21)
 assert.equal(audio.src,'audio/Collection%20%231/01-genezo-50-12-21.mp3')
 assert.equal($('interlinear').children.filter(x=>!x.hidden).length,10)
 audio.onended();assert.equal($('feedback').textContent,'End of passage.')
 $('playHere').onclick();assert.equal(active.start,1)
 audio.onended();assert.equal(active.start,12)
 audio.onended();assert.equal(active.start,22)
 audio.onended();assert.equal($('feedback').textContent,'End of chapter.')
 $('stop').onclick();assert.equal(active,null);assert.equal(audio.src,undefined)
 playLimit=15;playAt(groups.get(key)[14]);assert.equal(active.start,12)
 assert($('feedback').textContent.includes('outside your selection'))
 audio.onerror();assert($('feedback').textContent.includes('unavailable'))
 $('stop').onclick();tracks.clear()
 loadHosted(['audio/01-genezo-50-01-11.mp3'])
 assert.equal(tracks.size,1)
 $('playHere').onclick();audio.onended()
 assert.equal($('feedback').textContent,'No following track loaded.')
 $('stop').onclick()
 // Same-start alternatives and overlaps as found in the actual VPS report.
 tracks.clear()
 const clip=(k,start,end,provisional=false)=>({k,start,end,src:'audio/'+k+'-'+start+'-'+end+'.mp3',provisional})
 $('chapter').value='GEN 40';$('chapter').onchange()
 loadHosted([clip('GEN 40',1,8),clip('GEN 40',8,15),clip('GEN 40',16,23)])
 $('playHere').onclick();assert.equal(active.start,1)
 audio.onended();assert.equal(active.start,8)
 assert($('feedback').textContent.includes('overlap'))
 audio.onended();assert.equal(active.start,16)
 audio.onended();assert.equal($('feedback').textContent,'End of chapter.')
 $('stop').onclick();tracks.clear()
 $('book').value='HOS';$('book').onchange();$('chapter').value='HOS 10';$('chapter').onchange()
 loadHosted([clip('HOS 10',1,8),clip('HOS 10',1,9),clip('HOS 10',9,15)])
 assert.deepEqual($('sectionRange').children.map(x=>x.value),['all','1-8','9-15'])
 $('playHere').onclick();assert.equal(active.end,8)
 audio.onended();assert.equal(active.start,9)
 audio.onended();assert.equal($('feedback').textContent,'End of chapter.')
 $('stop').onclick();tracks.clear()
 $('book').value='MAT';$('book').onchange();$('chapter').value='MAT 26';$('chapter').onchange()
 loadHosted([clip('MAT 26',1,46),clip('MAT 26',47,56),clip('MAT 26',47,68),clip('MAT 26',69,75)])
 $('playHere').onclick();audio.onended();assert.equal(active.end,68)
 audio.onended();assert.equal(active.start,69)
 $('stop').onclick();tracks.clear()
 $('book').value='PSA';$('book').onchange();$('chapter').value='PSA 3';$('chapter').onchange()
 loadHosted([clip('PSA 3',1,8,true)])
 $('playHere').onclick();assert($('feedback').textContent.includes('not yet verified'))
 assert($('sectionRange').children[1].textContent.includes('unverified'))
 $('stop').onclick()

 // English-only and paired playback must cover the actual Esperanto clip,
 // not assume the original recordings have individual verse boundaries.
 tracks.clear();webTracks.clear()
 $('book').value='GEN';$('book').onchange();$('chapter').value='GEN 50';$('chapter').onchange()
 loadHosted([clip('GEN 50',1,2),clip('GEN 50',3,4)])
 loadWebHosted({version:1,edition:'historical-web',tracks:[
  {ref:'GEN 50:1',src:'audio-web/GEN/50/1.mp3'},
  {ref:'GEN 50:2',src:'audio-web/GEN/50/2.mp3'},
  {ref:'GEN 50:3',src:'https://example.com/3.mp3'}
 ]})
 assert.equal(webTracks.size,2)
 $('audioMode').value='en-eo';$('audioMode').onchange()
 assert.equal($('translation').value,'historic')
 $('playHere').onclick()
 assert.equal(active.language,'English');assert.equal(active.start,1)
 audio.onended();assert.equal(active.start,2)
 audio.onended();assert.equal(active.language,'Esperanto');assert.equal(active.end,2)
 audio.onended();assert($('feedback').textContent.includes('gap'));assert.equal(active,null)
 $('audioMode').value='eo-en';$('audioMode').onchange();$('playHere').onclick()
 assert.equal(active.language,'Esperanto')
 audio.onended();assert.equal(active.language,'English');assert.equal(active.start,1)
 audio.onended();assert.equal(active.start,2)
 $('stop').onclick()
 $('audioMode').value='en';$('audioMode').onchange();playLimit=1;playAt(groups.get(key)[0])
 assert.equal(active.language,'English');audio.onended();assert.equal($('feedback').textContent,'End of passage.')
 $('audioMode').value='eo';$('audioMode').onchange()
 console.log('PASS bilingual order, exact English references, unsafe URL rejection and gap handling')
 console.log('PASS VPS overlap cases, alternate clip choice and provisional notice')
 console.log('PASS hosted direct URLs, section playback, continuous chapter, missing clip, boundaries and media error')
})().catch(e=>{console.error(e);process.exitCode=1});
`)
