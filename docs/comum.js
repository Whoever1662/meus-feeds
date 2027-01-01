/* v144: a pagina inicial e a pasta; um endereco antigo terminado em /index.html perde esse final (sem recarregar) */
(function(){var p=location.pathname;if(/\/index\.html$/.test(p)&&history.replaceState)history.replaceState(history.state,'',p.slice(0,-10)+location.search+location.hash)})();
function dias(ts){var a=new Date(ts*1000),h=new Date();a.setHours(0,0,0,0);h.setHours(0,0,0,0);return Math.round((a-h)/864e5)}
document.querySelectorAll('.prazo[data-fim]').forEach(function(el){
 var d=dias(+el.dataset.fim),txt=el.dataset.txt;
 if(d<0){el.textContent=txt+' · '+(el.dataset.passou||'encerrado');el.className='prazo nd'}
 else{el.textContent=txt+(d==0?' · termina hoje':d==1?' · falta 1 dia':' · faltam '+d+' dias');
 el.className='prazo '+(d<=7?'urgente':'ok')}});
document.querySelectorAll('.card[data-ord]').forEach(function(c){
 if(+c.dataset.ord&&dias(+c.dataset.ord)<0)c.remove()});
(function(){var M=['jan','fev','mar','abr','mai','jun','jul','ago','set','out','nov','dez'];
function desenha(el){if(el.dataset.ok)return;el.dataset.ok=1;var ini=Date.parse(el.dataset.ini+'T12:00:00Z'),
ws=el.dataset.w.split(',').map(Number),vs=el.dataset.v.split(',').map(function(x){return +x/10000}),
cs=el.dataset.c.split(',').map(Number),n=vs.length,L=Math.max(280,Math.min(el.clientWidth||640,900))-6,A=170,B=140,E=40,
topo=Math.max.apply(null,vs)||1e-9;
var med=vs.map(function(_,i){var a=vs.slice(Math.max(0,i-3),i+1);return a.reduce(function(s,x){return s+x},0)/a.length});
function x(i){return E+i*(L-E)/Math.max(n-1,1)}function y(v){return B-(B-12)*v/topo}
function dt(i){return new Date(ini+ws[i]*7*864e5)}var s='',gid='g'+Math.random().toString(36).slice(2);
[0,.5,1].forEach(function(f){var yy=y(topo*f).toFixed(1);s+="<line x1='"+E+"' x2='"+L+"' y1='"+yy+"' y2='"+yy+
"' class='g'/><text x='"+(E-6)+"' y='"+(+yy+3)+"' text-anchor='end'>"+(100*topo*f).toFixed(1)+"%</text>"});
var p=med.map(function(v,i){return x(i).toFixed(1)+','+y(v).toFixed(1)}).join(' ');
s+="<defs><linearGradient id='"+gid+"' x1='0' y1='0' x2='0' y2='1'><stop offset='0' stop-color='currentColor' stop-opacity='.28'/>"+
"<stop offset='1' stop-color='currentColor' stop-opacity='0'/></linearGradient></defs><polygon points='"+x(0).toFixed(1)+","+B+" "+p+" "+
x(n-1).toFixed(1)+","+B+"' fill='url(#"+gid+")'/><polyline points='"+p+"' fill='none' stroke='currentColor' stroke-width='2.2' stroke-linejoin='round'/>";
/* v157: eixo com a 1a e a ultima semana (dia/mes) e o inicio dos meses no meio, sem rotulos encostados */
var ult=-1,meio=[];
for(var i=0;i<n;i++){var t=dt(i),mo=t.getUTCMonth(),an=String(t.getUTCFullYear()).slice(2),
r=('0'+t.getUTCDate()).slice(-2)+'/'+M[mo]+'/'+an;s+="<circle cx='"+x(i).toFixed(1)+"' cy='"+y(vs[i]).toFixed(1)+
"' r='"+(n>40?1.5:2.5)+"'><title>semana de "+r+": "+(100*vs[i]).toFixed(1)+"% ("+cs[i]+" "+(el.dataset.u||'artigo')+(cs[i]==1?'':'s')+")</title></circle>";
var m=t.getUTCFullYear()*12+mo;if(i&&m!==ult)meio.push([x(i),M[mo]+'/'+an,'middle']);ult=m}
function rot(i){var t=dt(i);return ('0'+t.getUTCDate()).slice(-2)+'/'+M[t.getUTCMonth()]}
var rots=[[x(0),rot(0),'start'],[x(n-1),rot(n-1),'end']];
meio.forEach(function(q){if(rots.every(function(u){return Math.abs(u[0]-q[0])>=56}))rots.push(q)});
rots.forEach(function(q){s+="<text x='"+q[0].toFixed(1)+"' y='"+(A-8)+"' text-anchor='"+q[2]+"'>"+q[1]+"</text>"});
el.innerHTML="<svg viewBox='0 0 "+(L+6)+" "+A+"' role='img' aria-label='Tendência semanal do tema'>"+s+"</svg>"}
document.addEventListener('toggle',function(e){var t=e.target;if(t.open&&t.querySelectorAll)
t.querySelectorAll('.graf-tema[data-v]').forEach(desenha)},true)})();
/* v143: um motor de busca so (busca do topo, busca de cada secao e arquivo).
   Mesma regra do paginas.norm(): sem acento, minusculas, hifen e pontuacao viram espaco.
   Cada palavra precisa aparecer no inicio de alguma palavra do item, em qualquer ordem.
   Opcional: "frase exata", -palavra (exclui), uf:pe, prazo:15 (fecha em ate 15 dias), af:4 (afinidade minima). */
