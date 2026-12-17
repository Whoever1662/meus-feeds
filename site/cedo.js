/* v154: roda logo depois da barra de abas, antes do resto da pagina aparecer, para nada piscar.
   Lidos: localStorage 'lidos' = {id do item: dia em que foi lido}. Um item fica lido quando sua ficha
   (e/<id>.html) e aberta ou quando se clica num link do cartao dele (titulo, Abrir...). Some depois de 150 dias.
   - Os contadores das abas (o numero e o +N de novidades) contam so o que nao foi lido.
   - Botao "Marcar tudo como lido" logo abaixo da barra de abas, so quando ha algo nao lido; depois do clique vira "Desfazer".
   - Lista compacta e itens ocultados ja chegam certos, sem trocar depois que a pagina aparece.
   Sem JavaScript, os numeros sao os do dia. */
(function(){
 var H=document.documentElement,L={},dia=Math.floor(Date.now()/864e5),O={},modo='';
 try{L=JSON.parse(localStorage.getItem('lidos')||'{}')||{}}catch(e){L={}}
 try{O=JSON.parse(localStorage.getItem('ocultos')||'{}')||{}}catch(e){O={}}
 try{modo=localStorage.getItem('modo')||''}catch(e){}
 function salvar(){for(var k in L)if(dia-L[k]>150)delete L[k];
  try{localStorage.setItem('lidos',JSON.stringify(L))}catch(e){}}
 function ok(i){return /^[\w-]+$/.test(i)}
 function estilo(id,css){var s=document.getElementById(id);
  if(!s){s=document.createElement('style');s.id=id;document.head.appendChild(s)}s.textContent=css}
 function contar(){
  var total=0;
  document.querySelectorAll('nav.abas-faixa a[data-ids]').forEach(function(a){
   var ids=a.getAttribute('data-ids').split(' '),nv=(a.getAttribute('data-novos')||'').split(' '),n=0,k=0,i;
   for(i=0;i<ids.length;i++)if(ids[i]&&!L[ids[i]])n++;
   for(i=0;i<nv.length;i++)if(nv[i]&&!L[nv[i]])k++;
   var sn=a.querySelector('.n:not(.nv)'),sv=a.querySelector('.n.nv');
   if(sn)sn.textContent=n||'';
   if(k){if(!sv){sv=document.createElement('span');sv.className='n nv';a.appendChild(sv)}sv.textContent='+'+k}
   else if(sv)sv.parentNode.removeChild(sv);
   total+=n});
  barra(total);
 }
 /* botao Marcar tudo como lido: marca todos os itens contados nas abas; Desfazer volta como estava */
 var bar=null,antes=null;
 function barra(total){
  var nav=document.querySelector('nav.abas-faixa');
  if(!nav||(!total&&!antes)){if(bar&&bar.parentNode)bar.parentNode.removeChild(bar);bar=null;return}
  if(!bar){bar=document.createElement('div');bar.className='marcar-lidos';
   var b=document.createElement('button');b.type='button';bar.appendChild(b);
   b.addEventListener('click',function(){
    if(antes){L=antes;antes=null}
    else{antes=JSON.parse(JSON.stringify(L));
     document.querySelectorAll('nav.abas-faixa a[data-ids]').forEach(function(a){
      a.getAttribute('data-ids').split(' ').forEach(function(i){if(i&&ok(i)&&!L[i])L[i]=dia})})}
    salvar();contar()})}
  if(!bar.parentNode)nav.insertAdjacentElement('afterend',bar);
  bar.firstChild.textContent=antes?'\u21b6 Desfazer':'\u2713 Marcar tudo como lido';
 }
 function ler(id){if(!id||!ok(id)||L[id])return;L[id]=dia;salvar();contar()}
 window.marcarLido=ler;
 var m=location.pathname.match(/\/e\/([\w-]+)\.html$/);
 if(m&&!L[m[1]]){L[m[1]]=dia;salvar()}
 contar();
 /* modo lista e ocultos: so nas paginas que tem o index.js (ele tira este estilo quando assume) */
 var eu=document.currentScript,oc=Object.keys(O).filter(ok),comIndex=!!(eu&&/[?&]o=1/.test(eu.src));
 if(comIndex&&modo=='lista')H.classList.add('modo-lista');
 if(oc.length&&comIndex)estilo('cedo-ocultos',oc.map(function(i){return ".card[data-id='"+i+"']"}).join(',')+'{display:none}');
 /* clique em qualquer link de um cartao marca o item como lido (o botao Seguir e o Ocultar nao) */
 document.addEventListener('click',function(e){var a=e.target.closest&&e.target.closest('a[href]');if(!a)return;
  var c=a.closest('[data-id]');if(c)ler(c.getAttribute('data-id'))},true);
 /* voltar pelo botao do navegador (pagina guardada): refaz as contas */
 window.addEventListener('pageshow',function(e){if(e.persisted){try{L=JSON.parse(localStorage.getItem('lidos')||'{}')||{}}catch(x){}contar()}});
})();
