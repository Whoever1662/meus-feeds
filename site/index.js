var OCULTOS={};try{OCULTOS=JSON.parse(localStorage.getItem('ocultos')||'{}')}catch(e){}
function salvarOcultos(){try{localStorage.setItem('ocultos',JSON.stringify(OCULTOS))}catch(e){}}
function aplicarOcultos(){document.querySelectorAll('.card[data-id]').forEach(function(c){c.classList.toggle('oculto',!!OCULTOS[c.dataset.id])});
 document.querySelectorAll('.painel').forEach(function(p){var n=p.querySelectorAll('.card.oculto').length,m=p.querySelector('.mostrar-ocultos');
  if(!m){m=document.createElement('p');m.className='mostrar-ocultos';p.appendChild(m)}
  m.innerHTML=n?(n+' item(ns) ocultado(s) por você nesta aba · <button>mostrar de novo</button>'):'';
  var b=m.querySelector('button');if(b)b.onclick=function(){p.querySelectorAll('.card.oculto').forEach(function(c){delete OCULTOS[c.dataset.id]});
   salvarOcultos();aplicarOcultos()}})}
document.querySelectorAll('.card .ocultar').forEach(function(b){b.onclick=function(ev){ev.preventDefault();
 OCULTOS[b.closest('.card').dataset.id]=Date.now();salvarOcultos();aplicarOcultos()}});
aplicarOcultos();
function abrir(id){if(id=='seguindo')id='acompanhando';if(id=='pos-docs')id='posdocs';if(!document.getElementById('p-'+id))id='hoje';window.scrollTo({top:0,behavior:'instant'});
document.querySelectorAll('.painel').forEach(function(p){p.classList.toggle('ativo',p.id=='p-'+id)});
var g={oportunidades:'concursos',posdocs:'concursos',artigos:'concursos'}[id]||id;
document.querySelectorAll('nav .abas a[data-aba]').forEach(function(b){b.classList.toggle('ativa',b.dataset.aba==g)});
var na=document.querySelector("nav .abas a[data-aba='"+g+"']");document.title=(na&&g!='hoje'?na.firstChild.textContent.trim()+' · ':'')+'Meus feeds';marcarArea()}
function marcarArea(){var p=document.querySelector('.painel.ativo');if(!p)return;var b=p.querySelector('.paginas-abas .pag.ativa'),
 sec=p.id.slice(2)+':'+(b?b.dataset.p:'0'),ls=p.querySelectorAll('.area-nav a'),
 exato=[].some.call(ls,function(a){return a.dataset.sec==sec});
 ls.forEach(function(a){a.classList.toggle('ativa',exato?a.dataset.sec==sec:a.dataset.sec==p.id.slice(2)+':0')})}
window.addEventListener('hashchange',function(){abrir(location.hash.slice(1))});
document.addEventListener('click',function(e){var b=e.target.closest('button.copiar');if(!b)return;
 var u=new URL(b.dataset.href,location.href).href;function ok(){var t=b.textContent;b.textContent='Copiado ✓';
 setTimeout(function(){b.textContent=t},1600)}
 if(navigator.clipboard)navigator.clipboard.writeText(u).then(ok,function(){prompt('Copie o endereço:',u)});
 else prompt('Copie o endereço:',u)});
document.addEventListener('click',function(e){var a=e.target.closest('a[data-pag]');if(!a)return;
 setTimeout(function(){var p=document.getElementById('p-'+a.getAttribute('href').slice(1)),
  b=p&&p.querySelector('.paginas-abas .pag[data-p="'+a.dataset.pag+'"]');if(b)b.click()},0)});
