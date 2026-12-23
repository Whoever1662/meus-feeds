var OCULTOS={};try{OCULTOS=JSON.parse(localStorage.getItem('ocultos')||'{}')}catch(e){}
function salvarOcultos(){try{localStorage.setItem('ocultos',JSON.stringify(OCULTOS))}catch(e){}}
window.aplicarOcultos=aplicarOcultos;
function aplicarOcultos(){var co=document.getElementById('cedo-ocultos');if(co)co.parentNode.removeChild(co);/* v154 */
 document.querySelectorAll('.card[data-id],.prev[data-id]').forEach(function(c){c.classList.toggle('oculto',!!OCULTOS[c.dataset.id])});
 document.querySelectorAll('.painel').forEach(function(p){var n=p.querySelectorAll('.card.oculto,.prev.oculto').length,m=p.querySelector('.mostrar-ocultos');
  if(!m){m=document.createElement('p');m.className='mostrar-ocultos';p.appendChild(m)}
  m.innerHTML=n?(n+' item(ns) ocultado(s) por você nesta aba · <button>mostrar de novo</button>'):'';
  var b=m.querySelector('button');if(b)b.onclick=function(){p.querySelectorAll('.card.oculto,.prev.oculto').forEach(function(c){delete OCULTOS[c.dataset.id]});
   salvarOcultos();aplicarOcultos()}})}
/* v143 (B9): tratado no documento, assim o botao funciona tambem nas copias dos resultados da busca */
document.addEventListener('click',function(ev){var b=ev.target.closest('.card .ocultar,.prev .ocultar');if(!b)return;ev.preventDefault();
 var id=b.closest('.card,.prev').dataset.id;OCULTOS[id]=Date.now();salvarOcultos();
 document.querySelectorAll('#p-busca .card[data-id="'+id+'"]').forEach(function(c){c.remove()});aplicarOcultos();
 document.querySelectorAll('.painel').forEach(function(p){if(p._aplicar)p._aplicar()})});
/* v143 (L3): os motivos ficam numa linha; um toque abre o texto todo */
document.addEventListener('click',function(e){var m=e.target.closest('.card .motivos');if(m)m.classList.toggle('aberto')});
document.addEventListener('keydown',function(e){var m=e.target.closest&&e.target.closest('.card .motivos');
 if(m&&(e.key=='Enter'||e.key==' ')){e.preventDefault();m.classList.toggle('aberto')}});
aplicarOcultos();
/* v146: cada secao e uma pagina; o painel aberto ja vem marcado no HTML */
var PAINEL=document.querySelector('main > .painel.ativo');
function painelDaUrl(){return PAINEL?PAINEL.id.slice(2):''}
document.addEventListener('click',function(e){var b=e.target.closest('button.copiar');if(!b)return;
 var u=new URL(b.dataset.href,MF.raiz).href;function ok(){var t=b.textContent;b.textContent='Copiado ✓';
 setTimeout(function(){b.textContent=t},1600)}
 if(navigator.clipboard)navigator.clipboard.writeText(u).then(ok,function(){prompt('Copie o endereço:',u)});
 else prompt('Copie o endereço:',u)});

function gcalUrl(id){var u=new URL('cal/'+id+'.ics',MF.raiz).href.replace(/^https?:/,'webcal:');
 return 'https://calendar.google.com/calendar/render?cid='+encodeURIComponent(u)}
window.ligarGcal=function(raiz){(raiz||document).querySelectorAll('a.gcal[data-cal]').forEach(function(a){a.href=gcalUrl(a.dataset.cal)})};
function botao(cls,txt,href){var c=document.createElement(href?'a':'button');c.className='acao '+cls;c.textContent=txt;
 if(href){c.dataset.cal=href;c.href=gcalUrl(href);c.target='_blank';c.rel='noopener'}return c}
