var OCULTOS={};try{OCULTOS=JSON.parse(localStorage.getItem('ocultos')||'{}')}catch(e){}
function salvarOcultos(){try{localStorage.setItem('ocultos',JSON.stringify(OCULTOS))}catch(e){}}
window.aplicarOcultos=aplicarOcultos;
function aplicarOcultos(){document.querySelectorAll('.card[data-id]').forEach(function(c){c.classList.toggle('oculto',!!OCULTOS[c.dataset.id])});
 document.querySelectorAll('.painel').forEach(function(p){var n=p.querySelectorAll('.card.oculto').length,m=p.querySelector('.mostrar-ocultos');
  if(!m){m=document.createElement('p');m.className='mostrar-ocultos';p.appendChild(m)}
  m.innerHTML=n?(n+' item(ns) ocultado(s) por você nesta aba · <button>mostrar de novo</button>'):'';
  var b=m.querySelector('button');if(b)b.onclick=function(){p.querySelectorAll('.card.oculto').forEach(function(c){delete OCULTOS[c.dataset.id]});
   salvarOcultos();aplicarOcultos()}})}
/* v143 (B9): tratado no documento, assim o botao funciona tambem nas copias dos resultados da busca */
document.addEventListener('click',function(ev){var b=ev.target.closest('.card .ocultar');if(!b)return;ev.preventDefault();
 var id=b.closest('.card').dataset.id;OCULTOS[id]=Date.now();salvarOcultos();
 document.querySelectorAll('#p-busca .card[data-id="'+id+'"]').forEach(function(c){c.remove()});aplicarOcultos();
 document.querySelectorAll('.painel').forEach(function(p){if(p._aplicar)p._aplicar()})});
/* v143 (L3): os motivos ficam numa linha; um toque abre o texto todo */
document.addEventListener('click',function(e){var m=e.target.closest('.card .motivos');if(m)m.classList.toggle('aberto')});
document.addEventListener('keydown',function(e){var m=e.target.closest&&e.target.closest('.card .motivos');
 if(m&&(e.key=='Enter'||e.key==' ')){e.preventDefault();m.classList.toggle('aberto')}});
aplicarOcultos();
function abrir(id){if(id=='seguindo')id='acompanhando';if(id=='pos-docs')id='posdocs';if(!document.getElementById('p-'+id))id='hoje';window.scrollTo({top:0,behavior:'instant'});
document.querySelectorAll('.painel').forEach(function(p){p.classList.toggle('ativo',p.id=='p-'+id)});
var g={oportunidades:'concursos',posdocs:'concursos',artigos:'concursos'}[id]||id;
document.querySelectorAll('nav .abas a[data-aba]').forEach(function(b){var on=b.dataset.aba==g;b.classList.toggle('ativa',on);
 if(on)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')});
var pn=document.getElementById('p-'+id),sp=pn&&(pn.querySelector('.subpagina.ativa')||pn);if(sp&&window.MF)MF.partes(null,sp);
var na=document.querySelector("nav .abas a[data-aba='"+g+"']");document.title=(na&&g!='hoje'?na.firstChild.textContent.trim()+' · ':'')+'Meus feeds';marcarArea()}
function marcarArea(){var p=document.querySelector('.painel.ativo');if(!p)return;var b=p.querySelector('.paginas-abas .pag.ativa'),
 sec=p.id.slice(2)+':'+(b?b.dataset.p:'0'),ls=p.querySelectorAll('.area-nav a'),
 exato=[].some.call(ls,function(a){return a.dataset.sec==sec});
 ls.forEach(function(a){var on=exato?a.dataset.sec==sec:a.dataset.sec==p.id.slice(2)+':0';a.classList.toggle('ativa',on);
  if(on)a.setAttribute('aria-current','true');else a.removeAttribute('aria-current')});
 var vt=p.querySelector('.ver-sub');if(vt){var em=b&&b.dataset.p!='0';vt.textContent=em?'← Voltar à lista':vt.dataset.rot;vt.dataset.ir=em?'0':vt.dataset.p}}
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
  bs.forEach(function(x){x.setAttribute('aria-selected',x==b)});
  ss.forEach(function(s){var on=s.dataset.p==b.dataset.p;s.classList.toggle('ativa',on);if(on&&window.MF)MF.partes(null,s)});marcarArea()}})});
