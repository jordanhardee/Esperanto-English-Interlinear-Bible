// Test the actual worker with a mocked network and CacheStorage.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync(__dirname+'/sw.js','utf8');
const events={},stored=new Map(),requests=[];
let online=true, skipped=false;
const scope='https://biblio.example/',cache={
  match:async key=>stored.get(key)?.clone(),
  put:async(key,value)=>{stored.set(key,value.clone())}
};
const context=vm.createContext({
  self:{registration:{scope},addEventListener:(name,fn)=>events[name]=fn,
    skipWaiting:async()=>{skipped=true},clients:{claim:async()=>{}}},
  caches:{open:async()=>cache,keys:async()=>[],delete:async()=>{}},URL,Response,Error,
  fetch:async(req,options)=>{
    const url=typeof req==='string'?req:req.url||req.href;
    requests.push([url,options?.cache]);
    if(!online)throw Error('Offline');
    if(url.endsWith('icon512.png'))return new Response('not found',{status:404});
    return new Response('Fresh '+url);
  }
});
vm.runInContext(source,context);
(async()=>{
  let pending;
  events.install({waitUntil:p=>{pending=p}});
  await pending;
  assert(skipped);
  assert.equal(await stored.get('Interactive.html').text(),'Fresh '+scope+'index.html');
  assert(stored.has('about.html')&&stored.has('faq.html'));
  assert(!stored.has('icon512.png')); // Missing optional assets don't prevent activation.
  assert(requests.every(([,mode])=>mode==='reload'));
  async function navigate(path){
    let response;const writes=[];
    events.fetch({request:{method:'GET',url:scope+path},respondWith:p=>response=p,waitUntil:p=>writes.push(p)});
    const result=await response;await Promise.all(writes);return result.text()
  }
  stored.set('about.html',new Response('Stale About'));
  assert.equal(await navigate('about.html'),'Fresh '+scope+'about.html');
  assert.equal(requests.at(-1)[1],'no-cache');
  assert.equal(await navigate('faq.html'),'Fresh '+scope+'faq.html');
  assert.equal(await navigate('index.html?biblio-panel=search'),'Fresh '+scope+'index.html?biblio-panel=search');
  online=false;
  assert.equal(await navigate('about.html'),'Fresh '+scope+'about.html');
  assert.equal(await navigate('faq.html'),'Fresh '+scope+'faq.html');
  assert.equal(await navigate('index.html'),'Fresh '+scope+'index.html?biblio-panel=search');
  console.log('PASS fresh online HTML, offline fallback, precache revalidation and missing optional asset');
})().catch(error=>{console.error(error);process.exitCode=1});