abrir((location.hash||'#hoje').slice(1));
document.querySelectorAll('.paginas-abas').forEach(function(barra){var p=barra.parentNode,
 bs=barra.querySelectorAll('.pag'),ss=[].filter.call(p.children,function(c){return c.classList.contains('subpagina')});
 bs.forEach(function(b){b.onclick=function(){bs.forEach(function(x){x.classList.toggle('ativa',x==b)});
  ss.forEach(function(s){s.classList.toggle('ativa',s.dataset.p==b.dataset.p)});marcarArea()}})});
function gcalUrl(id){var u=new URL('cal/'+id+'.ics',location.href).href.replace(/^https?:/,'webcal:');
 return 'https://calendar.google.com/calendar/render?cid='+encodeURIComponent(u)}
window.ligarGcal=function(raiz){(raiz||document).querySelectorAll('a.gcal[data-cal]').forEach(function(a){a.href=gcalUrl(a.dataset.cal)})};
function botao(cls,txt,href){var c=document.createElement(href?'a':'button');c.className='acao '+cls;c.textContent=txt;
 if(href){c.dataset.cal=href;c.href=gcalUrl(href);c.target='_blank';c.rel='noopener'}return c}
function avisoFeed(id,tipo){var v=document.getElementById('aviso-feed');if(v)v.remove();v=document.createElement('div');
 v.id='aviso-feed';v.className='aviso-feed';v.setAttribute('role','status');
 var p=document.createElement('p'),b=document.createElement('b');b.textContent='Seguindo neste aparelho. ';p.appendChild(b);
 p.appendChild(document.createTextNode(tipo=='o'?'Ele entrou em Seguindo e no Calendário. Quer as datas no Google Agenda? '+
  'Este item tem um calendário próprio.':'Ele entrou em Seguindo e no Calendário. Este concurso tem feed RSS e calendário próprios, '+
  'para o seu leitor e para o Google Agenda.'));v.appendChild(p);
 var bs=document.createElement('div');bs.className='aviso-botoes';
 if(tipo!='o'){var c=botao('copiar','Copiar feed');c.dataset.href='concurso/'+id+'.xml';bs.appendChild(c)}
 var k=botao('copiar','Copiar calendário');k.dataset.href='cal/'+id+'.ics';bs.appendChild(k);
 bs.appendChild(botao('gcal','Google Agenda',id));
 var x=botao('fechar','Fechar');x.onclick=function(){v.remove()};bs.appendChild(x);
 v.appendChild(bs);document.body.appendChild(v);setTimeout(function(){if(v.isConnected)v.remove()},20000)}
