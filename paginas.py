"""Paginas do site (GitHub Pages).

Recebe os itens ja pontuados (estrelas) e os resumos guardados, e gera:
  docs/index.html        abas Fisica, Farmacia, Editais, Pos-docs, Artigos e Feeds
  docs/calendario.html   prazos, provas e resultados em calendario mensal
  docs/calendario.ics    os mesmos eventos, para assinar no Google Agenda
  docs/e/<guid>.html     ficha de cada item: datas, temas, links de inscricao...
Nao baixa nada: so formata o que o gerar_feeds.py ja juntou.
"""
import datetime
import html
import re
from urllib.parse import quote, urlsplit

import resumir

FUSO = datetime.timezone(datetime.timedelta(hours=-3))
ABAS = [("hoje", "Hoje"), ("acompanhando", "Acompanhando"), ("concursos", "Física"), ("farmacia", "Farmácia"),
        ("oportunidades", "Oportunidades"), ("artigos", "Artigos"), ("feeds", "Feeds")]
SECOES = ("acompanhando", "concursos", "farmacia", "oportunidades")     # abas com itens (e secoes do Hoje)
INTRO = {
    "acompanhando": "Documentos dos concursos que você está acompanhando, do mais importante ao menos. "
                    "Para acompanhar outro, acrescente uma linha em <b>Concursos que acompanho</b> no feeds.yml.",
    "concursos": "Concursos de Física (federais e do Nordeste) e concursos docentes em geral.",
    "farmacia": "Concursos e vagas para Farmácia, mais as seleções da FADE na área de saúde.",
    "oportunidades": "Pós-docs, editais e bolsas (CAPES, CNPq, Oportunidades Docentes), FADE e ICTi Itaú, "
                     "e trabalhos extras pagos.",
}
DATAS = ["Inscrições", "Isenção da taxa", "Data da prova", "Resultado final"]
EVENTOS = {"Inscrições": ("Fim das inscrições", "insc"), "Isenção da taxa": ("Fim do pedido de isenção", "isen"),
           "Data da prova": ("Prova", "prova"), "Resultado final": ("Resultado final", "res")}
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
         "outubro", "novembro", "dezembro"]

