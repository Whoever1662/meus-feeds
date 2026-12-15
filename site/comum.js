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
var ult=-1;for(var i=0;i<n;i++){var t=dt(i),mo=t.getUTCMonth(),an=String(t.getUTCFullYear()).slice(2),
r=('0'+t.getUTCDate()).slice(-2)+'/'+M[mo]+'/'+an;s+="<circle cx='"+x(i).toFixed(1)+"' cy='"+y(vs[i]).toFixed(1)+
"' r='2'><title>semana de "+r+": "+(100*vs[i]).toFixed(1)+"% ("+cs[i]+" "+(el.dataset.u||'artigo')+(cs[i]==1?'':'s')+")</title></circle>";
var m=t.getUTCFullYear()*12+mo;if(m!==ult&&(n<=26?(L>=420||mo%2===0):mo%(L<500?6:3)===0))s+="<text x='"+x(i).toFixed(1)+"' y='"+(A-8)+
"' text-anchor='middle'>"+M[mo]+'/'+an+"</text>";ult=m}
el.innerHTML="<svg viewBox='0 0 "+(L+6)+" "+A+"' role='img' aria-label='Tendência semanal do tema'>"+s+"</svg>"}
document.addEventListener('toggle',function(e){var t=e.target;if(t.open&&t.querySelectorAll)
t.querySelectorAll('.graf-tema[data-v]').forEach(desenha)},true)})();