window.MF=(function(){
 function norm(s){return (s||'').normalize('NFD').replace(/[̀-ͯ]/g,'').toLowerCase().replace(/[^a-z0-9]+/g,' ').trim()}
 var SIN={'pos':'pos','posdoc':'posdoc','pos-doc':'posdoc','postdoc':'posdoc','subst':'subst','temporario':'substitut'};
 function parse(q){var P={w:[],fr:[],neg:[],uf:[],prazo:null,af:null,txt:q||''};
  (q||'').replace(/"([^"]+)"/g,function(_,f){var n=norm(f);if(n)P.fr.push(n);return ' '}).split(/\s+/).forEach(function(t){
   if(!t)return;var m=t.match(/^(uf|prazo|af):(.+)$/i);
   if(m){var k=m[1].toLowerCase(),v=norm(m[2]);if(k=='uf')P.uf.push(v.toUpperCase());else if(+v>=0)P[k]=+v;return}
   if(t[0]=='-'&&t.length>1){var x=norm(t.slice(1));if(x)P.neg.push(x);return}
   norm(t).split(' ').forEach(function(w){if(w)P.w.push(SIN[w]||w)})});
  P.vazio=!P.w.length&&!P.fr.length&&!P.neg.length&&!P.uf.length&&P.prazo===null&&P.af===null;return P}
 function tem(txt,w){return (' '+txt).indexOf(' '+w)>=0}
 function dias(ts){var a=new Date(ts*1000),h=new Date();a.setHours(0,0,0,0);h.setHours(0,0,0,0);return Math.round((a-h)/864e5)}
 /* pontos: acerto no titulo 3, no orgao 2, no resto 1, so nos motivos 0,5; 0 = nao casa */
 function casa(el,P){if(P.vazio)return 1;var d=el.dataset,qt=d.qt||'',qo=d.qo||'',q=d.q||'',qm=d.qm||'',
   tudo=qt+' '+qo+' '+q+' '+qm,pt=0;
  for(var i=0;i<P.w.length;i++){var w=P.w[i],v=tem(qt,w)?3:tem(qo,w)?2:tem(q,w)?1:tem(qm,w)?.5:0;if(!v)return 0;pt+=v}
  for(i=0;i<P.fr.length;i++){if((' '+tudo+' ').indexOf(' '+P.fr[i]+' ')<0)return 0;pt+=2}
  for(i=0;i<P.neg.length;i++)if(tem(tudo,P.neg[i]))return 0;
  if(P.uf.length&&!P.uf.some(function(u){return (' '+(d.uf||'')+' ').indexOf(' '+u+' ')>=0||(d.reg||'')==u}))return 0;
  if(P.prazo!==null){var o=+d.ord;if(!o)return 0;var k=dias(o);if(k<0||k>P.prazo)return 0}
  if(P.af!==null&&(+d.s||0)<P.af)return 0;
  return pt||1}
 /* uma letra trocada, sobrando ou faltando: so quando a busca nao acha nada */
 function perto(a,b){if(Math.abs(a.length-b.length)>1||a==b)return false;var i=0,j=0,e=0;
  while(i<a.length&&j<b.length){if(a[i]==b[j]){i++;j++;continue}if(++e>1)return false;
   if(a.length>b.length)i++;else if(a.length<b.length)j++;else{i++;j++}}return e+(a.length-i)+(b.length-j)<=1}
 function corrigir(P,els){if(!P.w.length)return null;var voc={};
  els.forEach(function(el){var d=el.dataset;((d.qt||'')+' '+(d.qo||'')+' '+(d.q||'')).split(' ').forEach(function(w){if(w.length>2)voc[w]=(voc[w]||0)+1})});
  var mudou=false,ws=P.w.map(function(w){if(w.length<4||Object.keys(voc).some(function(v){return v.indexOf(w)==0}))return w;
   var best=null;for(var v in voc)if(perto(w,v)&&(!best||voc[v]>voc[best]))best=v;if(best){mudou=true;return best}return w});
  return mudou?ws.join(' '):null}
 /* destaca as palavras achadas no titulo e nos motivos (sem mexer no resto do cartao) */
 function realce(el,P){var ws=P.w.concat(P.fr);if(!ws.length)return;
  el.querySelectorAll('h3 a, h3, .motivos, .resumo, .card-org, .cargos, .tag-et, .prev-resumo, .pts').forEach(function(box){
   if(box.querySelector('mark'))return;var tw=document.createTreeWalker(box,NodeFilter.SHOW_TEXT),ns=[],n;while((n=tw.nextNode()))ns.push(n);
   ns.forEach(function(no){var s=no.nodeValue,mapa=[],t='';
    for(var i=0;i<s.length;i++){var c=norm(s[i])||' ';for(var j=0;j<c.length;j++){t+=c[j];mapa.push(i)}}
    var faixas=[];ws.forEach(function(w){var re=new RegExp('(^| )'+w.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'),'g'),m;
     while((m=re.exec(t))){var ini=m.index+m[1].length;faixas.push([mapa[ini],mapa[ini+w.length-1]+1]);if(re.lastIndex==m.index)re.lastIndex++}});
    if(!faixas.length)return;faixas.sort(function(a,b){return a[0]-b[0]});
    var fr=document.createDocumentFragment(),pos=0;faixas.forEach(function(f){if(f[0]<pos)return;
     fr.appendChild(document.createTextNode(s.slice(pos,f[0])));var mk=document.createElement('mark');mk.textContent=s.slice(f[0],f[1]);
     fr.appendChild(mk);pos=f[1]});fr.appendChild(document.createTextNode(s.slice(pos)));no.parentNode.replaceChild(fr,no)})})}
 /* L10: partes adiadas (Temas, dias anteriores de Artigos) */
 function parte(el,cb){if(el.dataset.ok){cb&&cb();return}el.dataset.ok='1';
  fetch(el.dataset.parte,{cache:'no-cache'}).then(function(r){return r.ok?r.text():''}).then(function(h){
   el.innerHTML=h||"<p class='vazio'>Não deu para carregar agora. Tente de novo mais tarde.</p>";
   if(window.aplicarOcultos)aplicarOcultos();
   /* v144: quem depende do conteudo (Calendario, Seguir) refaz o que precisa quando uma parte chega */
   try{document.dispatchEvent(new CustomEvent('parte-carregada',{detail:el}))}catch(e){}
   cb&&cb()}).catch(function(){el.dataset.ok='';cb&&cb()})}
 /* so=true: so as partes com cartoes que a busca procura (Previstos, artigos anteriores), nao os Temas */
 function partes(cb,raiz,so){var ps=[].slice.call((raiz||document).querySelectorAll('.parte[data-parte]'+(so?'[data-busca]':''))),n=ps.length;
  if(!n)return cb&&cb();ps.forEach(function(p){parte(p,function(){if(--n==0&&cb)cb()})})}
 return {norm:norm,parse:parse,casa:casa,corrigir:corrigir,realce:realce,parte:parte,partes:partes,dias:dias}})();