CSS = """
:root{--bg:#f6f5f1;--sup:#fff;--tinta:#1b1e27;--sub:#6a6f7d;--borda:#e6e3dc;--acento:#3451c6;
--acento2:#edf0fc;--ouro:#e3a008;--verm:#c62828;--verm2:#fdeeee;--verde:#1f7a44;--verde2:#e8f6ee;
--novo:#0b8f73;--novo2:#e5f7f2;--s5:#d99a00;--s5bg:#fff4d6;--s4:#f0b93a;--s4bg:#fffaeb;--s3:#8fa7e6;--s2:#cfd3dc;--cinza2:#f0efeb;--azul2:#e9f1fd;--azul:#1f5fbf}
@media (prefers-color-scheme:dark){:root{--bg:#121419;--sup:#1b1e26;--tinta:#e8e9ee;--sub:#9aa0ae;
--borda:#2b2f3a;--acento:#8ea4ff;--acento2:#23293d;--verm:#ff8a80;--verm2:#3a2224;--verde:#7bd89c;
--verde2:#1d3226;--novo:#5fd6b8;--novo2:#173229;--s5:#ffc53d;--s5bg:#3a2f12;--s4:#d9a43a;--s4bg:#2a2414;--s3:#6f86c9;--s2:#3a404d;--cinza2:#242833;--azul2:#1e2a40;--azul:#8fb6ff}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--tinta);
font:15.5px/1.55 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;-webkit-font-smoothing:antialiased}
a{color:var(--acento);text-decoration:none}a:hover{text-decoration:underline}
.serif{font-family:"Iowan Old Style","Palatino Linotype",Palatino,Georgia,serif}
header.topo{background:radial-gradient(1200px 300px at 85% -40%,rgba(255,205,80,.35),transparent 60%),
linear-gradient(120deg,#16215a 0%,#2d47b5 55%,#127c86 100%);color:#fff}
.topo-in{max-width:1040px;margin:auto;padding:20px 18px 16px;display:flex;flex-wrap:wrap;align-items:center;gap:10px 18px}
.marca{display:flex;align-items:center;gap:12px;color:#fff}.marca:hover{text-decoration:none}
.logo{width:42px;height:42px;border-radius:12px;display:grid;place-items:center;font-size:1.35rem;
background:linear-gradient(145deg,#ffd76a,#e8a400);color:#3b2a00;box-shadow:0 4px 14px rgba(0,0,0,.25)}
.marca b{display:block;font-size:1.45rem;letter-spacing:-.01em;line-height:1.1}
.marca small{display:block;font-size:.82rem;opacity:.8;font-family:ui-sans-serif,system-ui,sans-serif}
.quando{margin-left:auto;text-align:right;font-size:.82rem;line-height:1.35;opacity:.92}
.quando b{font-size:.9rem}.pulso{display:inline-block;width:8px;height:8px;border-radius:50%;background:#5df2c2;
margin-right:6px;box-shadow:0 0 0 0 rgba(93,242,194,.7);animation:pulso 2.4s infinite}
@keyframes pulso{70%{box-shadow:0 0 0 8px rgba(93,242,194,0)}100%{box-shadow:0 0 0 0 rgba(93,242,194,0)}}
nav.abas-faixa{position:sticky;top:0;z-index:5;background:#16215a;background:linear-gradient(120deg,#16215a,#2d47b5 55%,#127c86);
box-shadow:0 4px 14px rgba(10,20,60,.18)}
nav.abas-faixa .abas{max-width:1040px;margin:auto;padding:8px 12px;display:flex;gap:6px;overflow-x:auto;scrollbar-width:none}
nav.abas-faixa a{padding:7px 13px;border-radius:999px;color:rgba(255,255,255,.82);font-weight:600;font-size:.9rem;
white-space:nowrap;transition:background .15s}
nav.abas-faixa a:hover{background:rgba(255,255,255,.12);color:#fff;text-decoration:none}
nav.abas-faixa a.ativa{background:#fff;color:#16215a}
nav.abas-faixa .n{display:inline-block;min-width:20px;margin-left:6px;padding:0 6px;border-radius:999px;font-size:.72rem;
text-align:center;background:rgba(255,255,255,.18);color:#fff;font-weight:700;line-height:18px}
nav.abas-faixa .n:empty{display:none}
nav.abas-faixa a.ativa .n{background:#16215a;color:#fff}
@media (max-width:760px){.topo-in{padding:14px 12px 12px}.quando{margin-left:0;text-align:left;width:100%}
.marca b{font-size:1.25rem}.logo{width:36px;height:36px}}
main{max-width:1040px;margin:auto;padding:20px 18px 48px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-bottom:20px}
.stat{background:var(--sup);border:1px solid var(--borda);border-radius:14px;padding:12px 14px}
.stat b{display:block;font-size:1.5rem;line-height:1.1}.stat span{color:var(--sub);font-size:.82rem}
.stat.novo b{color:var(--novo)}.stat.urg b{color:var(--verm)}
.painel{display:none}.painel.ativo{display:block}
.ferramentas{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:0 0 14px}
.chip{border:1px solid var(--borda);background:var(--sup);color:var(--tinta);border-radius:999px;
padding:5px 12px;font:inherit;font-size:.84rem;cursor:pointer}
.chip .n{color:var(--sub);margin-left:3px}
.chip.zerado{opacity:.55}.chip.ativo{background:var(--tinta);border-color:var(--tinta);color:var(--sup)}.chip.ativo .n{color:var(--sup);opacity:.7}
.ferramentas input,.ferramentas select{font:inherit;font-size:.88rem;padding:7px 11px;border-radius:10px;
border:1px solid var(--borda);background:var(--sup);color:var(--tinta)}
.ferramentas input{flex:1;min-width:180px}
.card{background:var(--sup);border:1px solid var(--borda);border-radius:14px;padding:14px 18px;margin-bottom:10px;
transition:border-color .15s,box-shadow .15s;position:relative}
.card:hover{border-color:#c9cfe8;box-shadow:0 4px 18px rgba(30,40,80,.07)}
.card.novo h3 a::before{content:'';display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--novo);margin-right:7px;vertical-align:2px}.card.s5{border-left:6px solid var(--s5);background:linear-gradient(90deg,var(--s5bg),var(--sup) 60%);box-shadow:0 0 0 1px var(--s5),0 6px 22px rgba(217,154,0,.18)}.card.s4{border-left:5px solid var(--s4);background:linear-gradient(90deg,var(--s4bg),var(--sup) 45%)}.card.s3{border-left:4px solid var(--s3)}.card.s2{border-left:4px solid var(--s2)}.card.s1{border-left:4px solid transparent}.card.s1 h3 a{color:var(--sub)}.destaque{background:var(--s5);color:#fff;border-radius:5px;padding:1px 7px;font-weight:700;font-size:.7rem;letter-spacing:.04em}.card.s5 .estrelas{font-size:1.05rem}
.linha1{display:flex;align-items:center;gap:10px;font-size:.8rem;color:var(--sub)}
.estrelas{color:var(--ouro);letter-spacing:1.5px;font-size:.95rem}
.selo-novo{background:var(--novo);color:#fff;border-radius:5px;padding:1px 7px;font-weight:700;font-size:.7rem;letter-spacing:.04em}
.card h3{margin:5px 0 7px;font-size:1.02rem;line-height:1.38;font-weight:600}
.card h3 a{color:var(--tinta)}
.meta{display:flex;gap:6px;flex-wrap:wrap;font-size:.8rem;align-items:center}
.tag{background:var(--cinza2);color:var(--sub);border-radius:6px;padding:2px 8px}
.prazo{border-radius:6px;padding:2px 8px;font-weight:600}
.prazo.ok{background:var(--verde2);color:var(--verde)}
.prazo.urgente{background:var(--verm2);color:var(--verm)}
.prazo.nd{background:var(--cinza2);color:var(--sub);font-weight:400}
.card.lido{opacity:.55;background:var(--sup)}.card.lido:hover{opacity:.9}.card.lido h3{font-weight:500}.card.lido{box-shadow:none}.card.lido.s5,.card.lido.s4{background:var(--sup)}.marca-lido{position:absolute;top:10px;right:12px;border:1px solid var(--borda);background:var(--sup);color:var(--sub);border-radius:8px;font:inherit;font-size:.75rem;padding:2px 8px;cursor:pointer}.marca-lido:hover{color:var(--tinta);border-color:var(--sub)}.selo-lido{color:var(--sub);font-size:.72rem}.acao{border:0;background:none;color:var(--acento);font:inherit;font-size:.84rem;cursor:pointer;padding:5px 6px}.hoje-topo h1{font-size:1.7rem;margin:4px 0 2px;letter-spacing:-.01em}.hoje-topo p{color:var(--sub);margin:0 0 16px}.bloco{margin:22px 0 8px}.bloco-topo{display:flex;align-items:baseline;gap:10px;margin-bottom:8px}.bloco-topo h2{font-size:1.05rem;margin:0}.bloco-topo .qtd{color:var(--novo);font-weight:700;font-size:.85rem}.bloco-topo a{margin-left:auto;font-size:.85rem}.linhas{background:var(--sup);border:1px solid var(--borda);border-radius:14px;padding:4px 16px}.linha{display:flex;gap:10px;align-items:baseline;padding:9px 0;border-bottom:1px solid var(--borda);font-size:.92rem}.linha:last-child{border-bottom:0}.linha .quando2{color:var(--sub);font-size:.8rem;min-width:84px}.linha a{color:var(--tinta);flex:1}.linha .prazo,.linha .tag{font-size:.75rem}.nada{color:var(--sub);background:var(--sup);border:1px dashed var(--borda);border-radius:14px;padding:14px 16px;font-size:.9rem}.lista-compacta{background:var(--sup);border:1px solid var(--borda);border-radius:14px;overflow:hidden}.card.compacto{display:flex;align-items:center;gap:12px;border:0;border-bottom:1px solid var(--borda);border-radius:0;margin:0;padding:10px 14px}.card.compacto:last-child{border-bottom:0}.card.compacto:hover{box-shadow:none;background:var(--bg)}.card.compacto.s5{border-left:6px solid var(--s5);background:var(--s5bg);box-shadow:none}.card.compacto.s4{border-left:5px solid var(--s4);background:var(--s4bg)}.card.compacto.s3{border-left:4px solid var(--s3)}.card.compacto.s2{border-left:4px solid var(--s2)}.card.compacto.s1{border-left:4px solid transparent}.card.compacto .estrelas{font-size:.8rem;letter-spacing:0;white-space:nowrap}.card.compacto h3{margin:0;flex:1;font-size:.93rem;font-weight:600;min-width:0}.card.compacto .meta{flex-wrap:nowrap}.card.compacto .marca-lido{position:static;white-space:nowrap}@media (max-width:760px){.card.compacto{flex-wrap:wrap;gap:4px 10px}.card.compacto h3{flex-basis:100%;order:2}.card.compacto .meta{order:3;flex-wrap:wrap}.card.compacto .marca-lido{order:1;margin-left:auto}}.motivos{font-size:.78rem;color:var(--sub);margin-top:7px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.vazio{color:var(--sub);padding:30px;text-align:center;background:var(--sup);border:1px dashed var(--borda);border-radius:14px}
.chave-s{display:inline-block;width:14px;height:10px;border-radius:2px;margin:0 3px 0 8px;vertical-align:0}
.intro{color:var(--sub);font-size:.9rem;margin:0 0 12px}.legenda{color:var(--sub);font-size:.8rem;margin-top:24px;text-align:center}
.secao{background:var(--sup);border:1px solid var(--borda);border-radius:14px;padding:16px 20px;margin-bottom:14px}
.secao h2{font-size:.78rem;text-transform:uppercase;letter-spacing:.08em;color:var(--sub);margin:0 0 12px;font-weight:700}
.secao ul{margin:0;padding-left:20px}
table.datas{width:100%;border-collapse:collapse}
table.datas td{padding:9px 4px;border-bottom:1px solid var(--borda);vertical-align:top}
table.datas tr:last-child td{border-bottom:0}
table.datas td:first-child{color:var(--sub);width:36%}
dl{margin:0;display:grid;grid-template-columns:minmax(120px,28%) 1fr;gap:9px 16px}
dt{color:var(--sub)}dd{margin:0}
.botao{display:block;text-align:center;background:var(--acento);color:#fff!important;border-radius:10px;
padding:9px 14px;font-weight:600;font-size:.9rem;margin-top:8px}
.botao:hover{text-decoration:none;filter:brightness(1.08)}
.botao.sec{background:transparent;color:var(--acento)!important;border:1px solid var(--acento)}
.ficha-topo{padding:6px 0 18px}
.ficha-topo h1{font-size:1.55rem;line-height:1.25;margin:6px 0 8px;letter-spacing:-.01em}
.voltar{font-size:.88rem}
.grade{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:14px;align-items:start}.grade>*{min-width:0}main{overflow-wrap:anywhere}@media (max-width:900px){.grade{grid-template-columns:minmax(0,1fr)}.lateral{position:static}}
.lateral{position:sticky;top:70px}
.grande{font-size:1.05rem}
.temas li{margin:4px 0}
/* calendario */
.mes{background:var(--sup);border:1px solid var(--borda);border-radius:14px;padding:14px;margin-bottom:18px}
.mes h2{margin:2px 4px 12px;font-size:1.25rem}
.cal{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:4px}
.cal .sem{font-size:.72rem;color:var(--sub);text-align:center;padding:2px 0;font-weight:600}
.cal .dia{min-width:0;min-height:92px;border:1px solid var(--borda);border-radius:8px;padding:4px;font-size:.72rem;background:var(--bg)}
.cal .dia.fora{opacity:.35}.cal .dia.hoje{outline:2px solid var(--acento);outline-offset:-1px}
.cal .dia.passou .ev{opacity:.5}
.cal .num{font-weight:700;color:var(--sub);font-size:.75rem}
.ev{display:block;border-radius:4px;padding:1px 4px;margin-top:3px;line-height:1.25;color:var(--tinta);
overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ev.s5{font-weight:700;box-shadow:inset 3px 0 0 var(--s5)}.ev.s4{box-shadow:inset 3px 0 0 var(--s4)}.ev:hover{text-decoration:none;filter:brightness(.96)}
.ev.insc{background:var(--verm2)}.ev.prova{background:var(--azul2)}.ev.res{background:var(--verde2)}.ev.isen{background:var(--cinza2)}
.cal-lista{background:var(--sup);border:1px solid var(--borda);border-radius:14px;overflow:hidden}
.cal-mes{padding:14px 18px 8px;font-size:1.15rem;font-weight:700;border-bottom:1px solid var(--borda);background:var(--bg)}
.cal-dia{display:grid;grid-template-columns:92px minmax(0,1fr);gap:12px;padding:10px 18px;border-bottom:1px solid var(--borda)}
.cal-dia:last-child{border-bottom:0}
.cal-dia.vazio-dia{padding:3px 18px;color:var(--sub);font-size:.8rem}.cal-dia.vazio-dia .cal-data b{font-weight:500}
.cal-dia.fds{background:color-mix(in srgb,var(--bg) 55%,var(--sup))}
.cal-dia.hoje{box-shadow:inset 4px 0 0 var(--acento)}.cal-dia.hoje .cal-data{color:var(--acento)}
.cal-data{display:flex;flex-direction:column;line-height:1.2}.cal-data span{font-size:.75rem;color:var(--sub)}
.cal-dia.vazio-dia .cal-data{flex-direction:row;gap:6px;align-items:baseline}
.cal-evs{display:flex;flex-direction:column;gap:5px;min-width:0}
.cal-evs .ev{display:flex;gap:8px;align-items:baseline;white-space:normal;padding:6px 10px;margin:0;font-size:.9rem;border-radius:8px}
.ev-tipo{font-weight:700;font-size:.75rem;text-transform:uppercase;letter-spacing:.03em;white-space:nowrap;min-width:120px}
.cal-evs .estrelas{font-size:.75rem;letter-spacing:0;white-space:nowrap}.ev-tit{min-width:0}
@media (max-width:760px){.cal-dia{grid-template-columns:64px minmax(0,1fr);padding:9px 12px}
.cal-evs .ev{flex-wrap:wrap;gap:2px 8px}.ev-tipo{min-width:0}.ev-tit{flex-basis:100%}}
.chave{display:inline-block;width:12px;height:12px;border-radius:3px;margin:0 5px 0 12px;vertical-align:-2px;border:1px solid var(--borda)}
.lista-cal{display:none}
.lista-cal h3{font-size:.9rem;margin:16px 0 6px;color:var(--sub)}
.lista-cal .ev{white-space:normal;padding:6px 8px;font-size:.88rem;margin-top:5px}
.toast{position:fixed;left:50%;bottom:18px;transform:translateX(-50%) translateY(120px);background:var(--tinta);
color:var(--sup);border-radius:12px;padding:10px 14px;font-size:.88rem;display:flex;gap:12px;align-items:center;
box-shadow:0 8px 30px rgba(0,0,0,.25);transition:transform .25s;z-index:20;max-width:calc(100vw - 24px)}
.toast.mostra{transform:translateX(-50%) translateY(0)}
.toast button{background:none;border:0;color:var(--ouro);font:inherit;font-weight:700;cursor:pointer;padding:0}
.auto-lido{display:flex;align-items:center;gap:6px;color:var(--sub);font-size:.84rem;margin:0 0 4px}
.bloco-topo .marcar-secao{margin-left:0;font-size:.8rem;color:var(--sub);background:none;border:0;cursor:pointer;font:inherit;padding:0}
.bloco-topo .marcar-secao:hover{color:var(--acento)}
.bloco.tudo-lido .lista-compacta,.bloco.tudo-lido .lista{display:none}
.bloco.tudo-lido.aberto .lista-compacta,.bloco.tudo-lido.aberto .lista{display:block}
.tudo-lido-aviso{display:none;color:var(--sub);font-size:.88rem;background:var(--sup);border:1px dashed var(--borda);
border-radius:12px;padding:10px 14px}
.bloco.tudo-lido .tudo-lido-aviso{display:block}.bloco.tudo-lido.aberto .tudo-lido-aviso{display:none}
.meta .prazo,.linha .prazo{white-space:nowrap}
@media (max-width:760px){.meta .prazo,.linha .prazo{white-space:normal}
.bloco-topo{flex-wrap:wrap}.bloco-topo a{margin-left:auto}
.linha{flex-wrap:wrap;gap:2px 8px}.linha a{flex-basis:100%;order:2}.linha .estrelas,.linha .quando2{order:1}
.linha .prazo,.linha .tag{order:3;white-space:normal}
.ferramentas select{flex:1}.ferramentas .acao{width:100%;text-align:left;padding-left:2px}
.card{padding:12px 14px}.card h3{font-size:.98rem;padding-right:0}
.card .marca-lido{position:static;float:right;margin:-2px 0 4px 8px}
.ficha-topo h1{font-size:1.3rem}table.datas td:first-child{width:40%}
.hoje-topo h1{font-size:1.4rem}main{padding:16px 12px 70px}
.cal .dia{min-height:60px}}
@media (max-width:760px){.stats{grid-template-columns:repeat(4,1fr);gap:6px}.stat{padding:8px}.stat b{font-size:1.15rem}.stat span{font-size:.7rem;line-height:1.2;display:block}
.cal-grade{display:none}.lista-cal{display:block}dl{grid-template-columns:1fr;gap:2px}
dt{font-weight:600;color:var(--tinta);margin-top:8px}}
"""

