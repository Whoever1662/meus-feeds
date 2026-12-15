/* v142: botao "×" para limpar cada caixa de busca (o navegador nem sempre mostra o seu). */
(function(){document.querySelectorAll('input[type=search]').forEach(function(inp){
 if(inp.parentNode.classList&&inp.parentNode.classList.contains('campo-busca'))return;
 var w=document.createElement('span');w.className='campo-busca';inp.parentNode.insertBefore(w,inp);w.appendChild(inp);
 var b=document.createElement('button');b.type='button';b.className='limpar-campo';b.textContent='×';
 b.setAttribute('aria-label','Limpar a busca');b.title='Limpar';w.appendChild(b);
 function ver(){b.hidden=!inp.value}
 ver();inp.addEventListener('input',ver);
 b.addEventListener('mousedown',function(e){e.preventDefault()});   /* nao tira o foco da caixa */
 b.addEventListener('click',function(){inp.value='';inp.dispatchEvent(new Event('input',{bubbles:true}));ver();inp.focus()});
});})();