/* v143 (L1): uma barra por area. Nas abas Fisica e Farmacia as subpaginas que ja estao na barra da area (Editais,
   Previstos) nao repetem; a que nao esta (Temas) vira um botao "Ver temas" no topo da secao. */
document.querySelectorAll('.painel.area-fisica').forEach(function(p){var barra=p.querySelector('.paginas-abas');if(!barra)return;
 var aba=p.id.slice(2),nav=p.querySelector('.area-nav');
 [].forEach.call(barra.querySelectorAll('.pag'),function(b){if(nav&&nav.querySelector('a[data-sec="'+aba+':'+b.dataset.p+'"]'))return;
  var v=document.createElement('button');v.className='acao ver-sub';v.dataset.p=b.dataset.p;v.dataset.ir=b.dataset.p;
  v.dataset.rot='Ver '+b.childNodes[0].textContent.trim().toLowerCase()+(b.querySelector('.n')?' ('+b.querySelector('.n').textContent+')':'');
  v.textContent=v.dataset.rot;v.onclick=function(){var alvo=barra.querySelector('.pag[data-p="'+v.dataset.ir+'"]');if(alvo)alvo.click()};
  (nav||barra).insertAdjacentElement('afterend',v)})});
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
   b.textContent=on?(fx?'★ Seguindo (fixo)':'★ Seguindo'):'☆ Seguir';
   b.setAttribute('aria-label',on?'Deixar de seguir este item':'Seguir este item')});cal();semana()}
 window.botoesSeguir=botoes;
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
 function cal(){var a=document.querySelector('#p-calendario .agenda'),l=lerS(),tot=0,sem=0;
  /* v144: a agenda fica em partes/calendario.html e so baixa quando ha algo seguido (ou a aba abre) */
  if(!a){var pt=document.querySelector('#p-calendario .parte[data-parte]');
   var ns0=document.querySelector('#p-hoje .n-seg');if(ns0)ns0.textContent=0;
   var vz0=document.querySelector('#p-calendario .cal-vazio');if(vz0)vz0.hidden=!!l.length;
   if(pt&&l.length&&window.MF)MF.parte(pt);return}
  a.querySelectorAll('.ag-dia').forEach(function(d){var n=0;d.querySelectorAll('.ag-ev').forEach(function(ev){
    var on=!!ev.dataset.f&&l.indexOf(ev.dataset.f)>=0;ev.hidden=!on;if(on)n++});
   var hj=d.classList.contains('hoje');d.hidden=!n&&!hj;var nd=d.querySelector('.ag-nada');if(nd)nd.hidden=n>0;
   tot+=n;if(hj||d.classList.contains('perto'))sem+=n});
  a.querySelectorAll('.ag-mes').forEach(function(h){var x=h.nextElementSibling,vis=false;
   while(x&&!x.classList.contains('ag-mes')){if(!x.hidden)vis=true;x=x.nextElementSibling}h.hidden=!vis});
  var ns=document.querySelector('#p-hoje .n-seg');if(ns)ns.textContent=tot;
  var vz=document.querySelector('#p-calendario .cal-vazio');if(vz)vz.hidden=tot>0;a.hidden=!tot;
  var rs=document.querySelector('#p-calendario .cal-resumo');if(rs)rs.innerHTML=tot?'<b>'+tot+'</b> evento'+(tot>1?'s':'')+
   ' do que você segue nos próximos dias, <b>'+sem+'</b> nos próximos 7 dias.':'Prazos, provas e resultados do que você segue.'}
 window.marcarCal=cal;
 // v144: no Hoje, "Fecham nos proximos 7 dias" mostra so o que voce segue
 function semana(){var b=document.querySelector('#p-hoje .hoje-semana');if(!b)return;var l=lerS(),n=0;
  b.querySelectorAll('.linha[data-f]').forEach(function(x){var on=l.indexOf(x.dataset.f)>=0;x.hidden=!on;if(on)n++});
  var ls=b.querySelector('.linhas');if(ls)ls.hidden=!n;var vz=b.querySelector('.semana-vazia');if(vz)vz.hidden=!!n;
  var c=b.querySelector('.funil-passo');if(c)c.textContent=n;var st=document.querySelector('.n-semana');if(st)st.textContent=n}
 document.addEventListener('parte-carregada',function(e){if(e.detail&&e.detail.closest&&e.detail.closest('#p-calendario'))cal()});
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
/* v143 (B1, B5, B6, B7, L2, L4): busca e filtros de cada secao. A caixa usa o mesmo motor da busca do topo;
   os filtros se somam (regiao, estado, prazo, afinidade, tipo de vaga, etiqueta, salario, novos, seguidos);
   tudo vai para o endereco (?b= e ?f=), e o Voltar desfaz. */