JS_LIDOS = """
var LIDOS={};try{LIDOS=JSON.parse(localStorage.getItem('lidos')||'{}')}catch(e){}
function salvarLidos(){try{var k=Object.keys(LIDOS);if(k.length>3000){k.sort(function(a,b){return LIDOS[a]-LIDOS[b]});
 k.slice(0,k.length-3000).forEach(function(x){delete LIDOS[x]})}localStorage.setItem('lidos',JSON.stringify(LIDOS))}catch(e){}}
function marcar(id,lido){if(lido)LIDOS[id]=Date.now();else delete LIDOS[id];salvarLidos()}
"""

JS_DIAS = """
function dias(ts){var a=new Date(ts*1000),h=new Date();a.setHours(0,0,0,0);h.setHours(0,0,0,0);return Math.round((a-h)/864e5)}
document.querySelectorAll('.prazo[data-fim]').forEach(function(el){
 var d=dias(+el.dataset.fim),txt=el.dataset.txt;
 if(d<0){el.textContent=txt+' · '+(el.dataset.passou||'encerrado');el.className='prazo nd'}
 else{el.textContent=txt+(d==0?' · termina hoje':d==1?' · falta 1 dia':' · faltam '+d+' dias');
 el.className='prazo '+(d<=7?'urgente':'ok')}});
document.querySelectorAll('.card[data-ord]').forEach(function(c){
 if(+c.dataset.ord&&dias(+c.dataset.ord)<0)c.remove()});
"""

