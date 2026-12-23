/* v143: busca do topo com o motor unico (comum.js). Le so o indice gravado nos cartoes (data-qt, data-qo, data-q,
   data-qm), cobre editais, pos-docs, oportunidades, artigos, Previstos e o que voce segue, junta repetidos,
   ordena por relevancia, destaca o termo, grava ?q= no endereco (Voltar desfaz) e guarda buscas. */
(function(){var inp=document.getElementById('busca');if(!inp)return;
 var res=document.getElementById('p-busca'),url=new URLSearchParams(location.search),q0=url.get('q');if(q0)inp.value=q0;
 /* v146: a busca tem pagina propria (busca/). Nas outras, digitar leva para la, com o que foi digitado */
 if(!res){var tq;inp.addEventListener('input',function(){clearTimeout(tq);var v=inp.value.trim();if(v.length<2)return;
   tq=setTimeout(function(){try{sessionStorage.setItem('busca-foco','1')}catch(e){}
    location.href=MF.raiz+'busca/?q='+encodeURIComponent(inp.value.trim())},450)});
  minhas();return}
 try{if(sessionStorage.getItem('busca-foco')){sessionStorage.removeItem('busca-foco');inp.focus();
  inp.setSelectionRange(inp.value.length,inp.value.length)}}catch(e){}
 inp.form.onsubmit=function(e){e.preventDefault();var a=res.querySelector('.busca-res h3 a');if(a&&inp.value)a.click()};
 var NOMES={concursos:'Editais de Física',posdocs:'Pós-docs',oportunidades:'Oportunidades',especializacoes:'Especializações',farmacia:'Editais de Farmácia',artigos:'Artigos',
  acompanhando:'Seguindo'};
 function grupo(el){var p=el.closest('.painel');if(!p)return null;var aba=p.id.slice(2);
  if(aba=='busca'||aba=='hoje'||aba=='feeds'||aba=='calendario')return null;
  if(el.classList.contains('prev'))return {k:aba+'-prev',nome:'Previstos · '+(aba=='farmacia'?'Farmácia':'Física'),href:MF.rota(aba,1)};
  if(el.classList.contains('ficha'))return {k:'seg',nome:'Seguindo',href:'seguindo/'};
  return {k:aba,nome:NOMES[aba]||aba,href:MF.rota(aba,0)}}
 function itens(d){return [].slice.call((d||document).querySelectorAll('main > .painel .card[data-q], main > .painel .prev[data-q], #p-acompanhando > .concurso.ficha[data-q]'))}
 function lerB(){try{return JSON.parse(localStorage.getItem('buscas')||'[]')}catch(e){return []}}
 function gravarB(l){try{localStorage.setItem('buscas',JSON.stringify(l.slice(0,12)))}catch(e){}}
 function achar(P){var vistos={},gs={};itens().forEach(function(el){if(el.classList.contains('oculto'))return;
   var pt=MF.casa(el,P);if(!pt)return;var g=grupo(el);if(!g)return;var id=el.dataset.id||el.dataset.f||el.dataset.qt;
   if(vistos[id]&&vistos[id].pt>=pt)return;if(vistos[id]){var a=vistos[id];a.g.l.splice(a.g.l.indexOf(a),1)}
   var G=gs[g.k]||(gs[g.k]={g:g,l:[]}),r={el:el,pt:pt,g:G,id:id};G.l.push(r);vistos[id]=r});
  var lista=Object.keys(gs).map(function(k){return gs[k]}).filter(function(G){return G.l.length});
  lista.forEach(function(G){G.l.sort(function(a,b){return (+b.el.dataset.s||0)-(+a.el.dataset.s||0)||b.pt-a.pt||
   (+a.el.dataset.ord||9e12)-(+b.el.dataset.ord||9e12)});G.max=G.l[0].pt});
  lista.sort(function(a,b){return b.max-a.max||b.l.length-a.l.length});return lista}
 function copia(el){if(el.classList.contains('ficha')){var c=document.createElement('div');c.className='card v143 seg-res';
   c.dataset.qt=el.dataset.qt;var h=document.createElement('h3'),a=document.createElement('a');a.href='seguindo/?c='+encodeURIComponent(el.dataset.c);a.textContent=el.dataset.nome;h.appendChild(a);c.appendChild(h);
   if(el.dataset.proxn){var p=document.createElement('p');p.className='card-linha';p.textContent='Próxima etapa: '+el.dataset.proxn;c.appendChild(p)}return c}
  var k=el.cloneNode(true);k.classList.remove('oculto');k.style.display='';k.removeAttribute('hidden');return k}
 var t,empurrou=false;
 function busca(opc){opc=opc||{};var txt=inp.value.trim(),box=res.querySelector('.busca-res'),info=res.querySelector('.busca-info');
  if(!opc.semUrl)urlQ(txt);
  if(txt.length<2){document.body.classList.remove('buscando');box.innerHTML='';info.innerHTML='';return}
  (function(){var P=MF.parse(txt),lista=achar(P),aviso='';
   if(!lista.length){var c=MF.corrigir(P,itens());if(c){P=MF.parse(c);lista=achar(P);if(lista.length)aviso='Mostrando resultados para “'+c+'”.'}}
   var total=0,fr=document.createDocumentFragment();
   lista.forEach(function(G){total+=G.l.length;var h=document.createElement('h3');h.className='busca-aba';
    var a=document.createElement('a');a.href=G.g.href;a.textContent=G.g.nome;h.appendChild(a);
    var n=document.createElement('span');n.className='qtd';n.textContent=G.l.length;h.appendChild(document.createTextNode(' '));h.appendChild(n);
    fr.appendChild(h);var l=document.createElement('div');l.className='lista lista-grade';
    G.l.forEach(function(r){var k=copia(r.el);MF.realce(k,P);l.appendChild(k)});fr.appendChild(l)});
   box.innerHTML='';box.appendChild(fr);
   res.querySelector('.qtd').textContent=total+(total==1?' item':' itens');
   info.innerHTML='';if(aviso){var pa=document.createElement('p');pa.className='busca-aviso';pa.textContent=aviso;info.appendChild(pa)}
   if(!total){var v=document.createElement('p');v.className='vazio';v.textContent='Nada encontrado para “'+txt+'”.';box.appendChild(v)}
   if(total<5){var ar=document.createElement('p');ar.className='busca-arq';var aa=document.createElement('a');
    aa.href='arquivo/?q='+encodeURIComponent(txt);aa.textContent='Procurar também no Arquivo (itens que já saíram) →';ar.appendChild(aa);box.appendChild(ar)}
   if(window.botoesSeguir)botoesSeguir();if(window.pintarLidos)pintarLidos(box);
   var lb=lerB(),k=-1;lb.forEach(function(b,i){if(b.q==txt)k=i});
   if(k>=0){var ids=[];lista.forEach(function(G){G.l.forEach(function(r){ids.push(r.id)})});lb[k].v=ids;gravarB(lb)}
   var sv=res.querySelector('.salvar-busca'),ja=k>=0;sv.hidden=false;sv.disabled=ja||!total;sv.textContent=ja?'Busca salva ✓':'Salvar esta busca';
   document.body.classList.add('buscando');if(!opc.manterRolagem)window.scrollTo(0,0)})()}
 /* B7: o termo vai para o endereco; a primeira tecla cria uma entrada no historico (Voltar desfaz a busca) */
 function urlQ(txt){var u=new URL(location.href);if((u.searchParams.get('q')||'')==txt)return;
  if(txt.length>=2)u.searchParams.set('q',txt);else u.searchParams.delete('q');
  if(!empurrou&&txt.length>=2){history.pushState({q:txt},'',u);empurrou=true}else history.replaceState({q:txt},'',u);
  if(txt.length<2)empurrou=false}
 window.addEventListener('popstate',function(){var q=new URLSearchParams(location.search).get('q')||'';
  if(q!=inp.value){inp.value=q;empurrou=false;busca({semUrl:true})}});
 inp.addEventListener('input',function(){clearTimeout(t);t=setTimeout(busca,150)});
 inp.addEventListener('keydown',function(e){if(e.key==='Escape'){inp.value='';busca();inp.blur()}
  else if(e.key==='ArrowDown'){var a=res.querySelector('.busca-res h3 a');if(a){e.preventDefault();a.focus()}}});
 /* setas percorrem os resultados */
 res.addEventListener('keydown',function(e){if(e.key!='ArrowDown'&&e.key!='ArrowUp')return;
  var ls=[].slice.call(res.querySelectorAll('.busca-res .card h3 a')),i=ls.indexOf(document.activeElement);if(i<0)return;e.preventDefault();
  if(e.key=='ArrowDown'&&ls[i+1])ls[i+1].focus();else if(e.key=='ArrowUp')(ls[i-1]||inp).focus()});
 res.querySelector('.limpar-busca').onclick=function(){inp.value='';busca();inp.focus()};
 res.addEventListener('click',function(e){var a=e.target.closest('.busca-aba a');if(a){inp.value='';busca()}});
 /* B7: buscas salvas, cada uma com os itens novos desde a ultima vez que foi aberta */
 res.querySelector('.salvar-busca').onclick=function(){var txt=inp.value.trim(),l=lerB();if(!txt)return;
  var ids=[];achar(MF.parse(txt)).forEach(function(G){G.l.forEach(function(r){ids.push(r.id)})});
  l.unshift({q:txt,v:ids});gravarB(l);this.disabled=true;this.textContent='Busca salva ✓';minhas()};
 /* v146: as buscas salvas ficam no Hoje; a conta usa o conteudo da pagina de busca, baixado so quando ha busca salva */
 function minhas(){var box=document.getElementById('hoje-buscas');if(!box)return;var ul=box.querySelector('ul'),l=lerB();
  box.hidden=!l.length;if(!l.length)return;
  if(!minhas.tudo){if(minhas.indo)return;minhas.indo=1;
   fetch(MF.raiz+'busca/').then(function(r){return r.ok?r.text():''}).then(function(h){
    minhas.tudo=itens(new DOMParser().parseFromString(h,'text/html'));minhas()}).catch(function(){minhas.tudo=[];minhas()});return}
  var tudo=minhas.tudo;ul.innerHTML='';
  l.forEach(function(b,i){var P=MF.parse(b.q),ids=[],novos=0;tudo.forEach(function(el){if(grupo(el)&&MF.casa(el,P)){var id=el.dataset.id||el.dataset.f;
     if(ids.indexOf(id)<0){ids.push(id);if((b.v||[]).indexOf(id)<0)novos++}}});
   var li=document.createElement('li'),a=document.createElement('a');a.href='busca/?q='+encodeURIComponent(b.q);a.textContent=b.q;li.appendChild(a);
   var s=document.createElement('span');s.className='pts';s.textContent=ids.length+' ite'+(ids.length==1?'m':'ns')+(novos?' · ':'');li.appendChild(s);
   if(novos){var nv=document.createElement('b');nv.className='nv';nv.textContent=novos+' novo'+(novos>1?'s':'');li.appendChild(nv)}
   var x=document.createElement('button');x.className='tirar';x.setAttribute('aria-label','Apagar a busca salva '+b.q);x.textContent='✕';
   x.onclick=function(){var l2=lerB();l2.splice(i,1);gravarB(l2);minhas()};li.appendChild(x);ul.appendChild(li)})}
 window.minhasBuscas=minhas;minhas();
 if(q0)busca({semUrl:true})})();