/* v143 (L5): no celular a busca do topo abre por um botao */
(function(){var b=document.querySelector('.abrir-busca'),f=document.querySelector('form.busca');if(!b||!f)return;
 var i=f.querySelector('input');
 /* a dica da tecla / so aparece onde ha teclado e mouse */
 if(i&&window.matchMedia&&matchMedia('(hover:hover) and (pointer:fine)').matches)i.placeholder='Buscar em tudo (tecla /)';
 function poe(on,foco){document.body.classList.toggle('busca-aberta',on);b.setAttribute('aria-expanded',on);
  b.setAttribute('aria-label',on?'Fechar a busca':'Abrir a busca');if(on&&foco&&i)i.focus()}
 b.addEventListener('click',function(){poe(!document.body.classList.contains('busca-aberta'),true)});
 if(i){i.addEventListener('keydown',function(e){if(e.key=='Escape'){i.value='';poe(false);b.focus()}});
  /* na pagina de busca, ou com algo digitado, o campo ja vem aberto */
  if(/\/busca\/$/.test(location.pathname)||i.value)poe(true,false)}})();
/* v143 (B9): tecla / leva para a busca */
document.addEventListener('keydown',function(e){if(e.key!='/'||e.ctrlKey||e.metaKey||e.altKey)return;
 var a=document.activeElement;if(a&&(/^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName)||a.isContentEditable))return;
 var i=document.getElementById('busca');if(!i)return;e.preventDefault();document.body.classList.add('busca-aberta');i.focus();i.select()});
