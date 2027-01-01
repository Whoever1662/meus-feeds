/* v156: roda logo depois da barra de abas, antes do resto da pagina aparecer, para nada piscar.
   Lidos: localStorage 'lidos' = {id do item: dia em que foi lido}. Um item fica lido quando sua ficha
   (e/<id>/) e aberta, quando se clica num link do cartao dele (titulo, Abrir...), quando se toca a bolinha antes
   do titulo (v157; toque de novo desfaz) ou quando o cartao passa pela tela e sai por cima (v157, desligavel).
   Some depois de 150 dias.
   - Os contadores das abas (o numero e o +N de novidades) contam so o que nao foi lido.
   - Itens lidos ganham a classe 'lido' assim que entram na pagina (cor mais apagada, no CSS).
   - Botao "Marcar tudo como lido" logo abaixo da barra de abas em Hoje, Fisica e Farmacia (cada secao:
     Editais, Previstos, Pos-docs, Oportunidades, Artigos). Marca so os itens da pagina aberta que estao a vista (v157:
     respeita filtros, busca e ocultos); depois vira
     "Desfazer". Nao aparece em Seguindo nem nas paginas de Temas.
   - v164: cada secao da barra de Fisica e Farmacia (Editais, Previstos, Pos-docs...) ganha o +N vermelho dos seus
     itens novos nao lidos (data-nv); some quando todos forem lidos.
   - Aba Seguindo: +N com os avisos e documentos novos (ultimos 14 dias) dos concursos seguidos; some quando
     a ficha do concurso e aberta em Seguindo.
   - Lista compacta e itens ocultados ja chegam certos, sem trocar depois que a pagina aparece.
   Sem JavaScript, os numeros sao os do dia. */
