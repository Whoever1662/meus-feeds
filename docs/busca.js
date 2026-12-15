(function(){var inp=document.getElementById('busca');if(!inp)return;
 var res=document.getElementById('p-busca');
 var q0=new URLSearchParams(location.search).get('q');if(q0)inp.value=q0;
 if(!res)return;                     /* outras paginas: o formulario leva ao indice com ?q= */
 inp.form.onsubmit=function(e){e.preventDefault()};
 function norm(s){return (s||'').normalize('NFD').replace(/[̀-ͯ]/g,'').toLowerCase()}
 var nomes={};document.querySelectorAll('.abas a[data-aba]').forEach(function(a){nomes[a.dataset.aba]=a.childNodes[0].textContent.trim()});
 var t;function busca(){var q=norm(inp.value).trim(),box=res.querySelector('.busca-res');
  if(q.length<2){document.body.classList.remove('buscando');box.innerHTML='';return}
  var palavras=q.split(/\s+/),total=0,html=document.createDocumentFragment();
  document.querySelectorAll('main > .painel').forEach(function(p){
   var aba=p.id.replace('p-','');if(aba=='busca'||aba=='hoje'||aba=='feeds')return;
   var achados=[];p.querySelectorAll('.card').forEach(function(c){var tx=norm(c.textContent);
    if(palavras.every(function(w){return tx.indexOf(w)>=0}))achados.push(c)});
   if(!achados.length)return;total+=achados.length;
   var h=document.createElement('h3');h.className='busca-aba';h.innerHTML='<a href="#'+aba+'">'+(nomes[aba]||{posdocs:'Pós-docs',oportunidades:'Oportunidades',artigos:'Artigos'}[aba]||aba)+'</a> <span class="qtd">'+achados.length+'</span>';
   html.appendChild(h);var l=document.createElement('div');l.className='lista';
   achados.forEach(function(c){var k=c.cloneNode(true);k.classList.remove('oculto');l.appendChild(k)});html.appendChild(l)});
  box.innerHTML='';box.appendChild(html);
  res.querySelector('.qtd').textContent=total+(total==1?' item':' itens');
  if(!total)box.innerHTML='<p class="vazio">Nada encontrado para “'+inp.value.replace(/</g,'')+'”.</p>';
  document.body.classList.add('buscando');window.scrollTo(0,0)}
 inp.addEventListener('input',function(){clearTimeout(t);t=setTimeout(busca,150)});
 inp.addEventListener('keydown',function(e){if(e.key==='Escape'){inp.value='';busca()}});
 res.querySelector('.limpar-busca').onclick=function(){inp.value='';busca();inp.focus()};
 res.addEventListener('click',function(e){var a=e.target.closest('.busca-aba a');if(a){inp.value='';busca()}});
 if(q0)busca()})();