(function(){var t=document.getElementById('t-fichas'),pa=document.getElementById('p-acompanhando');
 var fixos=((t&&t.dataset.fixos)||'').split(',').filter(Boolean);
 function lerL(){try{return JSON.parse(localStorage.getItem('seguidos')||'[]')}catch(e){return []}}
 function lerS(){var l=lerL();fixos.forEach(function(x){if(l.indexOf(x)<0)l.push(x)});return l}
 function gravar(l){try{localStorage.setItem('seguidos',JSON.stringify(l))}catch(e){}}
 var m=(location.hash||'').match(/^#seguir=([A-Za-z0-9_,-]+)/);
 if(m){var l=lerL();m[1].split(',').forEach(function(x){if(x&&l.indexOf(x)<0)l.push(x)});gravar(l);
  history.replaceState(null,'',location.pathname+'#acompanhando');abrir('acompanhando')}
 function ficha(id){return t?t.content.querySelector('.ficha[data-f="'+id+'"]'):null}
 function botoes(){var l=lerS();document.querySelectorAll('button.seguir').forEach(function(b){
   var on=l.indexOf(b.dataset.f)>=0,fx=fixos.indexOf(b.dataset.f)>=0;b.setAttribute('aria-pressed',on);
   b.textContent=on?(fx?'★ Seguindo (fixo)':'★ Seguindo'):'☆ Seguir'});cal()}
 function verC(id){if(!pa)return;pa.querySelectorAll('.subaba').forEach(function(b){b.classList.toggle('ativa',b.dataset.c==id)});
  pa.querySelectorAll('.concurso').forEach(function(c){c.classList.toggle('ativo',c.dataset.c==id)})}
 window.verConcurso=verC;
 function hojeLista(){var h=document.querySelector('.hoje-seguindo');if(!h)return;var ul=h.querySelector('ul'),l=lerS(),
   agora=Date.now()/1000,n=0;ul.innerHTML='';
  l.forEach(function(id){var f=ficha(id);if(!f)return;n++;var p=+f.dataset.prox,li=document.createElement('li'),
    a=document.createElement('a');a.href='#acompanhando';a.textContent=f.dataset.nome;a.onclick=function(){setTimeout(function(){verC('f'+id)},0)};
    li.appendChild(a);var s=document.createElement('span');s.className='pts';
    if(p){var d=Math.round((p-agora)/86400);s.textContent=(d<=0?'hoje':d==1?'amanhã':'em '+d+' dias')+': '+f.dataset.proxn}
    else s.textContent='sem próxima etapa com data';li.appendChild(s);
    if(f.dataset.alerta){var w=document.createElement('span');w.className='hoje-alerta';w.textContent='⚠ '+f.dataset.alerta;li.appendChild(w)}
    ul.appendChild(li)});
  itens().forEach(function(it){n++;var li=document.createElement('li'),a=document.createElement('a');a.href='e/'+it.id+'.html';
   a.textContent=it.nome;li.appendChild(a);var s=document.createElement('span');s.className='pts';s.textContent=it.tipo+': '+it.prazo;
   li.appendChild(s);ul.appendChild(li)});
  if(!n)ul.innerHTML="<li class='seg-vazio'>Você ainda não segue nada. Toque em ☆ Seguir num edital, numa oportunidade ou "+
   "num pós-doc e ele aparece aqui, com a próxima data.</li>"}
 // v140: oportunidades e pos-docs seguidos (o que se sabe deles vem do card na propria pagina)
 function itens(){var r=[],agora=Date.now()/1000;lerS().forEach(function(id){if(!/^[A-Za-z0-9_-]+$/.test(id)||ficha(id))return;
   var b=document.querySelector('.card button.seguir[data-t="o"][data-f="'+id+'"]'),c=b&&b.closest('.card');if(!c)return;
   var h=c.querySelector('h3 a'),fim=+c.dataset.ord,d=fim?Math.round((fim-agora)/86400):null;
   r.push({id:id,nome:h?h.textContent:id,tipo:document.querySelector('#p-posdocs button.seguir[data-f="'+id+'"]')?'Pós-doc':'Oportunidade',
    prazo:d===null?'sem prazo informado':d<0?'prazo encerrado':d==0?'fecha hoje':d==1?'fecha amanhã':'fecha em '+d+' dias'})});return r}
 function montarItens(){var box=pa&&pa.querySelector('.seguidos-itens');if(!box)return 0;var ul=box.querySelector('ul'),its=itens();
  ul.innerHTML='';its.forEach(function(it){var li=document.createElement('li'),a=document.createElement('a');a.href='e/'+it.id+'.html';
   li.dataset.tipo=it.tipo=='Pós-doc'?'posdocs':'oportunidades';
   a.className='si-tit';a.textContent=it.nome;li.appendChild(a);var s=document.createElement('span');s.className='pts';
   s.textContent=it.tipo+' · '+it.prazo;li.appendChild(s);var bs=document.createElement('span');bs.className='si-botoes';
   var sb=document.createElement('button');sb.className='seguir';sb.dataset.f=it.id;sb.dataset.t='o';bs.appendChild(sb);
   var k=botao('copiar','Copiar calendário');k.dataset.href='cal/'+it.id+'.ics';bs.appendChild(k);bs.appendChild(botao('gcal','Google Agenda',it.id));
   li.appendChild(bs);ul.appendChild(li)});box.hidden=!its.length;return its.length}
 // v140: sub-abas por tipo na aba Seguindo, no estilo das secoes de Fisica e Farmacia
 var tipoAt='';
 function tipos(){var nav=pa&&pa.querySelector('.seg-nav');if(!nav)return;var nomes=[['concursos','Física'],['farmacia','Farmácia'],
   ['oportunidades','Oportunidades'],['posdocs','Pós-docs']],n={};
  pa.querySelectorAll('.subaba').forEach(function(b){var k=b.dataset.aba||'concursos';n[k]=(n[k]||0)+1});
  pa.querySelectorAll('.seguidos-itens li').forEach(function(li){n[li.dataset.tipo]=(n[li.dataset.tipo]||0)+1});
  nav.innerHTML='';nomes.forEach(function(x){if(!n[x[0]])return;var a=document.createElement('a');a.href='#acompanhando';
   a.dataset.tipo=x[0];a.textContent=x[1]+' ';var c=document.createElement('span');c.className='n';c.textContent=n[x[0]];a.appendChild(c);
   a.onclick=function(e){e.preventDefault();verTipo(x[0])};nav.appendChild(a)});
  nav.hidden=!nav.children.length;if(!n[tipoAt])tipoAt=(nav.firstChild&&nav.firstChild.dataset.tipo)||'';verTipo(tipoAt)}
 function verTipo(k){tipoAt=k;var nav=pa.querySelector('.seg-nav'),conc=k=='concursos'||k=='farmacia';
  nav.querySelectorAll('a').forEach(function(a){a.classList.toggle('ativa',a.dataset.tipo==k)});
  var bs=[].filter.call(pa.querySelectorAll('.subaba'),function(b){var on=conc&&(b.dataset.aba||'concursos')==k;b.hidden=!on;return on});
  var barra=pa.querySelector('.subabas');if(barra)barra.hidden=!conc;
  var box=pa.querySelector('.seguidos-itens');if(box){var m=0;box.querySelectorAll('li').forEach(function(li){var on=li.dataset.tipo==k;li.hidden=!on;if(on)m++});box.hidden=!m}
  pa.querySelectorAll('.concurso').forEach(function(c){c.hidden=!conc});
  var at=pa.querySelector('.subaba.ativa:not([hidden])');if(conc&&!at&&bs[0])bs[0].click()}
 window.verTipoSeguido=function(k){if(pa)verTipo(k)};
 // v140: o Calendario mostra so o que voce segue
 function cal(){var a=document.querySelector('#p-calendario .agenda');if(!a)return;var l=lerS(),tot=0,sem=0;
  a.querySelectorAll('.ag-dia').forEach(function(d){var n=0;d.querySelectorAll('.ag-ev').forEach(function(ev){
    var on=!!ev.dataset.f&&l.indexOf(ev.dataset.f)>=0;ev.hidden=!on;if(on)n++});
   var hj=d.classList.contains('hoje');d.hidden=!n&&!hj;var nd=d.querySelector('.ag-nada');if(nd)nd.hidden=n>0;
   tot+=n;if(hj||d.classList.contains('perto'))sem+=n});
  a.querySelectorAll('.ag-mes').forEach(function(h){var x=h.nextElementSibling,vis=false;
   while(x&&!x.classList.contains('ag-mes')){if(!x.hidden)vis=true;x=x.nextElementSibling}h.hidden=!vis});
  var vz=document.querySelector('#p-calendario .cal-vazio');if(vz)vz.hidden=tot>0;a.hidden=!tot;
  var rs=document.querySelector('#p-calendario .cal-resumo');if(rs)rs.innerHTML=tot?'<b>'+tot+'</b> evento'+(tot>1?'s':'')+
   ' do que você segue nos próximos dias, <b>'+sem+'</b> nos próximos 7 dias.':'Prazos, provas e resultados do que você segue.'}
 window.marcarCal=cal;
 function montar(){if(!pa||!t)return;var l=lerS(),barra=pa.querySelector('.subabas');
  pa.querySelectorAll('.subaba.dyn,.concurso.ficha').forEach(function(x){x.remove()});var n=0,primeiro=null;
  l.forEach(function(id){var f=ficha(id);if(!f)return;n++;var c=f.cloneNode(true),b=document.createElement('button');
   b.className='subaba dyn';b.dataset.c='f'+id;b.dataset.aba=f.dataset.aba||'concursos';b.setAttribute('role','tab');b.textContent=f.dataset.nome.slice(0,48);
   b.onclick=function(){verC(b.dataset.c)};barra.appendChild(b);pa.appendChild(c);if(window.ligarTopicos)ligarTopicos(c);
   if(!primeiro)primeiro=b.dataset.c});
  var ni=montarItens();n+=ni;
  var vz=pa.querySelector('.seguidos-vazio');if(vz)vz.hidden=n>0;var lv=pa.querySelector('.levar');if(lv)lv.hidden=!lerL().length;
  var sn=pa.querySelector('.seguidos-n');if(sn)sn.textContent=n?n+' seguido'+(n>1?'s':'')+
   (fixos.length?' ('+fixos.length+' fixo'+(fixos.length>1?'s':'')+')':' neste aparelho'):'';
  if(!pa.querySelector('.concurso.ativo')&&primeiro)verC(primeiro);
  var nv=document.querySelector("nav .abas a[data-aba='acompanhando'] .n");
  tipos();if(nv)nv.textContent=(pa.querySelectorAll('.subaba').length+ni||'');if(window.ligarGcal)ligarGcal(pa);botoes();hojeLista()}
 document.addEventListener('click',function(e){var b=e.target.closest('button.seguir');
  if(b){e.preventDefault();e.stopPropagation();
   if(fixos.indexOf(b.dataset.f)>=0){alert('Este concurso está fixo na configuração do site. Para deixar de seguir, tire-o da lista "seguindo".');return}
   var l=lerL(),i=l.indexOf(b.dataset.f);if(i>=0)l.splice(i,1);else l.push(b.dataset.f);
   gravar(l);var ativo=pa&&pa.querySelector('.concurso.ativo');botoes();if(i<0)avisoFeed(b.dataset.f,b.dataset.t);
   carregarFichas(function(){montar();if(ativo&&ativo.isConnected)verC(ativo.dataset.c)});return}
  var lv=e.target.closest('button.levar');if(lv){var u=location.origin+location.pathname+'#seguir='+lerL().join(',');
   if(navigator.clipboard)navigator.clipboard.writeText(u).then(function(){lv.textContent='Link copiado: abra no outro aparelho'},
    function(){prompt('Abra este link no outro aparelho:',u)});else prompt('Abra este link no outro aparelho:',u)}},true);
 window.montarSeguidos=montar;
 window.carregarFichas=function(cb){if(!t||t.dataset.ok||!t.dataset.src||!lerS().length)return cb();
  fetch(t.dataset.src,{cache:'no-cache'}).then(function(r){return r.ok?r.text():''}).then(function(h){
   t.innerHTML=h;t.dataset.ok='1';cb()}).catch(function(){cb()})}})();
window.ligarTopicos=function(raiz){var ls={};try{ls=JSON.parse(localStorage.getItem('topicos')||'{}')}catch(e){}
 raiz.querySelectorAll('.preparo .topicos').forEach(function(d){
  var cs=d.querySelectorAll('input[type=checkbox]');
  function conta(){var n=0;cs.forEach(function(c){if(c.checked)n++});d.querySelector('.feitos').textContent=n;
   d.querySelector('summary .barra span').style.width=(cs.length?100*n/cs.length:0)+'%'}
  cs.forEach(function(c){c.checked=!!ls[c.dataset.k];c.onchange=function(){if(c.checked)ls[c.dataset.k]=1;else delete ls[c.dataset.k];
   try{localStorage.setItem('topicos',JSON.stringify(ls))}catch(e){};conta()}});conta()})};
ligarTopicos(document);carregarFichas(montarSeguidos);
(function(){var p=document.getElementById('p-acompanhando');if(!p)return;
 var bs=p.querySelectorAll('.subaba'),cs=p.querySelectorAll('.concurso');
 function ver(i){bs.forEach(function(b){b.classList.toggle('ativa',b.dataset.c==i)});
  cs.forEach(function(c){c.classList.toggle('ativo',c.dataset.c==i)})}
 bs.forEach(function(b){b.onclick=function(){ver(b.dataset.c)}});
 var inv=false;try{inv=localStorage.getItem('acomp-antigos')=='1'}catch(e){}
 var ct=[].filter.call(cs,function(c){return c.querySelector('.linha-tempo')&&c.querySelector('.inverter')});
 function ordem(){ct.forEach(function(c){var ol=c.querySelector('.linha-tempo'),li=[].slice.call(ol.children);
   li.sort(function(a,b){return a.dataset.i-b.dataset.i});if(inv)li.reverse();li.forEach(function(x){ol.appendChild(x)});
   c.querySelector('.inverter').textContent=inv?'Últimas primeiro ↓':'Mais antigos primeiro ↑'})}
 ct.forEach(function(c){[].slice.call(c.querySelector('.linha-tempo').children).forEach(function(x,i){x.dataset.i=i});
  c.querySelector('.inverter').onclick=function(){inv=!inv;try{localStorage.setItem('acomp-antigos',inv?'1':'0')}catch(e){}ordem()}});
 ordem()})();
document.querySelectorAll('.painel').forEach(function(p){
 var chips=p.querySelectorAll('.chip'),busca=p.querySelector('input'),ordem=p.querySelector('select'),
 lista=p.querySelector('.lista');if(!lista)return;var filtro='';
 function aplicar(){var q=(busca&&busca.value||'').toLowerCase(),
   divs=!filtro&&!q&&(!ordem||ordem.value=='novos');
  lista.querySelectorAll('.divisor').forEach(function(d){d.style.display=divs?'':'none'});
  lista.querySelectorAll('.card').forEach(function(c){
   var ok=(!filtro||(filtro=='novo'?c.classList.contains('novo'):filtro.indexOf('g:')==0?c.dataset.grp==filtro.slice(2):c.dataset.et==filtro))&&
          (!q||c.textContent.toLowerCase().indexOf(q)>=0);
   c.style.display=ok?'':'none'});}
 chips.forEach(function(ch){ch.onclick=function(){chips.forEach(function(x){x.classList.remove('ativo')});
  ch.classList.add('ativo');filtro=ch.dataset.et;aplicar()}});
 if(busca)busca.oninput=aplicar;
 if(ordem)ordem.onchange=function(){var cs=[].slice.call(lista.querySelectorAll('.card')),
   novos=lista.querySelector('.novo-div'),ant=[].slice.call(lista.querySelectorAll('.divisor')).pop();
  function est(a,b){return (+b.dataset.pts)-(+a.dataset.pts)||(+a.dataset.ord||9e12)-(+b.dataset.ord||9e12)}
  if(ordem.value=='novos'&&novos){var n=cs.filter(function(c){return c.classList.contains('novo')}).sort(est),
    v=cs.filter(function(c){return !c.classList.contains('novo')}).sort(est);
   lista.appendChild(novos);n.forEach(function(c){lista.appendChild(c)});lista.appendChild(ant);
   v.forEach(function(c){lista.appendChild(c)})}
  else{cs.sort(ordem.value=='prazo'?function(a,b){return (+a.dataset.ord||9e12)-(+b.dataset.ord||9e12)}:est);
   cs.forEach(function(c){lista.appendChild(c)})}
  aplicar()};
});