JS_INDEX = """
function pintar(c){var l=!!LIDOS[c.dataset.id];c.classList.toggle('lido',l);
 var b=c.querySelector('.marca-lido');if(b)b.textContent=l?'✓ lido · desfazer':'marcar como lido'}
function contar(){document.querySelectorAll('.painel').forEach(function(p){
 var aba=p.id.slice(2),n=p.querySelectorAll('.card:not(.lido)').length,
 a=document.querySelector('nav .abas a[data-aba="'+aba+'"] .n');
 if(a)a.textContent=n||'';
 p.querySelectorAll('.chip[data-et]').forEach(function(ch){var et=ch.dataset.et,sp=ch.querySelector('.n');if(!et||!sp)return;
  var sel=et=='naolido'?'.card:not(.lido)':et=='novo'?'.card.novo:not(.lido)':'.card:not(.lido)';
  var k=0;p.querySelectorAll(sel).forEach(function(c){if(et=='naolido'||et=='novo'||c.dataset.et==et)k++});
  sp.textContent=k;ch.classList.toggle('zerado',k==0)})})}
function repintar(id){document.querySelectorAll('.card[data-id]').forEach(function(x){if(x.dataset.id==id)pintar(x)})}
document.querySelectorAll('.card[data-id]').forEach(function(c){pintar(c);
 var b=c.querySelector('.marca-lido');if(b)b.onclick=function(ev){ev.preventDefault();marcar(c.dataset.id,!LIDOS[c.dataset.id]);repintar(c.dataset.id);contar();if(window.secoes)secoes()};
 c.querySelectorAll('h3 a').forEach(function(a){a.addEventListener('click',function(){marcar(c.dataset.id,true);repintar(c.dataset.id);contar()})})});
contar();
// --- aviso com "desfazer"
var aviso=document.createElement('div');aviso.className='toast';document.body.appendChild(aviso);
var ultimos=[],tAviso;
function avisar(ids,txt){ultimos=ultimos.concat(ids);clearTimeout(tAviso);
 aviso.innerHTML='<span>'+ultimos.length+' '+txt+'</span><button data-a=desfazer>desfazer</button>'+
  (txt.indexOf('rolar')>=0?'<button data-a=desligar>desligar</button>':'');
 aviso.classList.add('mostra');
 aviso.querySelector('[data-a=desfazer]').onclick=function(){ultimos.forEach(function(id){marcar(id,false);repintar(id)});
  ultimos=[];aviso.classList.remove('mostra');contar();secoes()};
 var d=aviso.querySelector('[data-a=desligar]');if(d)d.onclick=function(){autoLido(false);aviso.classList.remove('mostra')};
 tAviso=setTimeout(function(){aviso.classList.remove('mostra');ultimos=[]},7000)}
// --- marcar como lido ao rolar: o item ficou 3/4 visivel por 1,2 s e saiu por cima da tela
var AUTO=true;try{AUTO=localStorage.getItem('autolido')!=='0'}catch(e){}
function autoLido(v){AUTO=v;try{localStorage.setItem('autolido',v?'1':'0')}catch(e){}
 document.querySelectorAll('.chave-auto').forEach(function(x){x.checked=v})}
document.querySelectorAll('.chave-auto').forEach(function(x){x.checked=AUTO;x.onchange=function(){autoLido(x.checked)}});
var visto=new Map();
if('IntersectionObserver' in window){
 var obs=new IntersectionObserver(function(ents){ents.forEach(function(en){var c=en.target;
  if(en.intersectionRatio>=0.75){if(!visto.has(c))visto.set(c,Date.now());return}
  if(!visto.has(c))return;var t=visto.get(c);visto.delete(c);
  if(AUTO&&en.boundingClientRect.top<0&&Date.now()-t>1200&&!LIDOS[c.dataset.id]&&c.offsetParent){
   marcar(c.dataset.id,true);repintar(c.dataset.id);contar();secoes();avisar([c.dataset.id],'marcado(s) como lido ao rolar')}})},
  {threshold:[0,0.75]});
 document.querySelectorAll('.card[data-id]').forEach(function(c){obs.observe(c)})}
// os ultimos itens da pagina nunca saem por cima da tela: ao chegar ao fim e ficar 1,5 s,
// marca os que estao visiveis ha mais de 1,2 s
function noFim(){return innerHeight+scrollY>=document.documentElement.scrollHeight-8}
var tFim;window.addEventListener('scroll',function(){clearTimeout(tFim);
 if(noFim())tFim=setTimeout(function(){if(!AUTO||!noFim())return;var ids=[];
  visto.forEach(function(t,c){if(Date.now()-t>1200&&!LIDOS[c.dataset.id]&&c.offsetParent){marcar(c.dataset.id,true);ids.push(c.dataset.id)}});
  ids.forEach(repintar);if(ids.length){contar();secoes();avisar(ids,'marcado(s) como lido ao rolar até o fim')}},1500)},{passive:true});
// --- secoes do Hoje: contagem de nao lidos, "tudo lido", marcar a secao
function secoes(){document.querySelectorAll('#p-hoje .bloco').forEach(function(b){
 var cs=b.querySelectorAll('.card'),n=b.querySelectorAll('.card:not(.lido)').length,q=b.querySelector('.qtd');
 if(!cs.length)return;if(q)q.textContent=n?(n+' não lido'+(n>1?'s':'')):'';
 b.classList.toggle('tudo-lido',n==0)})}
document.querySelectorAll('#p-hoje .bloco').forEach(function(b){
 var l=b.querySelector('.lista-compacta,.lista');if(!l)return;
 [].slice.call(l.children).filter(function(c){return c.classList.contains('lido')}).forEach(function(c){l.appendChild(c)});
 var m=b.querySelector('.marcar-secao');if(m)m.onclick=function(){var ids=[];
  b.querySelectorAll('.card:not(.lido)').forEach(function(c){marcar(c.dataset.id,true);ids.push(c.dataset.id)});
  ids.forEach(repintar);contar();secoes();if(ids.length)avisar(ids,'marcado(s) como lido')};
 var v=b.querySelector('.tudo-lido-aviso button');if(v)v.onclick=function(){b.classList.add('aberto')}});
secoes();
function abrir(id){if(!document.getElementById('p-'+id))id='hoje';window.scrollTo(0,0);
document.querySelectorAll('.painel').forEach(function(p){p.classList.toggle('ativo',p.id=='p-'+id)});
document.querySelectorAll('nav .abas a[data-aba]').forEach(function(b){b.classList.toggle('ativa',b.dataset.aba==id)})}
window.addEventListener('hashchange',function(){abrir(location.hash.slice(1))});
abrir((location.hash||'#hoje').slice(1));
document.querySelectorAll('.painel').forEach(function(p){
 var chips=p.querySelectorAll('.chip'),busca=p.querySelector('input'),ordem=p.querySelector('select'),
 lista=p.querySelector('.lista');if(!lista)return;var filtro='';
 function aplicar(){var q=(busca&&busca.value||'').toLowerCase();
  lista.querySelectorAll('.card').forEach(function(c){
   var ok=(!filtro||(filtro=='novo'?c.classList.contains('novo'):filtro=='naolido'?!c.classList.contains('lido'):c.dataset.et==filtro))&&
          (!q||c.textContent.toLowerCase().indexOf(q)>=0);
   c.style.display=ok?'':'none'});}
 chips.forEach(function(ch){ch.onclick=function(){chips.forEach(function(x){x.classList.remove('ativo')});
  ch.classList.add('ativo');filtro=ch.dataset.et;aplicar()}});
 if(busca)busca.oninput=aplicar;
 var todos=p.querySelector('.todos-lidos');if(todos)todos.onclick=function(){
  var ids=[];lista.querySelectorAll('.card').forEach(function(c){if(c.style.display!='none'&&!LIDOS[c.dataset.id]){marcar(c.dataset.id,true);ids.push(c.dataset.id)}});
  ids.forEach(repintar);contar();secoes();if(ids.length)avisar(ids,'marcado(s) como lido')};
 if(ordem)ordem.onchange=function(){var cs=[].slice.call(lista.children);
  cs.sort(function(a,b){if(ordem.value=='prazo'){return (+a.dataset.ord||9e12)-(+b.dataset.ord||9e12)}
   var est=(+b.dataset.pts)-(+a.dataset.pts)||(+a.dataset.ord||9e12)-(+b.dataset.ord||9e12);
   if(ordem.value=='pts')return est;
   return (b.classList.contains('novo')-a.classList.contains('novo'))||est});
  cs.forEach(function(c){lista.appendChild(c)})};
});
"""


