// The controls and live state must never come from a stale cache.
self.addEventListener('install', event => event.waitUntil(self.skipWaiting()))
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()))
self.addEventListener('fetch', event => {
 if(event.request.mode==='navigate')event.respondWith(fetch(event.request).catch(()=>new Response(
 '<meta charset="utf-8"><meta name="viewport" content="width=device-width"><p>RadioSync necesita conexión a la Raspberry.</p><a href="/">Reintentar</a>',
 {headers:{'Content-Type':'text/html;charset=utf-8'}})))
})