(function(){
 var H=document.documentElement,L={},dia=Math.floor(Date.now()/864e5),O={},modo='';
 try{L=JSON.parse(localStorage.getItem('lidos')||'{}')||{}}catch(e){L={}}
 var nav=document.querySelector('nav.abas-faixa'),ativa=nav&&nav.querySelector('a.ativa[data-aba]'),
  aba=ativa?ativa.getAttribute('data-aba'):'',
  comBotao=/^(hoje|concursos|farmacia)$/.test(aba)&&!/\/temas\/?$/.test(location.pathname)&&!/\/e\/[\w-]+(\.html|\/(index\.html)?)$/.test(location.pathname),
  rolar=null,bar=null,antes=null,pronto=false;
 try{O=JSON.parse(localStorage.getItem('ocultos')||'{}')||{}}catch(e){O={}}
 try{modo=localStorage.getItem('modo')||''}catch(e){}
 function salvar(){for(var k in L)if(dia-L[k]>150)delete L[k];
  try{var t=JSON.stringify(L);localStorage.setItem('lidos',t);if(typeof assin!='undefined')assin=t}catch(e){}}
 /* ids validos: os dos editais (hex), os dos previstos (p...) e os dos artigos (a:<link>) */
 function ok(i){return !!i&&i.length<400&&!/['"\\\s<>]/.test(i)}
 function estilo(id,css){var s=document.getElementById(id);
  if(!s){s=document.createElement('style');s.id=id;document.head.appendChild(s)}s.textContent=css}
 /* marca (ou desmarca) a classe 'lido' nos itens */
 function pintar(el){var i=el.getAttribute('data-id');if(!ok(i))return;
  if(L[i]){el.classList.add('lido');el.setAttribute('data-lj','1')}
  else if(el.hasAttribute('data-lj')){el.classList.remove('lido');el.removeAttribute('data-lj')}
  marcador(el,i);if(rolar)rolar(el)}
 /* v157: bolinha antes do titulo de cada cartao: toque marca como lido, toque de novo volta a nao lido */
 function marcador(el,i){if(!comBotao||!el.classList||!(el.classList.contains('card')||el.classList.contains('prev')))return;
  var h=el.querySelector('h3');if(!h)return;var b=h.querySelector('button.lido-b');
  if(!b){b=document.createElement('button');b.type='button';b.className='lido-b';h.insertBefore(b,h.firstChild)}
  var lido=!!L[i];b.setAttribute('aria-pressed',lido?'true':'false');
  b.setAttribute('aria-label',lido?'Lido. Tocar para marcar como n\u00e3o lido':'Marcar como lido');
  b.title=lido?'Lido (toque para voltar a n\u00e3o lido)':'Marcar como lido';b.textContent=lido?'\u2713':''}
 function pintarTudo(){document.querySelectorAll('[data-id]').forEach(pintar)}
 function contar(){
  document.querySelectorAll('nav.abas-faixa a[data-ids]').forEach(function(a){
   var ids=a.getAttribute('data-ids').split(' '),nv=(a.getAttribute('data-novos')||'').split(' '),n=0,k=0,i;
   for(i=0;i<ids.length;i++)if(ids[i]&&!L[ids[i]])n++;
   for(i=0;i<nv.length;i++)if(nv[i]&&!L[nv[i]])k++;
   var sn=a.querySelector('.n:not(.nv)'),sv=a.querySelector('.n.nv');
   /* v158: aba com itens e nada por ler mostra um check cinza no lugar do numero (a aba nao muda de largura) */
   var tem=ids.join('')!=='';
   if(sn){sn.textContent=n?String(n):(tem?'\u2713':'');sn.classList.toggle('tudo-lido',tem&&!n);
    sn.title=n?(n+(n>1?' itens n\u00e3o lidos':' item n\u00e3o lido')):(tem?'Tudo lido':'')}
   a.classList.toggle('tem-nv',!!k);
   if(k){if(!sv){sv=document.createElement('span');sv.className='n nv';a.appendChild(sv)}sv.textContent='+'+k}
   else if(sv)sv.parentNode.removeChild(sv)});
  /* v156: aba Seguindo: +N com as novidades (avisos, documentos novos) dos concursos que voce segue */
  document.querySelectorAll('nav.abas-faixa a[data-seg]').forEach(function(a){
   var S=seg(a),l=seguidos(a),k=0;
   l.forEach(function(f){(S[f]||[]).forEach(function(i){if(!L[i])k++})});
   /* v158: a aba Seguindo mostra em todas as paginas quantos itens voce segue (antes so em Seguindo) */
   var sq=a.querySelector('.n:not(.nv)');if(!sq){sq=document.createElement('span');sq.className='n';a.insertBefore(sq,a.querySelector('.n.nv'))}
   sq.textContent=l.length?String(l.length):'\u00b7';sq.classList.toggle('vazia',!l.length);sq.title=l.length?(l.length+(l.length>1?' itens seguidos':' item seguido')):'';
   var sv=a.querySelector('.n.nv');a.classList.toggle('seg-nv',!!k);a.classList.toggle('tem-nv',!!k);
   if(k){if(!sv){sv=document.createElement('span');sv.className='n nv';a.appendChild(sv)}sv.textContent='+'+k}
   else if(sv)sv.parentNode.removeChild(sv)});
  secoes();
  botao();
  H.classList.add('contou');
 }
 /* v164: +N vermelho em cada secao da barra de Fisica e Farmacia com itens novos ainda nao lidos */
 function secoes(){document.querySelectorAll('#p-hoje .atalho[data-nv]').forEach(function(a){var k=0;
   a.getAttribute('data-nv').split(' ').forEach(function(i){if(ok(i)&&!L[i])k++});var x=a.querySelector('i');
   if(k){if(!x){x=document.createElement('i');a.appendChild(x)}x.textContent='+'+k}else if(x)x.parentNode.removeChild(x)});   /* v166 */
 document.querySelectorAll('nav.area-nav a[data-nv]').forEach(function(a){
  var k=0;a.getAttribute('data-nv').split(' ').forEach(function(i){if(ok(i)&&!L[i])k++});
  var sv=a.querySelector('.nv-sec');a.classList.toggle('tem-nv',!!k);
  if(k){if(!sv){sv=document.createElement('span');sv.className='nv-sec';a.appendChild(sv)}sv.textContent='+'+k;
   sv.title=k+(k>1?' novos n\u00e3o lidos':' novo n\u00e3o lido')}
  else if(sv)sv.parentNode.removeChild(sv)})}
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

 function daPagina(){var l=[],vis={};
  document.querySelectorAll('main [data-id]').forEach(function(el){var i=el.getAttribute('data-id');
   if(ok(i)&&!vis[i]&&!O[i]&&visivel(el)){vis[i]=1;l.push(i)}});return l}
 /* v157: so o que esta a vista: itens escondidos por um filtro, pela busca ou ocultados ficam como estao */
 function visivel(el){for(var x=el;x&&x!==document.body;x=x.parentElement){
   if(x.hidden||(x.style&&x.style.display=='none')||(x.classList&&x.classList.contains('oculto')))return false}return true}
 function botao(){
  if(!comBotao)return;
  if(!bar){bar=document.createElement('div');bar.className='marcar-lidos';
   var b=document.createElement('button');b.type='button';bar.appendChild(b);
   b.addEventListener('click',function(){
    if(antes){L=antes;antes=null}
    else{antes=JSON.parse(JSON.stringify(L));daPagina().forEach(function(i){if(!L[i])L[i]=dia})}
    salvar();pintarTudo();contar()});
   var t=document.createElement('label');t.className='rolar-lido';var cx=document.createElement('input');cx.type='checkbox';
   cx.checked=rolarOn;cx.addEventListener('change',function(){rolarOn=cx.checked;try{localStorage.setItem('rolar',rolarOn?'1':'0')}catch(e){}});
   t.appendChild(cx);t.appendChild(document.createTextNode(' marcar lido ao rolar'));bar.insertBefore(t,bar.firstChild);
   nav.insertAdjacentElement('afterend',bar)}
  var b=bar.querySelector('button'),falta=pronto?daPagina().filter(function(i){return !L[i]}).length:1;
  b.disabled=!antes&&!falta;
  b.textContent=antes?'\u21b6 Desfazer':(falta?'\u2713 Marcar tudo como lido':'\u2713 Tudo lido nesta p\u00e1gina');
 }
 /* filtros e busca mudam o que esta a vista: refaz o texto do botao */
 ['input','change','click'].forEach(function(t){document.addEventListener(t,function(){if(bar)setTimeout(botao,0)})});
 function ler(id){if(!ok(id)||L[id])return;L[id]=dia;salvar();pintarTudo();contar();if(window.marcarBlocos)marcarBlocos()}
 function alternar(id){if(!ok(id))return;if(L[id])delete L[id];else L[id]=dia;salvar();pintarTudo();contar();if(window.marcarBlocos)marcarBlocos()}
 document.addEventListener('click',function(e){var b=e.target.closest&&e.target.closest('button.lido-b');if(!b)return;
  e.preventDefault();e.stopPropagation();var bq=b.closest('#p-hoje .bloco.bq');if(bq)bq._mexeu=true;var c=b.closest('[data-id]');if(c)alternar(c.getAttribute('data-id'))},true);
 /* v157: marcar como lido ao rolar. Um cartao conta como lido quando ficou na tela (60% dele, ou 60% da tela
    se for maior que ela) por 1,5 s e depois saiu por cima. Cartao escondido por filtro, busca ou Ocultar nao conta.
    Liga e desliga no seletor ao lado de "Marcar tudo como lido" (guardado em localStorage 'rolar'). */
 var rolarOn=true;try{rolarOn=localStorage.getItem('rolar')!=='0'}catch(e){}
 if(comBotao&&window.IntersectionObserver){
  var vistos={},io=new IntersectionObserver(function(es){var agora=Date.now();es.forEach(function(en){
    var el=en.target,i=el.getAttribute('data-id'),r=en.boundingClientRect,vh=window.innerHeight||1,
     cheio=en.isIntersecting&&(en.intersectionRatio>=.6||en.intersectionRect.height>=.6*vh);
    if(cheio){if(!vistos[i])vistos[i]=agora}
    else if(!en.isIntersecting&&r.height>0&&r.bottom<=0){if(vistos[i]&&agora-vistos[i]>=1500&&rolarOn&&!O[i]&&visivel(el))ler(i);delete vistos[i]}
    else if(!en.isIntersecting)delete vistos[i]})},{threshold:[0,.2,.4,.6,.8,1]});
  var obs={};rolar=function(el){var i=el.getAttribute('data-id');if(L[i]||!el.classList||!(el.classList.contains('card')||el.classList.contains('prev')))return;
   if(obs[i]===el)return;obs[i]=el;io.observe(el)}}
 window.marcarLido=ler;
 /* v158: a busca monta os cartoes depois da carga: pinta lido e poe a bolinha neles tambem */
 window.pintarLidos=function(raiz){var cb=comBotao,ro=rolar;comBotao=true;rolar=null;
  (raiz||document).querySelectorAll('[data-id]').forEach(pintar);comBotao=cb;rolar=ro};
 var m=location.pathname.match(/\/e\/([\w-]+)(?:\.html|\/(?:index\.html)?)$/);
 if(m&&!L[m[1]]){L[m[1]]=dia;salvar()}
 contar();
 /* itens lidos ja entram apagados: observa a pagina enquanto ela chega */
 var ob=window.MutationObserver&&new MutationObserver(function(ms){ms.forEach(function(r){r.addedNodes.forEach(function(n){
  if(n.nodeType!==1)return;if(n.hasAttribute('data-id'))pintar(n);
  if(n.querySelectorAll)n.querySelectorAll('[data-id]').forEach(pintar)})})});
 if(ob)ob.observe(H,{childList:true,subtree:true});
 /* v165: botao "Marcar lidos" em cada bloco do Hoje (Editais, Pos-docs, Oportunidades, Artigos do dia...) e em cada
    dia da pagina de Artigos. Marca so o que esta a vista dentro do bloco; vira "Desfazer" ate a pagina mudar. */
 var L0=JSON.parse(JSON.stringify(L)),BLOCOS=[['#p-hoje .bloco.bq:not(.hoje-semana)','.bq-topo'],['.dia-artigos','.dia-topo']];
 function blocos(){BLOCOS.forEach(function(r){document.querySelectorAll(r[0]).forEach(function(bl){
   var cab=bl.querySelector(r[1]);if(!cab)return;var b=cab.querySelector('.marcar-bloco');
   var hoje=!!bl.closest('#p-hoje');
   if(!b){b=document.createElement('button');b.type='button';b.className='marcar-bloco';cab.appendChild(b);
    b.addEventListener('click',function(e){e.preventDefault();e.stopPropagation();
     bl._mexeu=true;if(b._antes){L=b._antes;b._antes=null}else{b._antes=JSON.parse(JSON.stringify(L));
      bl.querySelectorAll('[data-id]').forEach(function(el){var i=el.getAttribute('data-id');if(ok(i)&&!O[i]&&visivel(el)&&!L[i])L[i]=dia})}
     salvar();pintarTudo();contar();blocos()})}
   if(hoje)bl.hidden=false;var falta=0;bl.querySelectorAll('[data-id]').forEach(function(el){var i=el.getAttribute('data-id');
    if(hoje&&ok(i)&&L0[i]&&!b._antes){el.hidden=true;return}   /* v166: lido antes desta visita sai do bloco de novos */
    if(ok(i)&&!O[i]&&!L[i]&&visivel(el))falta++});
   var np=cab.querySelector('.funil-passo');if(np&&hoje){np.textContent=falta;np.classList.toggle('zero',!falta)}
   if(hoje)bl.hidden=!falta&&!b._antes&&!bl._mexeu;   /* bloco todo lido some do Hoje */
   b.hidden=!b._antes&&!falta;b.textContent=b._antes?'\u21b6 Desfazer':'\u2713 Marcar lidos'})})}
 window.marcarBlocos=blocos;
 document.addEventListener('click',function(e){var bl=e.target.closest&&e.target.closest('#p-hoje .bloco.bq');if(bl)bl._mexeu=true;setTimeout(blocos,0)});
 document.addEventListener('DOMContentLoaded',function(){if(ob)ob.disconnect();pronto=true;pintarTudo();secoes();botao();blocos()});
 /* modo lista e ocultos: so nas paginas que tem o index.js (ele tira este estilo quando assume) */
 var eu=document.currentScript,oc=Object.keys(O).filter(ok),comIndex=!!(eu&&/[?&]o=1/.test(eu.src));
 if(comIndex&&modo=='lista')H.classList.add('modo-lista');
 if(oc.length&&comIndex)estilo('cedo-ocultos',oc.map(function(i){return '.card[data-id="'+i+'"],.prev[data-id="'+i+'"]'}).join(',')+'{display:none}');
 /* clique em qualquer link de um cartao marca o item como lido (o botao Seguir e o Ocultar nao) */
 document.addEventListener('click',function(e){var a=e.target.closest&&e.target.closest('a[href]');if(!a)return;
  var c=a.closest('[data-id]');if(c)ler(c.getAttribute('data-id'))},true);
 /* voltar pelo botao do navegador (pagina guardada): refaz as contas */
 /* v167: lido sincronizado entre paginas e abas. O navegador guarda a pagina ao sair (voltar/avancar) e outras abas
    mudam os lidos: ao voltar a esta pagina, ao ela ficar visivel de novo ou quando outra aba grava, rele tudo
    e refaz bolinhas, abas, +N das secoes e pilulas, numeros dos blocos do Hoje e o botao Marcar tudo. */
 var assin=JSON.stringify(L);
 function refazer(){var novo;try{novo=localStorage.getItem('lidos')||'{}'}catch(x){return}
  if(novo===assin)return;assin=novo;try{L=JSON.parse(novo)||{}}catch(x){L={}}
  antes=null;pintarTudo();contar();secoes();if(window.marcarBlocos)marcarBlocos();if(bar)botao()}
 window.addEventListener('pageshow',function(e){if(e.persisted)assin='';refazer()});
 window.addEventListener('storage',function(e){if(!e.key||e.key==='lidos')refazer()});
 document.addEventListener('visibilitychange',function(){if(!document.hidden)refazer()});
 window.addEventListener('focus',refazer);
})();