def esc(texto):
    return html.escape(str(texto or ""), quote=True)


def url_segura(url):
    return url if urlsplit(url or "").scheme in ("http", "https") else ""


def data_br(ts):
    return datetime.datetime.fromtimestamp(ts, FUSO).strftime("%d/%m/%Y")


def dia_de(ts):
    return datetime.datetime.fromtimestamp(ts, FUSO).date()


def hoje():
    return datetime.datetime.now(FUSO).date()


def selo_prazo(ts, rotulo="inscrições até", passou="encerrado"):
    """Selo com o prazo; o JavaScript atualiza o "faltam N dias" ao abrir a pagina."""
    if not ts:
        return '<span class="prazo nd">prazo não identificado</span>'
    txt = f"{rotulo} {data_br(ts)}"
    dias = (dia_de(ts) - hoje()).days
    classe = "nd" if dias < 0 else "urgente" if dias <= 7 else "ok"
    fixo = (f"{txt} · {passou}" if dias < 0 else f"{txt} · termina hoje" if dias == 0
            else f"{txt} · falta 1 dia" if dias == 1 else f"{txt} · faltam {dias} dias")
    return (f'<span class="prazo {classe}" data-fim="{int(ts)}" data-txt="{esc(txt)}" '
            f'data-passou="{esc(passou)}">{esc(fixo)}</span>')


def selo_item(e):
    """Prazo do item; sem prazo, diz em quantos dias ele sai do site."""
    if e.get("fim"):
        return selo_prazo(e["fim"])
    if e.get("expira"):
        dias = max(0, (dia_de(e["expira"]) - hoje()).days)
        return (f'<span class="prazo nd" title="Sem data de inscrição conhecida: o item sai do site sozinho">'
                f'prazo não identificado · sai em {dias} dia{"s" if dias != 1 else ""}</span>')
    return ""


def estrelas(n):
    return "★" * n + "☆" * (5 - n)


HORAS_ATUALIZA = (0, 7, 11, 14, 17, 20)   # horarios da atualizacao automatica (Brasilia), aos 17 min


def proxima_atualizacao():
    agora = datetime.datetime.now(FUSO)
    hora = next((h for h in HORAS_ATUALIZA if h > agora.hour), None)
    return f"{hora}h17" if hora is not None else "0h17"


def cabecalho(raiz, ativa, contagem, atualizado):
    links = []
    for aba, nome in ABAS:
        n = contagem.get(aba)
        links.append(f"<a href='{raiz}index.html#{aba}' data-aba='{aba}'"
                     f"{' class=ativa' if aba == ativa else ''}>{nome}"
                     f"<span class='n'>{n or ''}</span></a>")
    links.insert(6, f"<a href='{raiz}calendario.html'{' class=ativa' if ativa == 'calendario' else ''}>Calendário</a>")
    return (f"<header class='topo'><div class='topo-in'>"
            f"<a class='marca' href='{raiz}index.html'><span class='logo'>★</span>"
            "<span><b class='serif'>Meus feeds</b><small>Concursos, editais, pós-docs e artigos, "
            "em ordem de afinidade</small></span></a>"
            f"<div class='quando'><span class='pulso'></span><b>Atualizado em {esc(atualizado)}</b><br>"
            f"próxima atualização às {proxima_atualizacao()}</div></div></header>"
            f"<nav class='abas-faixa'><div class='abas'>{''.join(links)}</div></nav>")


def pagina(titulo, corpo, scripts=""):
    return ("<!DOCTYPE html><html lang='pt-BR'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<meta name='color-scheme' content='light dark'>"
            f"<title>{esc(titulo)}</title><style>{CSS}</style></head><body>{corpo}"
            f"<script>{JS_LIDOS}{JS_DIAS}{scripts}</script></body></html>\n")


# ---------------------------------------------------------------- ficha

def _agenda(titulo, ts, detalhes=""):
    """Link do Google Agenda com um evento de dia inteiro."""
    dia = dia_de(ts)
    datas = f"{dia:%Y%m%d}/{dia + datetime.timedelta(days=1):%Y%m%d}"
    return ("https://calendar.google.com/calendar/render?action=TEMPLATE"
            f"&text={quote(titulo[:120])}&dates={datas}&details={quote(detalhes[:300])}")


def _nome_pdf(url):
    nome = url.rstrip("/").split("/")[-1].split("?")[0]
    if nome in ("file", "download", "@@download", "view"):
        nome = url.rstrip("/").split("/")[-3] if url.count("/") > 3 else nome
    nome = re.sub(r"\.pdf$", "", nome, flags=re.I).replace("_", " ").replace("-", " ")
    return (nome[:70] or "documento") + " (PDF)"


