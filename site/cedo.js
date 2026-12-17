/* v156: roda logo depois da barra de abas, antes do resto da pagina aparecer, para nada piscar.
   Lidos: localStorage 'lidos' = {id do item: dia em que foi lido}. Um item fica lido quando sua ficha
   (e/<id>.html) e aberta ou quando se clica num link do cartao dele (titulo, Abrir...). Some depois de 150 dias.
   - Os contadores das abas (o numero e o +N de novidades) contam so o que nao foi lido.
   - Itens lidos ganham a classe 'lido' assim que entram na pagina (cor mais apagada, no CSS).
   - Botao "Marcar tudo como lido" logo abaixo da barra de abas em Hoje, Fisica e Farmacia (cada secao:
     Editais, Previstos, Pos-docs, Oportunidades, Artigos). Marca so os itens da pagina aberta; depois vira
     "Desfazer". Nao aparece em Seguindo nem nas paginas de Temas.
   - Aba Seguindo: +N com os avisos e documentos novos (ultimos 14 dias) dos concursos seguidos; some quando
     a ficha do concurso e aberta em Seguindo.
   - Lista compacta e itens ocultados ja chegam certos, sem trocar depois que a pagina aparece.
   Sem JavaScript, os numeros sao os do dia. */
(function(){
 var H=document.documentElement,L={},dia=Math.floor(Date.now()/864e5),O={},modo='';
 try{L=JSON.parse(localStorage.getItem('lidos')||'{}')||{}}catch(e){L={}}
 try{O=JSON.parse(localStorage.getItem('ocultos')||'{}')||{}}catch(e){O={}}
 try{modo=localStorage.getItem('modo')||''}catch(e){}
 function salvar(){for(var k in L)if(dia-L[k]>150)delete L[k];
  try{localStorage.setItem('lidos',JSON.stringify(L))}catch(e){}}
 /* ids validos: os dos editais (hex), os dos previstos (p...) e os dos artigos (a:<link>) */
 function ok(i){return !!i&&i.length<400&&!/['"\\\s<>]/.test(i)}
 function estilo(id,css){var s=document.getElementById(id);
  if(!s){s=document.createElement('style');s.id=id;document.head.appendChild(s)}s.textContent=css}
 /* marca (ou desmarca) a classe 'lido' nos itens */
 function pintar(el){var i=el.getAttribute('data-id');if(!ok(i))return;
  if(L[i]){el.classList.add('lido');el.setAttribute('data-lj','1')}
  else if(el.hasAttribute('data-lj')){el.classList.remove('lido');el.removeAttribute('data-lj')}}
 function pintarTudo(){document.querySelectorAll('[data-id]').forEach(pintar)}
 function contar(){
  document.querySelectorAll('nav.abas-faixa a[data-ids]').forEach(function(a){
   var ids=a.getAttribute('data-ids').split(' '),nv=(a.getAttribute('data-novos')||'').split(' '),n=0,k=0,i;
   for(i=0;i<ids.length;i++)if(ids[i]&&!L[ids[i]])n++;
   for(i=0;i<nv.length;i++)if(nv[i]&&!L[nv[i]])k++;
   var sn=a.querySelector('.n:not(.nv)'),sv=a.querySelector('.n.nv');
   if(sn)sn.textContent=n||'';
   if(k){if(!sv){sv=document.createElement('span');sv.className='n nv';a.appendChild(sv)}sv.textContent='+'+k}
   else if(sv)sv.parentNode.removeChild(sv)});
  /* v156: aba Seguindo: +N com as novidades (avisos, documentos novos) dos concursos que voce segue */
  document.querySelectorAll('nav.abas-faixa a[data-seg]').forEach(function(a){
   var S=seg(a),l=seguidos(a),k=0;
   l.forEach(function(f){(S[f]||[]).forEach(function(i){if(!L[i])k++})});
   var sv=a.querySelector('.n.nv');a.classList.toggle('seg-nv',!!k);
   if(k){if(!sv){sv=document.createElement('span');sv.className='n nv';a.appendChild(sv)}sv.textContent='+'+k}
   else if(sv)sv.parentNode.removeChild(sv)});
  botao();
 }
 function seg(a){var S={};(a.getAttribute('data-seg')||'').split(';').forEach(function(p){var j=p.indexOf(':');
  if(j>0)S[p.slice(0,j)]=p.slice(j+1).split(',').filter(ok)});return S}
 function seguidos(a){var l=[];try{l=JSON.parse(localStorage.getItem('seguidos')||'[]')||[]}catch(e){}
  (a.getAttribute('data-segfixos')||'').split(',').forEach(function(x){if(x&&l.indexOf(x)<0)l.push(x)});return l}
 /* ver a ficha de um concurso em Seguindo marca as novidades dele como lidas */
 window.lerSeguido=function(f){var a=document.querySelector('nav.abas-faixa a[data-seg]');if(!a)return;
  var mudou=false;(seg(a)[f]||[]).forEach(function(i){if(!L[i]){L[i]=dia;mudou=true}});if(mudou){salvar();contar()}};
 window.contarSeguindo=function(){contar()};
 window.novSeguido=function(f){var a=document.querySelector('nav.abas-faixa a[data-seg]'),k=0;
  if(a)(seg(a)[f]||[]).forEach(function(i){if(!L[i])k++});return k};
 /* botao Marcar tudo como lido: so nas paginas de listas (Hoje, Fisica e Farmacia), nunca em Seguindo */
 var nav=document.querySelector('nav.abas-faixa'),ativa=nav&&nav.querySelector('a.ativa[data-aba]'),
  aba=ativa?ativa.getAttribute('data-aba'):'',
  comBotao=/^(hoje|concursos|farmacia)$/.test(aba)&&!/\/temas\/?$/.test(location.pathname),
  bar=null,antes=null,pronto=false;
 function daPagina(){var l=[],vis={};
  document.querySelectorAll('main [data-id]').forEach(function(el){var i=el.getAttribute('data-id');
   if(ok(i)&&!vis[i]){vis[i]=1;l.push(i)}});return l}
 function botao(){
  if(!comBotao)return;
  if(!bar){bar=document.createElement('div');bar.className='marcar-lidos';
   var b=document.createElement('button');b.type='button';bar.appendChild(b);
   b.addEventListener('click',function(){
    if(antes){L=antes;antes=null}
    else{antes=JSON.parse(JSON.stringify(L));daPagina().forEach(function(i){if(!L[i])L[i]=dia})}
    salvar();pintarTudo();contar()});
   nav.insertAdjacentElement('afterend',bar)}
  var b=bar.firstChild,falta=pronto?daPagina().filter(function(i){return !L[i]}).length:1;
  b.disabled=!antes&&!falta;
  b.textContent=antes?'\u21b6 Desfazer':(falta?'\u2713 Marcar tudo como lido':'\u2713 Tudo lido nesta p\u00e1gina');
 }
 function ler(id){if(!ok(id)||L[id])return;L[id]=dia;salvar();pintarTudo();contar()}
 window.marcarLido=ler;
 var m=location.pathname.match(/\/e\/([\w-]+)\.html$/);
 if(m&&!L[m[1]]){L[m[1]]=dia;salvar()}
 contar();
 /* itens lidos ja entram apagados: observa a pagina enquanto ela chega */
 var ob=window.MutationObserver&&new MutationObserver(function(ms){ms.forEach(function(r){r.addedNodes.forEach(function(n){
  if(n.nodeType!==1)return;if(n.hasAttribute('data-id'))pintar(n);
  if(n.querySelectorAll)n.querySelectorAll('[data-id]').forEach(pintar)})})});
 if(ob)ob.observe(H,{childList:true,subtree:true});
 document.addEventListener('DOMContentLoaded',function(){if(ob)ob.disconnect();pronto=true;pintarTudo();botao()});
 /* modo lista e ocultos: so nas paginas que tem o index.js (ele tira este estilo quando assume) */
 var eu=document.currentScript,oc=Object.keys(O).filter(ok),comIndex=!!(eu&&/[?&]o=1/.test(eu.src));
 if(comIndex&&modo=='lista')H.classList.add('modo-lista');
 if(oc.length&&comIndex)estilo('cedo-ocultos',oc.map(function(i){return '.card[data-id="'+i+'"]'}).join(',')+'{display:none}');
 /* clique em qualquer link de um cartao marca o item como lido (o botao Seguir e o Ocultar nao) */
 document.addEventListener('click',function(e){var a=e.target.closest&&e.target.closest('a[href]');if(!a)return;
  var c=a.closest('[data-id]');if(c)ler(c.getAttribute('data-id'))},true);
 /* voltar pelo botao do navegador (pagina guardada): refaz as contas */
 window.addEventListener('pageshow',function(e){if(e.persisted){try{L=JSON.parse(localStorage.getItem('lidos')||'{}')||{}}catch(x){}
  antes=null;pintarTudo();contar()}});
})();