function avisoFeed(id,tipo){var v=document.getElementById('aviso-feed');if(v)v.remove();v=document.createElement('div');
 v.id='aviso-feed';v.className='aviso-feed';v.setAttribute('role','status');
 var p=document.createElement('p'),b=document.createElement('b');b.textContent='Seguindo neste aparelho. ';p.appendChild(b);
 p.appendChild(document.createTextNode(tipo=='p'?'Ele entrou em Seguindo. Quando o edital sair, ele aparece em Editais.':tipo=='o'?'Ele entrou em Seguindo e na Agenda. Quer as datas no Google Agenda? '+
  'Este item tem um calendário próprio.':'Ele entrou em Seguindo e na Agenda. Este concurso tem feed RSS e calendário próprios, '+
  'para o seu leitor e para o Google Agenda.'));v.appendChild(p);
 var bs=document.createElement('div');bs.className='aviso-botoes';
 if(tipo!='o'&&tipo!='p'){var c=botao('copiar','Copiar feed');c.dataset.href='concurso/'+id+'.xml';bs.appendChild(c)}
 if(tipo!='p'){bs.appendChild(botao('gcal','Google Agenda',id));
 var k=botao('copiar','Copiar link');k.dataset.href='cal/'+id+'.ics';bs.appendChild(k)}
 var x=botao('fechar','Fechar');x.onclick=function(){v.remove()};bs.appendChild(x);
 v.appendChild(bs);document.body.appendChild(v);setTimeout(function(){if(v.isConnected)v.remove()},20000)}