def ficha(e, contagem, atualizado):
    """HTML da ficha de um item."""
    reg = e.get("registro") or {}
    campos = dict(resumir.campos_do_registro(reg))
    titulo = e["titulo"]
    fim = e.get("fim")
    topo = (f"<div class='ficha-topo'><a class='voltar' href='../index.html#{e['aba']}'>← {esc(e['etiqueta'])}</a>"
            f"<h1 class='serif'>{esc(titulo)}</h1><div class='linha1'><span class='estrelas'>{estrelas(e['estrelas'])}</span>"
            f"<span>{esc(e['ranking_nome'])} {esc(e['nivel'])} · {e['pontos']} pontos</span>"
            + ("<span class='destaque'>DESTAQUE · 5 ESTRELAS</span>" if e["estrelas"] == 5 else "")
            + ("<span class='selo-novo'>NOVO</span>" if e.get("novo") else "") + "</div></div>")

    # coluna lateral: prazo, botoes, estrelas, documentos
    lado = ["<div class='secao'><h2>Prazo</h2><div class='grande'>"
            + (selo_item(e) or "<span class='prazo nd'>não identificado</span>") + "</div>"]
    if url_segura(e["link"]):
        lado.append(f"<a class='botao' href='{esc(e['link'])}'>Abrir página do edital</a>")
    for texto, url in reg.get("inscricao") or []:
        if url_segura(url):
            lado.append(f"<a class='botao' href='{esc(url)}'>Inscrição: {esc(texto)}</a>")
    if fim:
        lado.append(f"<a class='botao sec' href='{esc(_agenda('Prazo: ' + titulo, fim, e['link']))}'>"
                    "Pôr o prazo no Google Agenda</a>")
    lado.append("</div>")
    if e.get("motivos"):
        lado.append(f"<div class='secao'><h2>Por que {e['estrelas']} estrela{'s' if e['estrelas'] > 1 else ''}</h2>"
                    "<div class='meta'>" + "".join(f"<span class='tag'>{esc(m)}</span>" for m in e["motivos"])
                    + "</div></div>")
    pdfs = [html.unescape(u) for u in (reg.get("pdfs") or re.findall(r'href="([^"]+)">\[PDF', reg.get("html") or ""))]
    pdfs = [u for u in pdfs if url_segura(u)]
    if pdfs:
        lado.append("<div class='secao'><h2>Documentos</h2><ul>"
                    + "".join(f"<li><a href='{esc(u)}'>{esc(_nome_pdf(u))}</a></li>" for u in pdfs) + "</ul></div>")

    # coluna principal
    meio = []
    if not campos:
        resumo = e.get("descricao_html") or ""
        resumo = re.sub(r"^(?:\s*<p><b>[^<]*</b> \(-?\d+ pontos\).*?</p>)+", "", resumo, flags=re.S)
        meio.append("<div class='secao'><h2>Resumo</h2>"
                    + (resumo or "<p>Este item ainda não foi lido. O sistema lê aos poucos os que ficaram "
                       "sem resumo; volte depois da próxima atualização.</p>") + "</div>")
    else:
        linhas = []
        for rotulo in DATAS:
            if campos.get(rotulo):
                d = resumir.data_do_campo(reg, rotulo)
                prova = rotulo == "Data da prova"
                extra = selo_prazo(d[0], "em" if prova else "até", "já passou" if prova else "encerrado") if d else ""
                linhas.append(f"<tr><td>{esc(rotulo)}</td><td>{esc(campos[rotulo])}<br>{extra}</td></tr>")
        if linhas:
            meio.append("<div class='secao'><h2>Datas importantes</h2><table class='datas'>"
                        + "".join(linhas) + "</table></div>")
        info = []
        for rotulo, valor in campos.items():
            if rotulo in DATAS or rotulo == "Temas da prova":
                continue
            valor_html = ("<ul>" + "".join(f"<li>{esc(v)}</li>" for v in valor) + "</ul>"
                          if isinstance(valor, list) else esc(valor))
            info.append(f"<dt>{esc(rotulo)}</dt><dd>{valor_html}</dd>")
        if info:
            meio.append("<div class='secao'><h2>Sobre a vaga</h2><dl>" + "".join(info) + "</dl></div>")
        temas = campos.get("Temas da prova")
        if temas:
            lista = temas if isinstance(temas, list) else [t.strip(" .") for t in re.split(r";|\n", temas) if t.strip(" .")]
            meio.append("<div class='secao'><h2>Temas da prova</h2><ul class='temas'>"
                        + "".join(f"<li>{esc(t)}</li>" for t in lista) + "</ul></div>")
    meio.append("<p class='legenda'>Extraído automaticamente da página e dos PDFs do edital. "
                "Confira sempre no edital oficial.</p>")
    corpo = (cabecalho("../", e["aba"], contagem, atualizado) + "<main>" + topo
             + f"<div class='grade'><div>{''.join(meio)}</div><aside class='lateral'>{''.join(lado)}</aside></div></main>")
    return pagina(titulo, corpo, f"marcar({e['guid']!r},true);")


# ---------------------------------------------------------------- inicio

def _card_compacto(e):
    """Linha curta (aba Hoje): estrelas, titulo, fonte e prazo."""
    return (f"<div class='card compacto s{e['estrelas']}{' novo' if e.get('novo') else ''}' data-id='{e['guid']}'>"
            f"<span class='estrelas' title='{e['pontos']} pontos'>{estrelas(e['estrelas'])}</span>"
            f"<h3><a href='e/{e['guid']}.html'>{esc(e['titulo'])}</a></h3>"
            f"<div class='meta'><span class='tag'>{esc(e['etiqueta'])}</span>"
            + selo_item(e) + "</div>"
            "<button class='marca-lido'>marcar como lido</button></div>")


def _card(e):
    fim = e.get("fim") or 0
    return (f"<div class='card s{e['estrelas']}{' novo' if e.get('novo') else ''}' data-id='{e['guid']}' data-et='{esc(e['etiqueta'])}' "
            f"data-pts='{e['pontos']}' data-ord='{int(fim)}' data-visto='{int(e.get('visto') or 0)}'>"
            f"<div class='linha1'><span class='estrelas' title='{esc(e['ranking_nome'])} {esc(e['nivel'])}'>"
            f"{estrelas(e['estrelas'])}</span><span>{e['pontos']} pts</span>"
            + ("<span class='destaque'>DESTAQUE</span>" if e["estrelas"] == 5 else "")
            + ("<span class='selo-novo'>NOVO</span>" if e.get("novo") else "") + "</div>"
            "<button class='marca-lido'>marcar como lido</button>"
            f"<h3><a href='e/{e['guid']}.html'>{esc(e['titulo'])}</a></h3>"
            f"<div class='meta'><span class='tag'>{esc(e['etiqueta'])}</span>"
            + selo_item(e) + "</div>"
            + (f"<div class='motivos' title='{esc('; '.join(e['motivos']))}'>{esc(' · '.join(e['motivos']))}</div>"
               if e.get("motivos") else "")
            + "</div>")


def _painel_itens(aba, itens):
    if not itens:
        return (f"<section class='painel' id='p-{aba}'><p class='intro'>{INTRO.get(aba, '')}</p>"
                "<p class='vazio'>Nada aberto agora.</p></section>")
    etiquetas = []
    for e in itens:
        if e["etiqueta"] not in etiquetas:
            etiquetas.append(e["etiqueta"])
    novos = sum(1 for e in itens if e.get("novo"))
    chips = ["<button class='chip ativo' data-et=''>Todos</button>",
             f"<button class='chip' data-et='naolido'>Não lidos <span class='n'>{len(itens)}</span></button>"]
    if novos:
        chips.append(f"<button class='chip' data-et='novo'>Novos hoje <span class='n'>{novos}</span></button>")
    if len(etiquetas) > 1:
        chips += [f"<button class='chip' data-et='{esc(t)}'>{esc(t)} "
                  f"<span class='n'>{sum(1 for e in itens if e['etiqueta'] == t)}</span></button>" for t in etiquetas]
    ordem = sorted(itens, key=lambda e: (not e.get("novo"), -e["pontos"], e.get("fim") or 9e12))
    intro = f"<p class='intro'>{INTRO[aba]}</p>" if aba in INTRO else ""
    return (f"<section class='painel' id='p-{aba}'>{intro}<div class='ferramentas'>{''.join(chips)}</div>"
            "<div class='ferramentas'><input type='search' placeholder='Buscar instituição, área, cidade…'>"
            "<select><option value='novos'>Novos do dia, depois estrelas</option>"
            "<option value='pts'>Só por estrelas</option><option value='prazo'>Prazo mais próximo</option></select>"
            "<button class='acao todos-lidos'>marcar todos como lidos</button></div>"
            "<div class='lista'>" + "".join(_card(e) for e in ordem) + "</div></section>")