/* v146: cada secao e uma pagina com endereco limpo (fisica/, fisica/previstos/, seguindo/...). Enderecos antigos com #
   (#concursos, #fisica/artigos, #acompanhando...) levam ao novo. Links de rolagem (topo, pular para o conteudo,
   novidades do Hoje) rolam a pagina sem por # no endereco. */
(function(){var P={'':'','hoje':'',seguindo:'seguindo/',acompanhando:'seguindo/',fisica:'fisica/','fisica/editais':'fisica/',
  concursos:'fisica/','fisica/concursos':'fisica/','fisica/previstos':'fisica/previstos/',previstos:'fisica/previstos/',
  'fisica/posdocs':'fisica/posdocs/',posdocs:'fisica/posdocs/','pos-docs':'fisica/posdocs/','fisica/posdocs/temas':'fisica/posdocs/temas/',
  'fisica/oportunidades':'fisica/oportunidades/',oportunidades:'fisica/oportunidades/',
  'fisica/especializacoes':'fisica/especializacoes/',especializacoes:'fisica/especializacoes/','fisica/oportunidades/temas':'fisica/oportunidades/temas/',
  'fisica/artigos':'fisica/artigos/',artigos:'fisica/artigos/','fisica/artigos/temas':'fisica/artigos/temas/',
  farmacia:'farmacia/','farmacia/editais':'farmacia/','farmacia/previstos':'farmacia/previstos/',calendario:'seguindo/agenda/',feeds:'feeds/',
  'hoje/novidades':'?ir=hoje-novidades','hoje-novidades':'?ir=hoje-novidades','hoje/semana':'?ir=hoje-semana','hoje-semana':'?ir=hoje-semana'},
 ROTA={'hoje:0':'./','acompanhando:0':'seguindo/','concursos:0':'fisica/','concursos:1':'fisica/previstos/','posdocs:0':'fisica/posdocs/',
  'posdocs:1':'fisica/posdocs/temas/','oportunidades:0':'fisica/oportunidades/','oportunidades:1':'fisica/oportunidades/temas/','especializacoes:0':'fisica/especializacoes/',
  'artigos:0':'fisica/artigos/','artigos:1':'fisica/artigos/temas/','farmacia:0':'farmacia/','farmacia:1':'farmacia/previstos/',
  'calendario:0':'seguindo/agenda/','feeds:0':'feeds/'};
 var man=document.querySelector('link[rel=manifest]'),raiz=man?new URL('.',man.href).href:new URL('.',location.href).href;
 MF.raiz=raiz;
 MF.rota=function(aba,pag){return ROTA[aba+':'+(pag||0)]||ROTA[aba+':0']||'./'};
 /* endereco antigo -> novo (null se o # nao e uma secao) */
 MF.rotaDe=function(h){h=(h||'').replace(/^#/,'').replace(/\/+$/,'');try{h=decodeURIComponent(h)}catch(e){}h=h.toLowerCase();
  return Object.prototype.hasOwnProperty.call(P,h)?P[h]:null};
 function rolar(id){if(!id){window.scrollTo({top:0,behavior:'smooth'});return}var el=document.getElementById(id);if(!el)return;
  el.scrollIntoView();if(el.tabIndex<0)el.setAttribute('tabindex','-1');el.focus({preventScroll:true})}
 var h=location.hash.slice(1);
 if(h&&!/^seguir=/.test(h)){var nova=MF.rotaDe(h);
  if(nova!==null&&!document.getElementById(h)){var u=new URL(nova.charAt(0)=='?'?'':nova,raiz);
   if(nova.charAt(0)=='?')u.search=nova;else u.search=location.search;location.replace(u.href);return}
  if(document.getElementById(h)){setTimeout(function(){rolar(h)},0)}
  if(history.replaceState)history.replaceState(history.state,'',location.pathname+location.search)}
 var ir=new URLSearchParams(location.search).get('ir');
 if(ir&&/^[a-z-]+$/.test(ir)){setTimeout(function(){rolar(ir)},0);
  var u2=new URL(location.href);u2.searchParams.delete('ir');if(history.replaceState)history.replaceState(history.state,'',u2.pathname+u2.search)}
 document.addEventListener('click',function(e){var a=e.target.closest('a[href*="#"]');if(!a||e.defaultPrevented||a.target)return;
  var u=new URL(a.href,location.href);if(u.origin!=location.origin||u.pathname!=location.pathname||u.search!=location.search)return;
  e.preventDefault();rolar(decodeURIComponent(u.hash.slice(1)))});
 /* v161: a barra de secoes de Fisica tem 6 botoes; no celular a secao aberta fica fora da tela: rola ate ela */
 function secaoAVista(){var a=document.querySelector('.area-nav a.ativa');if(!a)return;var n=a.parentNode;
  if(n.scrollWidth<=n.clientWidth)return;var x=a.getBoundingClientRect().left-n.getBoundingClientRect().left;
  if(x<0||x+a.offsetWidth>n.clientWidth)n.scrollLeft+=x-16}
 if(document.readyState=='loading')document.addEventListener('DOMContentLoaded',secaoAVista);else secaoAVista();
 /* web app: guarda a ultima versao para abrir sem internet (nada de notificacoes) */
 if('serviceWorker' in navigator&&location.protocol!='file:')window.addEventListener('load',function(){
  navigator.serviceWorker.register(raiz+'sw.js',{scope:raiz}).catch(function(){})})})();
