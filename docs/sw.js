/* v146: web app "Meus feeds". Guarda a ultima versao vista para abrir sem internet. Sem notificacoes.
   Paginas, feeds e dados: rede primeiro (sempre o mais novo) e a copia guardada so quando nao ha rede.
   CSS, scripts e icones (o ?v= muda quando o arquivo muda): copia guardada primeiro. */
var CACHE='meus-feeds-v146';
self.addEventListener('install',function(e){self.skipWaiting();
 e.waitUntil(caches.open(CACHE).then(function(c){return c.addAll(['./','busca/','favicon.svg']).catch(function(){})}))});
self.addEventListener('activate',function(e){e.waitUntil(caches.keys().then(function(ks){
 return Promise.all(ks.filter(function(k){return k!=CACHE}).map(function(k){return caches.delete(k)}))}).then(function(){return self.clients.claim()}))});
self.addEventListener('fetch',function(e){var r=e.request,u=new URL(r.url);
 if(r.method!='GET'||u.origin!=location.origin)return;
 var fixo=/\.(css|js|png|svg)$/.test(u.pathname)&&!/sw\.js$/.test(u.pathname);
 if(fixo){e.respondWith(caches.match(r).then(function(m){return m||fetch(r).then(function(res){
   if(res.ok){var cp=res.clone();caches.open(CACHE).then(function(c){c.put(r,cp)})}return res})}));return}
 e.respondWith(fetch(r).then(function(res){if(res.ok){var cp=res.clone();caches.open(CACHE).then(function(c){c.put(r,cp)})}return res})
  .catch(function(){return caches.match(r,{ignoreSearch:r.mode=='navigate'}).then(function(m){
   return m||caches.match('./')||new Response('Sem conexão.',{status:503,headers:{'Content-Type':'text/plain; charset=utf-8'}})})}))});