TUDO_LIDO = ("<div class='tudo-lido-aviso'>✓ Tudo lido nesta seção. "
             "<button class='acao' style='padding:0'>mostrar mesmo assim</button></div>")
DIAS_SEMANA = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]


def _painel_hoje(por_aba, artigos, eventos, contagem):
    """Resumo do dia: o que e novo em cada aba, artigos da noite, prazos e eventos da semana."""
    h = hoje()
    nomes = dict(ABAS)
    unicos = {e["guid"]: e for aba in SECOES for e in por_aba[aba]}.values()
    novos_total = sum(1 for e in unicos if e.get("novo"))
    partes = [f"<section class='painel' id='p-hoje'><div class='hoje-topo'>"
              f"<h1 class='serif'>{DIAS_SEMANA[h.weekday()].capitalize()}, {h.day} de {MESES[h.month - 1]}</h1>"
              f"<p>{novos_total} edita{'is' if novos_total != 1 else 'l'} novo{'s' if novos_total != 1 else ''} "
              "desde a última atualização, por seção, do mais ao menos afim</p>"
              "<label class='auto-lido'><input type='checkbox' class='chave-auto' checked> "
              "marcar como lido o que eu passar rolando a página</label></div>"]
    for aba in SECOES:
        itens = por_aba[aba]
        novos = sorted((e for e in itens if e.get("novo")), key=lambda e: (-e["pontos"], e.get("fim") or 9e12))
        ver = f"<a href='#{aba}'>ver todos ({len(itens)}) →</a>"
        if novos:
            partes.append(f"<div class='bloco'><div class='bloco-topo'><h2>{nomes[aba]}</h2>"
                          f"<span class='qtd'>{len(novos)} novo{'s' if len(novos) > 1 else ''}</span>"
                          f"<button class='marcar-secao'>marcar seção como lida</button>{ver}</div>"
                          + TUDO_LIDO + "<div class='lista-compacta'>" + "".join(_card_compacto(e) for e in novos)
                          + "</div></div>")
        else:
            partes.append(f"<div class='bloco'><div class='bloco-topo'><h2>{nomes[aba]}</h2>{ver}</div>"
                          "<div class='nada'>Nada novo hoje.</div></div>")
    # artigos da ultima noite
    if artigos and artigos[0].get("data"):
        dia = dia_de(artigos[0]["data"])
        lote = [a for a in artigos if a.get("data") and dia_de(a["data"]) == dia]
        partes.append(f"<div class='bloco'><div class='bloco-topo'><h2>Artigos do dia</h2>"
                      f"<span class='qtd'>{len(lote)}</span><button class='marcar-secao'>marcar artigos como lidos</button>"
                      "<a href='#artigos'>ver anteriores →</a></div>"
                      + TUDO_LIDO + "<div class='lista'>" + "".join(_card_artigo(a, True) for a in lote) + "</div></div>")
    # prazos da semana
    semana = sorted((e for e in unicos if e.get("fim") and 0 <= (dia_de(e["fim"]) - h).days <= 7),
                    key=lambda e: (e["fim"], -e["estrelas"]))
    if semana:
        partes.append("<div class='bloco'><div class='bloco-topo'><h2>Fecham nos próximos 7 dias</h2>"
                      f"<span class='qtd' style='color:var(--verm)'>{len(semana)}</span>"
                      "<a href='calendario.html'>calendário →</a></div><div class='linhas'>" + "".join(
                          f"<div class='linha'><span class='estrelas'>{estrelas(e['estrelas'])}</span>"
                          f"<a href='e/{e['guid']}.html'>{esc(e['titulo'])}</a>{selo_prazo(e['fim'], 'até')}</div>"
                          for e in semana) + "</div></div>")
    # provas e resultados da semana
    outros = [(d, nome, e) for d, nome, classe, e in eventos if classe in ("prova", "res") and 0 <= (d - h).days <= 7]
    if outros:
        partes.append("<div class='bloco'><div class='bloco-topo'><h2>Provas e resultados da semana</h2></div>"
                      "<div class='linhas'>" + "".join(
                          f"<div class='linha'><span class='quando2'>{d:%d/%m} · {nome}</span>"
                          f"<a href='e/{e['guid']}.html'>{esc(e['titulo'])}</a></div>" for d, nome, e in outros)
                      + "</div></div>")
    partes.append("</section>")
    contagem["hoje"] = novos_total or None
    return "".join(partes)


def _card_artigo(a, novo):
    m = re.match(r"^([★☆]{5})?\s*(.*)$", a.get("titulo", ""))
    titulo = m.group(2)
    nota = estrelas(a["_estrelas"]) if a.get("_estrelas") else (m.group(1) or "")
    quando = data_br(a["data"]) if a.get("data") else ""
    chave = "a:" + (a.get("link") or "")[-80:]
    n = a.get("_estrelas") or len((m.group(1) or "").replace("☆", ""))
    return (f"<div class='card s{n}{' novo' if novo else ''}' data-id='{esc(chave)}'><div class='linha1'>"
            f"<span class='estrelas'>{nota}</span><span>{quando}</span>"
            + ("<span class='selo-novo'>NOVO</span>" if novo else "") + "</div>"
            "<button class='marca-lido'>marcar como lido</button>"
            f"<h3><a href='{esc(url_segura(a.get('link')))}'>{esc(titulo)}</a></h3>"
            f"<div class='motivos' style='white-space:normal'>{esc((a.get('descricao') or '')[:280])}</div></div>")


def _painel_artigos(artigos):
    if not artigos:
        return "<section class='painel' id='p-artigos'><p class='vazio'>Nenhum artigo publicado ainda.</p></section>"
    ultimo_dia = dia_de(artigos[0]["data"]) if artigos[0].get("data") else None
    cards = [_card_artigo(a, bool(a.get("data") and dia_de(a["data"]) == ultimo_dia)) for a in artigos]
    return ("<section class='painel' id='p-artigos'><div class='lista'>" + "".join(cards) + "</div></section>")


def _painel_feeds(grupos, sufixo):
    """Feeds principais (um por aba) e, recolhidos, os feeds de cada fonte."""
    def lista(feeds):
        return "<ul>" + "".join(f"<li><a href='{slug}.xml{sufixo}'>{esc(nome)}</a></li>"
                                for nome, slug, _, _ in feeds) + "</ul>"
    return ("<section class='painel' id='p-feeds'><div class='secao'><h2>Leitor de RSS</h2>"
            "<p>Assine estes no CommaFeed: um feed por aba do site, com as mesmas estrelas e filtros. "
            "O OPML abaixo já traz só eles.</p>"
            "<a class='botao' style='display:inline-block' href='feeds.opml' download='meus-feeds.opml'>"
            "Baixar os feeds (OPML)</a>" + lista(grupos["principais"])
            + "<p style='margin-top:14px'>Prazos, provas e resultados na sua agenda (atualiza sozinho): "
            "<a href='calendario.ics'>calendario.ics</a> · no Google Agenda use \"Adicionar agenda > Por URL\" "
            "com o endereço desse arquivo.</p>"
            "<p class='legenda' style='text-align:left'>Atualiza 6 vezes por dia: 0h17, 7h17, 11h17, 14h17, 17h17 e 20h17 "
            "(horário de Brasília). Os artigos do dia saem à 0h17.</p></div>"
            "<details class='secao'><summary><b>Feeds por fonte</b> (avançado: as fontes que alimentam as abas)</summary>"
            + lista(grupos["por_fonte"]) + "</details></section>")