function lerSeguidos(){try{return JSON.parse(localStorage.getItem('seguidos')||'[]')}catch(e){return []}}
(function(){var modo='';try{modo=localStorage.getItem('modo')||''}catch(e){}
 function poe(m){modo=m;document.body.classList.toggle('modo-lista',m=='lista');
  document.querySelectorAll('button.modo').forEach(function(b){b.setAttribute('aria-pressed',m=='lista');b.textContent=m=='lista'?'Cartões':'Lista'})}
 poe(modo);document.addEventListener('click',function(e){var b=e.target.closest('button.modo');if(!b)return;
  var m=modo=='lista'?'':'lista';try{localStorage.setItem('modo',m)}catch(x){}poe(m)})})();
document.querySelectorAll('.painel').forEach(function(p){
 var lista=p.querySelector('.lista.lista-grade'),busca=p.querySelector('input.busca-aba'),ordem=p.querySelector('select.ordem');
 if(!lista||!busca)return;
 var chips=p.querySelectorAll('.chips-rapidos .chip'),fbox=p.querySelector('.filtros'),fbtn=p.querySelector('.abrir-filtros'),
  cont=p.querySelector('.conta-itens'),semr=p.querySelector('.sem-resultado'),chip='',aba=p.id.slice(2);
 var cards=[].slice.call(lista.querySelectorAll('.card'));
 function F(){var f={};fbox.querySelectorAll('[data-f]').forEach(function(x){var v=x.type=='checkbox'?(x.checked?'1':''):x.value;if(v)f[x.dataset.f]=v});return f}
 function passa(c,f,semChip){var d=c.dataset;
  if(!semChip&&chip&&!(chip=='novo'?c.classList.contains('novo'):chip.indexOf('g:')==0?d.grp==chip.slice(2):d.et==chip))return false;
  if(f.reg&&f.reg.split(',').indexOf(d.reg)<0)return false;
  if(f.uf&&(' '+(d.uf||'')+' ').indexOf(' '+f.uf+' ')<0)return false;
  if(f.prazo){var o=+d.ord;if(f.prazo=='sem'){if(o)return false}else{if(!o)return false;var k=MF.dias(o);if(k<0||k>+f.prazo)return false}}
  if(f.af&&(+d.s||0)<+f.af)return false;
  if(f.tipo&&(' '+(d.tipo||'')+' ').indexOf(' '+f.tipo+' ')<0)return false;
  if(f.et&&d.et!=f.et)return false;
  if(f.sal&&d.sal!='1')return false;
  if(f.novo&&!c.classList.contains('novo'))return false;
  if(f.seg){var b=c.querySelector('button.seguir');if(!b||lerSeguidos().indexOf(b.dataset.f)<0)return false}
  return true}
 function aplicar(semUrl){var P=MF.parse(busca.value),f=F(),n=0,tot=0,nf=Object.keys(f).length,limpo=!chip&&!nf&&P.vazio;
  lista.querySelectorAll('.divisor').forEach(function(d){d.style.display=limpo&&(!ordem||ordem.value=='novos')?'':'none'});
  cards.forEach(function(c){if(c.classList.contains('oculto'))return;tot++;var ok=passa(c,f)&&MF.casa(c,P)>0;c.style.display=ok?'':'none';
   c.querySelectorAll('mark').forEach(function(m){m.replaceWith(document.createTextNode(m.textContent))});
   if(ok){n++;if(!P.vazio)MF.realce(c,P)}});
  /* os numeros dos chips acompanham a busca e os filtros */
  chips.forEach(function(ch){var k=ch.dataset.et,m=0;cards.forEach(function(c){if(c.classList.contains('oculto'))return;
    var antes=chip;chip=k;if(passa(c,f)&&MF.casa(c,P)>0)m++;chip=antes});var s=ch.querySelector('.n');if(s)s.textContent=m});
  cont.textContent=limpo?'':(n+' de '+tot+(tot==1?' item':' itens'));
  if(semr)semr.hidden=n>0;if(fbtn)fbtn.querySelector('.nf').textContent=nf?'('+nf+')':'';
  if(fbtn)fbtn.classList.toggle('com',nf>0);
  if(!semUrl)gravarUrl(f)}
 p._aplicar=function(){aplicar(true)};
 var empurrou=false;
 function gravarUrl(f){if(location.hash.slice(1)!=aba&&!(location.hash==''&&aba=='hoje'))return;var u=new URL(location.href);
  var fs=Object.keys(f).map(function(k){return k+':'+f[k]});if(chip)fs.push('chip:'+chip);
  if(busca.value.trim())u.searchParams.set('b',busca.value.trim());else u.searchParams.delete('b');
  if(fs.length)u.searchParams.set('f',fs.join(';'));else u.searchParams.delete('f');
  if(u.href==location.href)return;if(!empurrou){history.pushState({},'',u);empurrou=true}else history.replaceState({},'',u)}
 function lerUrl(){if(location.hash.slice(1)!=aba)return false;var u=new URLSearchParams(location.search),f={};
  (u.get('f')||'').split(';').forEach(function(x){var i=x.indexOf(':');if(i>0)f[x.slice(0,i)]=x.slice(i+1)});
  busca.value=u.get('b')||'';chip=f.chip||'';delete f.chip;
  fbox.querySelectorAll('[data-f]').forEach(function(x){var v=f[x.dataset.f]||'';if(x.type=='checkbox')x.checked=!!v;else x.value=v});
  chips.forEach(function(x){x.classList.toggle('ativo',x.dataset.et==chip)});return true}
 window.addEventListener('popstate',function(){if(lerUrl()){empurrou=false;aplicar(true)}});
 chips.forEach(function(ch){ch.setAttribute('aria-pressed',ch.classList.contains('ativo'));ch.onclick=function(){
  chips.forEach(function(x){x.classList.toggle('ativo',x==ch);x.setAttribute('aria-pressed',x==ch)});chip=ch.dataset.et;empurrou=false;aplicar()}});
 var tb;busca.addEventListener('input',function(){clearTimeout(tb);tb=setTimeout(aplicar,120)});
 busca.addEventListener('keydown',function(e){if(e.key=='Enter'){var a=[].filter.call(lista.querySelectorAll('.card h3 a'),function(x){
  return x.closest('.card').style.display!='none'})[0];if(a)a.click()}});
 fbox.addEventListener('change',function(){empurrou=false;aplicar()});
 if(fbtn)fbtn.onclick=function(){var on=!p.classList.contains('filtros-abertos');p.classList.toggle('filtros-abertos',on);fbtn.setAttribute('aria-expanded',on)};
 p.querySelectorAll('.limpar-filtros').forEach(function(b){b.onclick=function(){busca.value='';chip='';
  fbox.querySelectorAll('[data-f]').forEach(function(x){if(x.type=='checkbox')x.checked=false;else x.value=''});
  chips.forEach(function(x,i){x.classList.toggle('ativo',i==0)});empurrou=false;aplicar()}});
 if(ordem)ordem.onchange=function(){var cs=cards.slice(),novos=lista.querySelector('.novo-div'),ant=[].slice.call(lista.querySelectorAll('.divisor')).pop();
  function est(a,b){return (+b.dataset.pts)-(+a.dataset.pts)||(+a.dataset.ord||9e12)-(+b.dataset.ord||9e12)}
  if(ordem.value=='novos'&&novos){var n=cs.filter(function(c){return c.classList.contains('novo')}).sort(est),
    v=cs.filter(function(c){return !c.classList.contains('novo')}).sort(est);
   lista.appendChild(novos);n.forEach(function(c){lista.appendChild(c)});lista.appendChild(ant);v.forEach(function(c){lista.appendChild(c)})}
  else{cs.sort(ordem.value=='prazo'?function(a,b){return (+a.dataset.ord||9e12)-(+b.dataset.ord||9e12)}:est);cs.forEach(function(c){lista.appendChild(c)})}
  aplicar(true)};
 if(lerUrl())aplicar(true)});
