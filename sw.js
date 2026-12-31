'use strict';
// Zmiana numeru po zmianie plików strony. Dane mają osobną pamięć.
const prefix='apol-v2:'+self.registration.scope+':';
const CACHE_NAME = prefix+'ui-2.2.6-gradient-kart';
const DATA = prefix+'plans';
const CORE = ['./index.html','./style.css','./icons.js','./core.js','./app.js','./manifest.json',
  './icon-192.png','./icon-512.png','./assets/400.woff','./assets/700.woff','./assets/jezioro.webp','./wykladowcy.json'];
const base = self.registration.scope;
const clean = name=>new URL(name,base).href;
self.addEventListener('install',e=>e.waitUntil((async()=>{
  const cache=await caches.open(CACHE_NAME);
  await cache.addAll(CORE.map(p=>new Request(clean(p),{cache:'reload'})));
  await self.skipWaiting();
})()));
self.addEventListener('activate',e=>e.waitUntil((async()=>{
  await Promise.all((await caches.keys()).filter(k=>k.startsWith(prefix+'ui-')&&k!==CACHE_NAME).map(k=>caches.delete(k)));
  await self.clients.claim();
})()));
self.addEventListener('fetch',e=>{
  if(e.request.method!=='GET'||!e.request.url.startsWith(base))return;
  const u=new URL(e.request.url),key=u.origin+u.pathname;
  if(e.request.mode==='navigate'&&(key===base||key===clean('index.html'))){
    e.respondWith(caches.open(CACHE_NAME).then(async c=>(await c.match(clean('index.html')))||fetch(e.request)));
    return;
  }
  if(CORE.some(name=>clean(name)===key)){
    e.respondWith(caches.open(CACHE_NAME).then(async c=>(await c.match(key))||fetch(e.request)));
    return;
  }
  // Zapamiętuj tylko sprawdzoną strukturę. Status zawsze pochodzi z sieci.
  if(!/^data\/[a-z0-9-]+\.json$/.test(key.slice(base.length))||key===clean('data/status.json'))return;
  e.respondWith((async()=>{
    const c=await caches.open(DATA);
    try{
      const res=await fetch(e.request);
      if(!res.ok)throw Error('HTTP '+res.status);
      const value=await res.clone().json();
      if(!(key===clean('data/profiles.json')?Array.isArray(value):Array.isArray(value.zajecia)&&value.updatedAt))throw Error('JSON');
      await c.put(key,res.clone()).catch(()=>{});
      return res;
    } catch {
      return (await c.match(key))||Response.error();
    }
  })());
});
