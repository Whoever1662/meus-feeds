/* v143: arquivo com chips por aba e a mesma busca do resto do site (le ?q= do endereco) */
(function(){var chip='',inp=document.querySelector('input.busca-arq'),cont=document.querySelector('.conta-itens'),
 lis=[].slice.call(document.querySelectorAll('.arq li'));
 function aplicar(){var P=window.MF?MF.parse(inp?inp.value:''):{vazio:true},n=0;
  lis.forEach(function(li){var ok=(!chip||li.dataset.a==chip)&&(P.vazio||MF.casa(li,P)>0);li.style.display=ok?'':'none';if(ok)n++});
  document.querySelectorAll('.arq-mes').forEach(function(b){b.style.display=b.querySelector('li:not([style*=none])')?'':'none'});
  if(cont)cont.textContent=(P.vazio&&!chip)?'':(n+' de '+lis.length+' itens')}
 document.querySelectorAll('.chip[data-a]').forEach(function(c){c.onclick=function(){chip=c.dataset.a;
  document.querySelectorAll('.chip[data-a]').forEach(function(x){x.classList.toggle('ativo',x==c)});aplicar()}});
 if(inp){var q=new URLSearchParams(location.search).get('q');if(q)inp.value=q;var t;
  inp.addEventListener('input',function(){clearTimeout(t);t=setTimeout(aplicar,120)});if(q)aplicar()}})();