# ---------------------------------------------------------------- calendario

def eventos_de(entradas):
    """(data, tipo, classe, entrada) para cada prazo, prova e resultado conhecido."""
    eventos, vistos = [], set()
    for e in entradas:
        reg = e.get("registro") or {}
        for rotulo, (nome, classe) in EVENTOS.items():
            d = (e["fim"], True) if rotulo == "Inscrições" and e.get("fim") else resumir.data_do_campo(reg, rotulo)
            if not d:
                continue
            chave = (e["guid"], rotulo)
            if chave in vistos:
                continue
            vistos.add(chave)
            eventos.append((dia_de(d[0]), nome, classe, e))
    return sorted(eventos, key=lambda x: (x[0], -x[3]["estrelas"]))


CURTO = {"insc": "fim insc.", "isen": "isenção", "prova": "prova", "res": "resultado"}
SEMANAS_NO_CALENDARIO = 9


DIAS_NO_CALENDARIO = 60
TIPO_CAL = {"insc": "fim inscrições", "isen": "fim isenção", "prova": "prova", "res": "resultado"}
SEM_CURTO = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")


def _calendario(eventos, contagem, atualizado, base):
    """Um dia por linha, de hoje em diante (dias corridos; dias sem nada ficam finos)."""
    h = hoje()
    por_dia = {}
    for d, nome, classe, e in eventos:
        por_dia.setdefault(d, []).append((nome, classe, e))
    linhas, mes_atual = [], None
    for i in range(DIAS_NO_CALENDARIO):
        d = h + datetime.timedelta(days=i)
        if d.month != mes_atual:
            mes_atual = d.month
            linhas.append(f"<div class='cal-mes serif'>{MESES[d.month - 1].capitalize()} de {d.year}</div>")
        evs = por_dia.get(d, [])
        classes = ["cal-dia"] + (["vazio-dia"] if not evs else []) + (["fds"] if d.weekday() >= 5 else []) \
            + (["hoje"] if d == h else [])
        quando = "hoje" if d == h else "amanhã" if i == 1 else SEM_CURTO[d.weekday()]
        itens = "".join(
            f"<a class='ev {classe} s{e['estrelas']}' href='e/{e['guid']}.html'>"
            f"<span class='ev-tipo'>{TIPO_CAL[classe]}</span><span class='estrelas'>{estrelas(e['estrelas'])}</span>"
            f"<span class='ev-tit'>{esc(e['titulo'])}</span></a>" for nome, classe, e in evs)
        linhas.append(f"<div class='{' '.join(classes)}'><div class='cal-data'><b>{d.day:02d}/{d.month:02d}</b>"
                      f"<span>{quando}</span></div><div class='cal-evs'>{itens}</div></div>")
    corpo = (cabecalho("", "calendario", contagem, atualizado) + "<main><div class='cal-lista'>"
             + "".join(linhas) + "</div></main>")
    return pagina("Calendário · Meus feeds", corpo)


def _ics(eventos, base):
    def txt(s):
        return re.sub(r"([,;\\])", r"\\\1", str(s)).replace("\n", " ")
    agora = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    linhas = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//meus-feeds//calendario//PT",
              "CALSCALE:GREGORIAN", "X-WR-CALNAME:Meus feeds: prazos e provas", "X-WR-TIMEZONE:America/Recife"]
    for d, nome, classe, e in eventos:
        if d < hoje() - datetime.timedelta(days=30):
            continue
        linhas += ["BEGIN:VEVENT", f"UID:{e['guid']}-{classe}@meus-feeds", f"DTSTAMP:{agora}",
                   f"DTSTART;VALUE=DATE:{d:%Y%m%d}", f"DTEND;VALUE=DATE:{d + datetime.timedelta(days=1):%Y%m%d}",
                   f"SUMMARY:{txt(nome + ' · ' + '★' * e['estrelas'] + ' ' + e['titulo'])[:240]}",
                   f"DESCRIPTION:{txt(e['etiqueta'] + ' · ficha: ' + base + 'e/' + e['guid'] + '.html')}",
                   f"URL:{base}e/{e['guid']}.html", "END:VEVENT"]
    linhas.append("END:VCALENDAR")
    return "\r\n".join(linhas) + "\r\n"


# ---------------------------------------------------------------- tudo

def escrever_site(saida, entradas, artigos, grupos, sufixo, atualizado, base=""):
    """Grava index.html, calendario.html/.ics e as fichas; apaga fichas de itens que sairam."""
    por_aba = {aba: [e for e in entradas if e["aba"] == aba] for aba, _ in ABAS}
    contagem = {aba: len(v) for aba, v in por_aba.items() if v}
    contagem["artigos"] = len(artigos) or None

    pasta = saida / "e"
    pasta.mkdir(exist_ok=True)
    feitas = set()
    for e in entradas:
        if e["guid"] not in feitas:
            feitas.add(e["guid"])
            (pasta / f"{e['guid']}.html").write_text(ficha(e, contagem, atualizado), encoding="utf-8")
    for velho in pasta.glob("*.html"):
        if velho.stem not in feitas:
            velho.unlink()

    eventos = eventos_de(entradas)
    (saida / "calendario.html").write_text(_calendario(eventos, contagem, atualizado, base), encoding="utf-8")
    (saida / "calendario.ics").write_text(_ics(eventos, base), encoding="utf-8")

    unicos = {e["guid"]: e for e in entradas}.values()
    novos = sum(1 for e in unicos if e.get("novo"))
    semana = sum(1 for e in unicos if e.get("fim") and 0 <= (dia_de(e["fim"]) - hoje()).days <= 7)
    fortes = sum(1 for e in unicos if e["estrelas"] >= 4)
    stats = (f"<div class='stats'><div class='stat'><b>{len(unicos)}</b><span>abertos agora</span></div>"
             f"<div class='stat novo'><b>{novos}</b><span>novos hoje</span></div>"
             f"<div class='stat urg'><b>{semana}</b><span>fecham em 7 dias</span></div>"
             f"<div class='stat'><b>{fortes}</b><span>com 4 ou 5 estrelas</span></div></div>")
    hoje_html = _painel_hoje(por_aba, artigos, eventos, contagem)
    hoje_html = hoje_html.replace("</div>", "</div>" + stats, 1)       # numeros logo abaixo da data
    paineis = hoje_html + "".join(_painel_itens(aba, por_aba[aba]) for aba in SECOES)
    corpo = (cabecalho("", "hoje", contagem, atualizado) + "<main>" + paineis
             + _painel_artigos(artigos) + _painel_feeds(grupos, sufixo)
             + "<p class='legenda'><span class='chave-s' style='background:var(--s5)'></span>★★★★★ alta (destaque)"
               "<span class='chave-s' style='background:var(--s4)'></span>★★★★☆ boa"
               "<span class='chave-s' style='background:var(--s3)'></span>★★★☆☆ média"
               "<span class='chave-s' style='background:var(--s2)'></span>★★☆☆☆ baixa · ★☆☆☆☆ muito baixa. "
               "O ponto verde marca o que é novo. "
               "Itens com poucas estrelas não saem; saem só os de inscrição encerrada. "
               "Esmaecidos, os que você já abriu "
               "(fica guardado neste navegador).</p></main>")
    (saida / "index.html").write_text(pagina("Meus feeds", corpo, JS_INDEX), encoding="utf-8")
