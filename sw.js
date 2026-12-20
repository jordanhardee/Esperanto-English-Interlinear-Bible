const prefix='biblio-'+self.registration.scope+'-',cacheName=prefix+'v30-word-and-daily-audio';
self.addEventListener('install',event=>event.waitUntil(caches.open(cacheName).then(c=>/* Biblio fresh precache */Promise.all(['Interactive.html','about.html','faq.html','forkme_right_red_aa0000.png','Chapters.html','reader.webmanifest','icon192.png','icon512.png'].map(async name=>{
 const core=['Interactive.html','about.html','faq.html'].includes(name);
 try{
  const url=new URL(name==='Interactive.html'?'index.html':name,self.registration.scope);
  const response=await fetch(url,{cache:'reload'});
  if(!response.ok)throw Error('Unable to cache '+name);
  await c.put(name,response)
 }catch(error){if(core)throw error}
}))).then(()=>self.skipWaiting())));
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith(prefix)&&k!==cacheName).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',e=>{
 if(e.request.method!=='GET'||!e.request.url.startsWith(self.registration.scope))return;
 let name=e.request.url.slice(self.registration.scope.length).split('?')[0];
 if(name.toLowerCase()==='start.html'){e.respondWith(Response.redirect(new URL('./',self.registration.scope)));return}
 if(!name||name==='index.html')name='Interactive.html';
 if(name.startsWith('chapters/')){e.respondWith(fetch(e.request,{cache:'no-cache'}).catch(()=>Response.redirect(new URL('../Interactive.html',e.request.url))));return}
 // Biblio online-first HTML: do not let old About/FAQ pages outlive the reader.
 if(['Interactive.html','about.html','faq.html','Chapters.html'].includes(name)){
  e.respondWith(caches.open(cacheName).then(async c=>{
   try{
    const response=await fetch(e.request,{cache:'no-cache'});
    if(response.ok)e.waitUntil(c.put(name,response.clone()).catch(()=>{}));
    return response
   }catch{return (await c.match(name))||Response.error()}
  }));return
 }
 if(['Interactive.html','about.html','faq.html','forkme_right_red_aa0000.png','Chapters.html','reader.webmanifest','icon192.png','icon512.png'].includes(name))e.respondWith(caches.open(cacheName).then(async c=>await c.match(name)||fetch(e.request)))
})