(function(){var t=document.getElementById('t-fichas'),pa=document.getElementById('p-acompanhando');
 var fixos=((t&&t.dataset.fixos)||'').split(',').filter(Boolean);
 function lerL(){try{return JSON.parse(localStorage.getItem('seguidos')||'[]')}catch(e){return []}}
 function lerS(){var l=lerL();fixos.forEach(function(x){if(l.indexOf(x)<0)l.push(x)});return l}
 function gravar(l){try{localStorage.setItem('seguidos',JSON.stringify(l))}catch(e){}if(window.contarSeguindo)contarSeguindo()}
 var m=(location.hash||'').match(/^#seguir=([A-Za-z0-9_,-]+)/)||(location.search||'').match(/[?&]seguir=([A-Za-z0-9_,-]+)/);
 if(m){var l=lerL();m[1].split(',').forEach(function(x){if(x&&l.indexOf(x)<0)l.push(x)});gravar(l);
  location.replace(MF.raiz+'seguindo/');return}
 function ficha(id){return t?t.content.querySelector('.ficha[data-f="'+id+'"]'):null}
 function botoes(){var l=lerS();document.querySelectorAll('button.seguir').forEach(function(b){
   var on=l.indexOf(b.dataset.f)>=0,fx=fixos.indexOf(b.dataset.f)>=0;b.setAttribute('aria-pressed',on);
   b.textContent=on?(fx?'★ Seguindo (fixo)':'★ Seguindo'):'☆ Seguir';
   b.setAttribute('aria-label',on?'Deixar de seguir este item':'Seguir este item')});cal();semana()}
 window.botoesSeguir=botoes;
 function verC(id){if(!pa)return;if(window.lerSeguido&&id){lerSeguido(String(id).replace(/^f/,''));pa.querySelectorAll('.subaba[data-c="'+id+'"] .nv').forEach(function(x){x.remove()})}pa.querySelectorAll('.subaba').forEach(function(b){b.classList.toggle('ativa',b.dataset.c==id)});
  pa.querySelectorAll('.concurso').forEach(function(c){c.classList.toggle('ativo',c.dataset.c==id)})}
 window.verConcurso=verC;
 function hojeLista(){var h=document.querySelector('.hoje-seguindo');if(!h)return;var ul=h.querySelector('ul'),l=lerS(),
   agora=Date.now()/1000,n=0;ul.innerHTML='';
  l.forEach(function(id){var f=ficha(id);if(!f)return;n++;var p=+f.dataset.prox,li=document.createElement('li'),
    a=document.createElement('a');a.href='seguindo/?c=f'+encodeURIComponent(id);a.textContent=f.dataset.nome;
    li.appendChild(a);var s=document.createElement('span');s.className='pts';
    if(p){var d=Math.round((p-agora)/86400);s.textContent=(d<=0?'hoje':d==1?'amanhã':'em '+d+' dias')+': '+f.dataset.proxn}
    else s.textContent='sem próxima etapa com data';li.appendChild(s);
    if(f.dataset.alerta){var w=document.createElement('span');w.className='hoje-alerta';w.textContent='⚠ '+f.dataset.alerta;li.appendChild(w)}
    ul.appendChild(li)});
  itens().forEach(function(it){n++;var li=document.createElement('li'),a=document.createElement('a');a.href=it.href||'e/'+it.id+'/';
   a.textContent=it.nome;li.appendChild(a);var s=document.createElement('span');s.className='pts';s.textContent=it.tipo+' \u00b7 '+it.prazo;
   li.appendChild(s);ul.appendChild(li)});
  var rz=h.querySelector('.seg-resumo');if(rz)rz.textContent=n?(n==1?'1 item seguido':n+' itens seguidos'):'';
  if(!n)ul.innerHTML="<li class='seg-vazio'>Você ainda não segue nada. Toque em ☆ Seguir num edital, numa oportunidade ou "+
   "num pós-doc e ele aparece aqui, com a próxima data.</li>"}
 // v140: oportunidades e pos-docs seguidos (o que se sabe deles vem do card na propria pagina)
 var TI=document.getElementById('t-itens');
 function itens(){var r=[],agora=Date.now()/1000;if(!TI)return r;lerS().forEach(function(id){if(!/^[A-Za-z0-9_-]+$/.test(id)||ficha(id))return;
   var c=TI.content.querySelector('i[data-f="'+id+'"]');if(!c)return;
   var fim=+c.dataset.fim,d=fim?Math.round((fim-agora)/86400):null;
   r.push({id:id,nome:c.dataset.nome,s:+c.dataset.s||0,href:c.dataset.href||'',tipo:c.dataset.tipo=='posdocs'?'Pós-doc':c.dataset.tipo=='especializacoes'?'Especialização':c.dataset.tipo=='previstos'?'Previsto':'Oportunidade',k:c.dataset.tipo,
    prazo:c.dataset.tipo=='previstos'?(c.dataset.sit||'sem edital ainda'):d===null?(c.dataset.c?'matrícula contínua':'sem prazo informado'):d<0?'prazo encerrado':d==0?'fecha hoje':d==1?'fecha amanhã':'fecha em '+d+' dias'})});return r}
 function montarItens(){var box=pa&&pa.querySelector('.seguidos-itens');if(!box)return 0;var ul=box.querySelector('ul'),its=itens();
  ul.innerHTML='';its.forEach(function(it){var li=document.createElement('li'),a=document.createElement('a');a.href=it.href||'e/'+it.id+'/';
   li.dataset.tipo=it.k=='posdocs'||it.k=='especializacoes'||it.k=='previstos'?it.k:'oportunidades';
   a.className='si-tit';a.textContent=it.nome;li.appendChild(a);if(it.s){var af=document.createElement('span');af.className='afin a'+it.s+' mini';af.title='afinidade '+it.s+' de 5';for(var q=0;q<5;q++){var ib=document.createElement('i');if(q<it.s)ib.className='ok';af.appendChild(ib)}li.appendChild(af)}var s=document.createElement('span');s.className='pts';
   s.textContent=it.tipo+' · '+it.prazo;li.appendChild(s);var bs=document.createElement('span');bs.className='si-botoes';
   var sb=document.createElement('button');sb.className='seguir';sb.dataset.f=it.id;sb.dataset.t='o';bs.appendChild(sb);
   bs.appendChild(botao('gcal','Google Agenda',it.id));var k=botao('copiar','Copiar link');k.dataset.href='cal/'+it.id+'.ics';bs.appendChild(k);
   li.appendChild(bs);ul.appendChild(li)});box.hidden=!its.length;return its.length}
 // v140: sub-abas por tipo na aba Seguindo, no estilo das secoes de Fisica e Farmacia
 var tipoAt='';
 function tipos(){var nav=pa&&pa.querySelector('.seg-nav');if(!nav)return;var nomes=[['concursos','Física'],['farmacia','Farmácia'],
   ['oportunidades','Oportunidades'],['posdocs','Pós-docs'],['especializacoes','Especializações'],['previstos','Previstos']],n={};
  pa.querySelectorAll('.subaba').forEach(function(b){var k=b.dataset.aba||'concursos';n[k]=(n[k]||0)+1});
  pa.querySelectorAll('.seguidos-itens li').forEach(function(li){n[li.dataset.tipo]=(n[li.dataset.tipo]||0)+1});
  nav.innerHTML='';var tipos_=nomes.filter(function(x){return n[x[0]]}).length;if(tipos_>1){var at=document.createElement('a');at.href='seguindo/';at.dataset.tipo='todos';at.textContent='Todos ';var ct=document.createElement('span');ct.className='n';ct.textContent=nomes.reduce(function(s,x){return s+(n[x[0]]||0)},0);at.appendChild(ct);at.onclick=function(e){e.preventDefault();verTipo('todos')};nav.appendChild(at);n.todos=1}nomes.forEach(function(x){if(!n[x[0]])return;var a=document.createElement('a');a.href='seguindo/';
   a.dataset.tipo=x[0];a.textContent=x[1]+' ';var c=document.createElement('span');c.className='n';c.textContent=n[x[0]];a.appendChild(c);
   a.onclick=function(e){e.preventDefault();verTipo(x[0])};nav.appendChild(a)});
  nav.hidden=!nav.children.length;if(!n[tipoAt])tipoAt=(nav.firstChild&&nav.firstChild.dataset.tipo)||'';verTipo(tipoAt)}
 function verTipo(k){tipoAt=k;var nav=pa.querySelector('.seg-nav'),todos=k=='todos',conc=todos||k=='concursos'||k=='farmacia';
  nav.querySelectorAll('a').forEach(function(a){a.classList.toggle('ativa',a.dataset.tipo==k)});
  var bs=[].filter.call(pa.querySelectorAll('.subaba'),function(b){var on=todos||conc&&(b.dataset.aba||'concursos')==k;b.hidden=!on;return on});
  var barra=pa.querySelector('.subabas');if(barra)barra.hidden=!conc||!bs.length;
  var box=pa.querySelector('.seguidos-itens');if(box){var m=0;box.querySelectorAll('li').forEach(function(li){var on=todos||li.dataset.tipo==k;li.hidden=!on;if(on)m++});box.hidden=!m}
  pa.querySelectorAll('.concurso').forEach(function(c){c.hidden=!conc});
  var at=pa.querySelector('.subaba.ativa:not([hidden])');if(conc&&!at&&bs[0])bs[0].click()}
 window.verTipoSeguido=function(k){if(pa)verTipo(k)};
 // v140: o Calendario mostra so o que voce segue
 function cal(){var a=document.querySelector('#p-calendario .agenda'),l=lerS(),tot=0,sem=0,
   ns=document.querySelector('#p-hoje .n-seg');
  if(!a){var te=document.getElementById('t-ev');if(ns&&te){te.content.querySelectorAll('i').forEach(function(i){
     if(l.indexOf(i.dataset.f)>=0)tot++});ns.textContent=tot}return}
  /* v148: o calendario mostra so o que voce segue; sem nada seguido, so o aviso */
  var geral=false;
  a.querySelectorAll('.ag-dia').forEach(function(d){var n=0;d.querySelectorAll('.ag-ev').forEach(function(ev){
    var on=geral||(!!ev.dataset.f&&l.indexOf(ev.dataset.f)>=0);ev.hidden=!on;if(on)n++});
   var hj=d.classList.contains('hoje');d.hidden=!n&&!hj;var nd=d.querySelector('.ag-nada');if(nd)nd.hidden=n>0;
   tot+=n;if(hj||d.classList.contains('perto'))sem+=n});
  a.querySelectorAll('.ag-mes').forEach(function(h){var x=h.nextElementSibling,vis=false;
   while(x&&!x.classList.contains('ag-mes')){if(!x.hidden)vis=true;x=x.nextElementSibling}h.hidden=!vis});
  var vz=document.querySelector('#p-calendario .cal-vazio');if(vz)vz.hidden=!!l.length;a.hidden=!l.length;
  var rs=document.querySelector('#p-calendario .cal-resumo');if(rs)rs.innerHTML=!l.length?'Prazos, provas e resultados só do que você segue.':
   tot?'<b>'+tot+'</b> evento'+(tot>1?'s':'')+' do que você segue nos próximos dias, <b>'+sem+'</b> nos próximos 7 dias.':
   'Nada do que você segue tem data nos próximos dias.'}
 window.marcarCal=cal;
 // v144: no Hoje, "Fecham nos proximos 7 dias" mostra so o que voce segue
 function semana(){var b=document.querySelector('#p-hoje .hoje-semana');if(!b)return;var l=lerS(),n=0;
  b.querySelectorAll('.linha[data-f]').forEach(function(x){var on=l.indexOf(x.dataset.f)>=0;x.hidden=!on;if(on)n++});
  var ls=b.querySelector('.linhas');if(ls)ls.hidden=!n;var vz=b.querySelector('.semana-vazia');if(vz)vz.hidden=!!n;
  var c=b.querySelector('.funil-passo');if(c){c.textContent=n;c.classList.toggle('zero',!n)}var st=document.querySelector('.n-semana');if(st){st.textContent=n;st.classList.toggle('zero',!n);var ro=st.nextElementSibling;if(ro)ro.textContent=n==1?'seguido fecha em 7 dias':'seguidos fecham em 7 dias'}}
 document.addEventListener('parte-carregada',function(e){if(e.detail&&e.detail.closest&&e.detail.closest('#p-calendario'))cal()});
 function montar(){if(!pa||!t){botoes();hojeLista();return}var l=lerS(),barra=pa.querySelector('.subabas');
  pa.querySelectorAll('.subaba.dyn,.concurso.ficha').forEach(function(x){x.remove()});var n=0,primeiro=null;
  l.forEach(function(id){var f=ficha(id);if(!f)return;n++;var c=f.cloneNode(true),b=document.createElement('button');
   b.className='subaba dyn';b.dataset.c='f'+id;b.dataset.aba=f.dataset.aba||'concursos';b.setAttribute('role','tab');var nm=f.dataset.nome||'';b.textContent=nm.length>48?nm.slice(0,46).replace(/\s+\S*$/,'')+'…':nm;b.title=nm;
   var kn=window.novSeguido?novSeguido(id):0;if(kn){var sk=document.createElement('span');sk.className='mais nv';sk.textContent='+'+kn;sk.title='novidade'+(kn>1?'s':'')+' desde a última visita';b.appendChild(sk)}
   b.onclick=function(){verC(b.dataset.c)};barra.appendChild(b);pa.appendChild(c);if(window.ligarTopicos)ligarTopicos(c);
   if(!primeiro)primeiro=b.dataset.c});
  var ni=montarItens();n+=ni;
  var vz=pa.querySelector('.seguidos-vazio');if(vz)vz.hidden=n>0;var lv=pa.querySelector('.levar');if(lv)lv.hidden=!lerL().length;
  var sn=pa.querySelector('.seguidos-n');if(sn)sn.textContent=n?n+' seguido'+(n>1?'s':'')+
   (fixos.length?' ('+fixos.length+' fixo'+(fixos.length>1?'s':'')+')':' neste aparelho'):'';
  if(!pa.querySelector('.concurso.ativo')&&primeiro)verC(primeiro);
  var nv=document.querySelector("nav .abas a[data-aba='acompanhando'] .n");
  tipos();var cq=new URLSearchParams(location.search).get('c'),sb=cq&&/^[A-Za-z0-9_-]+$/.test(cq)&&pa.querySelector('.subaba[data-c="'+cq+'"]');
  if(sb){verTipo(sb.dataset.aba||'concursos');verC(cq)}
  if(nv)nv.textContent=(pa.querySelectorAll('.subaba').length+ni||'');if(window.ligarGcal)ligarGcal(pa);botoes();hojeLista()}
 document.addEventListener('click',function(e){var b=e.target.closest('button.seguir');
  if(b){e.preventDefault();e.stopPropagation();
   if(fixos.indexOf(b.dataset.f)>=0){alert('Este concurso está fixo na configuração do site. Para deixar de seguir, tire-o da lista "seguindo".');return}
   var l=lerL(),i=l.indexOf(b.dataset.f);if(i>=0)l.splice(i,1);else l.push(b.dataset.f);
   gravar(l);var ativo=pa&&pa.querySelector('.concurso.ativo');botoes();if(i<0)avisoFeed(b.dataset.f,b.dataset.t);
   carregarFichas(function(){montar();if(ativo&&ativo.isConnected)verC(ativo.dataset.c)});return}
  var lv=e.target.closest('button.levar');if(lv){var u=MF.raiz+'seguindo/?seguir='+lerL().join(',');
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
 function poe(m){modo=m;document.documentElement.classList.toggle('modo-lista',m=='lista');
  document.querySelectorAll('button.modo').forEach(function(b){b.setAttribute('aria-pressed',m=='lista');b.textContent=m=='lista'?'▦ Ver em cartões':'☰ Ver em lista'})}
 poe(modo);document.addEventListener('click',function(e){var b=e.target.closest('button.modo');if(!b)return;
  var m=modo=='lista'?'':'lista';try{localStorage.setItem('modo',m)}catch(x){}poe(m)})})();
document.querySelectorAll('.painel').forEach(function(p){
 var lista=p.querySelector('.lista.lista-grade'),busca=p.querySelector('input.busca-aba'),ordem=p.querySelector('select.ordem');
 if(!lista||!busca)return;
 var chips=p.querySelectorAll('.chips-rapidos .chip'),fbox=p.querySelector('.filtros'),fbtn=p.querySelector('.abrir-filtros'),
  cont=p.querySelector('.conta-itens'),semr=p.querySelector('.sem-resultado'),chip='',aba=p.id.slice(2);
 var abf=p.querySelector('.abrir-ferr');
 if(abf)abf.onclick=function(){var q=abf.parentNode,on=!q.classList.contains('ferr-aberta');q.classList.toggle('ferr-aberta',on);abf.setAttribute('aria-expanded',on)};
 var cards=[].slice.call(lista.querySelectorAll('.card'));
 /* v157: o numero de cada regiao e estado sai dos proprios cartoes (o mesmo dado que o filtro usa) */
 fbox&&fbox.querySelectorAll('select[data-f=reg],select[data-f=uf]').forEach(function(s){var k=s.dataset.f;
  [].forEach.call(s.options,function(o){if(!o.value)return;var vs=o.value.split(','),m=0;
   cards.forEach(function(c){var d=c.dataset[k]||'';if(vs.some(function(v){return k=='reg'?d==v:(' '+d+' ').indexOf(' '+v+' ')>=0}))m++});
   o.textContent=o.textContent.replace(/\s*\(\d+\)$/,'')+(o.value.indexOf(',')<0?' ('+m+')':'');o.hidden=!m;o.disabled=!m})});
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
  if(abf){var k=nf+(busca.value.trim()?1:0);abf.querySelector('.nb').textContent=k||'';abf.classList.toggle('com',k>0)}
  if(!semUrl)gravarUrl(f)}
 p._aplicar=function(){aplicar(true)};
 var empurrou=false;
 function gravarUrl(f){if(painelDaUrl()!=aba)return;var u=new URL(location.href);
  var fs=Object.keys(f).map(function(k){return k+':'+f[k]});if(chip)fs.push('chip:'+chip);
  if(busca.value.trim())u.searchParams.set('b',busca.value.trim());else u.searchParams.delete('b');
  if(fs.length)u.searchParams.set('f',fs.join(';'));else u.searchParams.delete('f');
  if(u.href==location.href)return;if(!empurrou){history.pushState({},'',u);empurrou=true}else history.replaceState({},'',u)}
 function lerUrl(){if(painelDaUrl()!=aba)return false;var u=new URLSearchParams(location.search),f={};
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
 if(ordem)ordem.onchange=function(){var cs=cards.slice(),novos=lista.querySelector('.novo-div'),ant=lista.querySelector('.ant-div')||[].slice.call(lista.querySelectorAll('.divisor:not(.andam-div)')).pop(),andv=lista.querySelector('.andam-div');
  function est(a,b){return (+b.dataset.pts)-(+a.dataset.pts)||(+a.dataset.ord||9e12)-(+b.dataset.ord||9e12)}
  if(ordem.value=='novos'&&(novos||andv)){var ab=cs.filter(function(c){return !c.classList.contains('andam')}),
    n=ab.filter(function(c){return c.classList.contains('novo')}).sort(est),
    v=ab.filter(function(c){return !c.classList.contains('novo')}).sort(est),
    a=cs.filter(function(c){return c.classList.contains('andam')}).sort(est);
   if(novos){lista.appendChild(novos);n.forEach(function(c){lista.appendChild(c)});if(ant)lista.appendChild(ant)}
   v.forEach(function(c){lista.appendChild(c)});if(andv){lista.appendChild(andv);a.forEach(function(c){lista.appendChild(c)})}}
  else{cs.sort(ordem.value=='prazo'?function(a,b){return (+a.dataset.ord||9e12)-(+b.dataset.ord||9e12)}:est);cs.forEach(function(c){lista.appendChild(c)})}
  aplicar(true)};
 if(lerUrl())aplicar(true)});
