"""Paginas do site (GitHub Pages).

Recebe os itens ja pontuados (estrelas) e os resumos guardados, e gera:
  docs/index.html        abas Fisica, Farmacia, Editais, Pos-docs, Artigos e Feeds
  docs/calendario.html   prazos, provas e resultados em calendario mensal
  docs/calendario.ics    os mesmos eventos, para assinar no Google Agenda
  docs/e/<guid>.html     ficha de cada item: datas, temas, links de inscricao...
Nao baixa nada: so formata o que o gerar_feeds.py ja juntou.
"""
import datetime
import hashlib
import html
import re
import time
from urllib.parse import quote, urlsplit

import resumir

FUSO = datetime.timezone(datetime.timedelta(hours=-3))
ABAS = [("hoje", "Hoje"), ("acompanhando", "Acompanhando"), ("concursos", "Física"), ("farmacia", "Farmácia"),
        ("oportunidades", "Oportunidades"), ("artigos", "Artigos"), ("feeds", "Feeds")]
SECOES = ("acompanhando", "concursos", "farmacia", "oportunidades")     # abas com itens (e secoes do Hoje)
INTRO = {
    "acompanhando": "Cada concurso acompanhado tem a sua própria aba, com os documentos mais recentes primeiro. "
                    "As estrelas indicam a importância de cada documento, e nada sai daqui com o tempo.",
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
--novo:#0b8f73;--novo2:#e5f7f2;--s5:#d99a00;--s5bg:#fff4d6;--s4:#f0b93a;--s4bg:#fffaeb;--s3:#8fa7e6;--s2:#cfd3dc;--cinza2:#f0efeb;--azul2:#e9f1fd;--azul:#1f5fbf}@media (prefers-color-scheme:dark){:root{--bg:#121419;--sup:#1b1e26;--tinta:#e8e9ee;--sub:#9aa0ae;
--borda:#2b2f3a;--acento:#8ea4ff;--acento2:#23293d;--verm:#ff8a80;--verm2:#3a2224;--verde:#7bd89c;
--verde2:#1d3226;--novo:#5fd6b8;--novo2:#173229;--s5:#ffc53d;--s5bg:#3a2f12;--s4:#d9a43a;--s4bg:#2a2414;--s3:#6f86c9;--s2:#3a404d;--cinza2:#242833;--azul2:#1e2a40;--azul:#8fb6ff}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--tinta);
font:15.5px/1.55 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;-webkit-font-smoothing:antialiased}
a{color:var(--acento);text-decoration:none}a:hover{text-decoration:underline}:focus-visible{outline:2px solid var(--ouro);outline-offset:2px;border-radius:6px}html{scroll-behavior:smooth}::selection{background:#ffd76a;color:#1b1e27}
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
nav.abas-faixa .abas{max-width:1100px;margin:auto;padding:8px 12px;display:flex;gap:2px;overflow-x:auto;scrollbar-width:none}
nav.abas-faixa a{padding:7px 11px;border-radius:999px;color:rgba(255,255,255,.82);font-weight:600;font-size:.87rem;
white-space:nowrap;transition:background .15s}
nav.abas-faixa a:hover{background:rgba(255,255,255,.12);color:#fff;text-decoration:none}
nav.abas-faixa a.ativa{background:#fff;color:#16215a}
nav.abas-faixa .n{display:inline-block;min-width:20px;margin-left:6px;padding:0 6px;border-radius:999px;font-size:.72rem;
text-align:center;background:rgba(255,255,255,.18);color:#fff;font-weight:700;line-height:18px}
nav.abas-faixa .n:empty{display:none}
nav.abas-faixa a.ativa .n{background:#16215a;color:#fff}nav.abas-faixa .n.nv,nav.abas-faixa a.ativa .n.nv{background:#2fd5a5;color:#073b2f;margin-left:4px}@media (max-width:760px){.topo-in{padding:14px 12px 12px}.quando{margin-left:0;text-align:left;width:100%}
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
.card.novo{box-shadow:0 0 0 2px var(--novo),0 6px 20px rgba(11,143,115,.16)}.card.novo:not(.s5):not(.s4){background:linear-gradient(90deg,var(--novo2),var(--sup) 55%)}.card.compacto.novo{box-shadow:none}.card.compacto.novo:not(.s5):not(.s4){background:var(--sup)}.grande .prazo{display:inline-block;line-height:1.4;padding:4px 10px}.selo-novo{animation:brilho 2.5s ease-in-out 3}@keyframes brilho{50%{filter:brightness(1.35)}}.card:not(.compacto) h3,.card:not(.compacto) .linha1{padding-right:34px}.ocultar{position:absolute;top:8px;right:10px;width:28px;height:28px;border-radius:50%;border:1px solid var(--borda);background:var(--sup);color:var(--sub);cursor:pointer;font-size:.85rem;line-height:1}.ocultar:hover{color:var(--verm);border-color:var(--verm)}.card.compacto .ocultar{position:static;flex:none;order:9}.card.oculto{display:none!important}.mostrar-ocultos{font-size:.82rem;color:var(--sub);margin:10px 2px}.mostrar-ocultos button{background:none;border:0;color:var(--acento);cursor:pointer;font:inherit;padding:0}.divisor{font-size:.78rem;font-weight:700;text-transform:uppercase;letter-spacing:.08em;color:var(--sub);margin:18px 2px 8px;display:flex;align-items:center;gap:10px}.divisor::after{content:'';flex:1;height:1px;background:var(--borda)}.divisor.novo-div{color:var(--novo);margin-top:4px}.card.novo h3 a::before{content:'';display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--novo);margin-right:7px;vertical-align:2px}.card.s5{border-left:6px solid var(--s5);background:linear-gradient(90deg,var(--s5bg),var(--sup) 60%);box-shadow:0 0 0 1px var(--s5),0 6px 22px rgba(217,154,0,.18)}.card.s4{border-left:5px solid var(--s4);background:linear-gradient(90deg,var(--s4bg),var(--sup) 45%)}.card.s3{border-left:4px solid var(--s3)}.card.s2{border-left:4px solid var(--s2)}.card.s1{border-left:4px solid transparent}.card.s1 h3 a{color:var(--sub)}.destaque{background:var(--s5);color:#fff;border-radius:5px;padding:1px 7px;font-weight:700;font-size:.7rem;letter-spacing:.04em}.card.s5 .estrelas{font-size:1.05rem}
.linha1{display:flex;align-items:center;gap:10px;font-size:.8rem;color:var(--sub)}
.estrelas{color:var(--ouro);letter-spacing:1.5px;font-size:.95rem}
.selo-novo{background:var(--novo);color:#fff;border-radius:5px;padding:1px 7px;font-weight:700;font-size:.7rem;letter-spacing:.04em}
.card h3{margin:5px 0 7px;font-size:1.02rem;line-height:1.38;font-weight:600}
.card h3 a{color:var(--tinta)}
.meta{display:flex;gap:6px;flex-wrap:wrap;font-size:.8rem;align-items:center}
.tag{background:var(--cinza2);color:var(--sub);border-radius:6px;padding:2px 8px}
.prazo{border-radius:6px;padding:2px 8px;font-weight:600}
.prazo.ok{background:var(--verde2);color:var(--verde)}
.salario-brl{color:#1b5e20}.docs{margin:0;padding-left:18px}.prazo.urgente{background:var(--verm2);color:var(--verm)}
.prazo.nd{background:var(--cinza2);color:var(--sub);font-weight:400}
.acao{border:0;background:none;color:var(--acento);font:inherit;font-size:.84rem;cursor:pointer;padding:5px 6px}.hoje-topo h1{font-size:1.7rem;margin:4px 0 2px;letter-spacing:-.01em}.hoje-topo p{color:var(--sub);margin:0 0 16px}.bloco{margin:22px 0 8px}.bloco-topo{display:flex;align-items:baseline;gap:10px;margin-bottom:8px}.bloco-topo h2{font-size:1.05rem;margin:0}.bloco-topo .qtd{color:var(--novo);font-weight:700;font-size:.85rem}.bloco-topo a{margin-left:auto;font-size:.85rem}.linhas{background:var(--sup);border:1px solid var(--borda);border-radius:14px;padding:4px 16px}.linha{display:flex;gap:10px;align-items:baseline;padding:9px 0;border-bottom:1px solid var(--borda);font-size:.92rem}.linha:last-child{border-bottom:0}.linha .quando2{color:var(--sub);font-size:.8rem;min-width:84px}.linha a{color:var(--tinta);flex:1}.linha .prazo,.linha .tag{font-size:.75rem}.nada{color:var(--sub);background:var(--sup);border:1px dashed var(--borda);border-radius:14px;padding:14px 16px;font-size:.9rem}.lista-compacta{background:var(--sup);border:1px solid var(--borda);border-radius:14px;overflow:hidden}.card.compacto{display:flex;align-items:center;gap:12px;border:0;border-bottom:1px solid var(--borda);border-radius:0;margin:0;padding:10px 14px}.card.compacto:last-child{border-bottom:0}.card.compacto:hover{box-shadow:none;background:var(--bg)}.card.compacto.s5{border-left:6px solid var(--s5);background:var(--s5bg);box-shadow:none}.card.compacto.s4{border-left:5px solid var(--s4);background:var(--s4bg)}.card.compacto.s3{border-left:4px solid var(--s3)}.card.compacto.s2{border-left:4px solid var(--s2)}.card.compacto.s1{border-left:4px solid transparent}.card.compacto .estrelas{font-size:.8rem;letter-spacing:0;white-space:nowrap}.card.compacto h3{margin:0;flex:1;font-size:.93rem;font-weight:600;min-width:0}.card.compacto .meta{flex-wrap:nowrap}@media (max-width:760px){.card.compacto{flex-wrap:wrap;gap:4px 10px}.card.compacto h3{flex:1 1 100%!important;order:2}.card.compacto .meta{order:3;flex-wrap:wrap}.card.compacto .ocultar{order:1;margin-left:auto}}.motivos{font-size:.78rem;color:var(--sub);margin-top:7px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.vazio{color:var(--sub);padding:30px;text-align:center;background:var(--sup);border:1px dashed var(--borda);border-radius:14px}
.chave-s{display:inline-block;width:14px;height:10px;border-radius:2px;margin:0 3px 0 8px;vertical-align:0}
.intro{color:var(--sub);font-size:.9rem;margin:0 0 12px}.rodape-site{max-width:1040px;margin:0 auto;padding:22px 18px 40px;border-top:1px solid var(--borda);display:flex;flex-wrap:wrap;gap:8px 20px;justify-content:space-between;color:var(--sub);font-size:.82rem}.rodape-site img{vertical-align:-5px;margin-right:6px;border-radius:5px}.legenda{color:var(--sub);font-size:.8rem;margin-top:24px;text-align:center}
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
.temas li{margin:4px 0}.temas-art{margin-bottom:14px}.temas-art summary{cursor:pointer;list-style:none}.temas-art summary h2{display:inline}.temas-art ol{list-style:none;margin:8px 0 0;padding:0}.temas-art li{display:grid;grid-template-columns:minmax(0,15rem) 1fr 2.2rem;gap:10px;align-items:center;margin:5px 0;font-size:.88rem}.temas-art .nome{white-space:normal;overflow-wrap:anywhere;line-height:1.3;font-weight:500}.temas-art .barra{height:8px;border-radius:4px;background:var(--cinza2);overflow:hidden}.temas-art .barra span{display:block;height:100%;background:linear-gradient(90deg,var(--s4),var(--s5))}.temas-art .n{text-align:right;color:var(--sub);font-variant-numeric:tabular-nums}.temas-art summary{display:flex;align-items:center;gap:10px}.temas-art summary .qtd{color:var(--sub);font-size:.85rem}.paginas-abas{display:flex;gap:4px;border-bottom:2px solid var(--borda);margin:4px 0 16px;overflow-x:auto}.paginas-abas .pag{border:0;background:none;font:inherit;font-weight:700;font-size:.95rem;color:var(--sub);padding:10px 16px;cursor:pointer;border-bottom:3px solid transparent;margin-bottom:-2px;white-space:nowrap;display:flex;gap:6px;align-items:center}.paginas-abas .pag .n{background:var(--cinza2);border-radius:999px;padding:1px 7px;font-size:.75rem;font-weight:600}.paginas-abas .pag.ativa{color:var(--tinta);border-bottom-color:var(--acento)}.subpagina{display:none}.subpagina.ativa{display:block}.temas-topo{display:flex;align-items:baseline;flex-wrap:wrap;gap:6px 12px}.temas-topo h2{margin:0;font-size:1.1rem;text-transform:none;letter-spacing:0;color:var(--tinta)}.temas-topo .qtd{color:var(--sub);font-size:.85rem}.temas-art .n small{display:block;font-size:.7rem;color:var(--sub)}.temas-art li{grid-template-columns:minmax(0,1fr) 4.2rem 4.2rem!important;grid-template-areas:'nome n6 n30' 'barra n6 n30';column-gap:12px!important;row-gap:4px!important;margin:0!important;padding:8px 0;border-bottom:1px solid var(--borda)}.temas-art li:last-child{border-bottom:0}.temas-art li>.nome{grid-area:nome}.temas-art li>.barra{grid-area:barra;align-self:center}.temas-art li>.n:not(.ult30){grid-area:n6;align-self:center}.temas-art li>.ult30{grid-area:n30;align-self:center}.temas-art li.cab{padding:0 0 6px}.temas-art li.cab>.n{white-space:nowrap;align-self:end}.temas-art .ult30{color:var(--tinta);font-weight:600;text-align:right}.temas-art .legenda{text-align:left}.temas-art li.cab{font-size:.7rem;text-transform:uppercase;letter-spacing:.04em;color:var(--sub);margin-bottom:2px}.temas-art li.cab .n{color:var(--sub);font-weight:600}@media (max-width:560px){.temas-art li{grid-template-columns:minmax(0,1fr) 3.6rem 3.4rem!important;column-gap:8px!important}}.temas-duas{display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:16px}@media (max-width:420px){.temas-duas{grid-template-columns:1fr}}.busca{flex:1 1 16rem;max-width:22rem;margin-left:auto}.busca input{width:100%;border:0;border-radius:999px;padding:9px 14px;font:inherit;font-size:.9rem;background:rgba(255,255,255,.16);color:#fff;outline:none;box-shadow:inset 0 0 0 1px rgba(255,255,255,.25)}.busca input::placeholder{color:rgba(255,255,255,.75)}.busca input:focus{background:#fff;color:var(--tinta)}.busca input:focus::placeholder{color:var(--sub)}#p-busca{display:none}body.buscando main>.painel{display:none!important}body.buscando #p-busca{display:block!important}.busca-topo{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap;margin:6px 0 10px}.busca-topo h2{margin:0}.busca-topo .qtd{color:var(--sub)}.busca-topo .acao{margin-left:auto}.busca-aba{margin:18px 0 8px;font-size:1rem}.busca-aba .qtd{color:var(--sub);font-weight:400;font-size:.85rem}.tabela-saude{overflow-x:auto}.tabela-saude table{width:100%;border-collapse:collapse;background:var(--sup);border-radius:14px;overflow:hidden}.tabela-saude th,.tabela-saude td{padding:10px 12px;border-bottom:1px solid var(--borda);text-align:left;vertical-align:top;font-size:.9rem}.tabela-saude th{font-size:.75rem;text-transform:uppercase;letter-spacing:.04em;color:var(--sub)}.tabela-saude td.n{text-align:right;font-variant-numeric:tabular-nums}.tabela-saude td:first-child{white-space:nowrap}.tabela-saude .bola{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:7px;background:#2e7d32}.tabela-saude tr.aviso .bola{background:#f9a825}.tabela-saude tr.erro .bola{background:#c62828}.tabela-saude tr.erro td{background:#fff5f5}.tabela-saude .erro{color:#b71c1c;font-size:.8rem;margin-top:4px;overflow-wrap:anywhere}.grafico-meses{display:flex;align-items:flex-end;gap:6px;height:120px;padding-top:6px;overflow-x:auto}.mes-barra{flex:0 0 2.6rem;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;height:100%}.mes-barra span{display:block;width:70%;min-height:3px;border-radius:4px 4px 0 0;background:linear-gradient(180deg,var(--s5),var(--s4))}.mes-barra small{font-size:.68rem;color:var(--sub);margin-top:4px;white-space:nowrap}.arq{list-style:none;margin:0;padding:0}.arq li{padding:8px 0;border-bottom:1px solid var(--borda)}.arq li:last-child{border-bottom:0}.arq .estrelas{color:var(--s5)}.arq-mes h2 .qtd{color:var(--sub);font-weight:400;font-size:.85rem}@media (max-width:560px){.busca{flex-basis:100%;max-width:none;order:3}.tabela-saude td,.tabela-saude th{padding:8px}}.preparo{display:grid;grid-template-columns:11rem 1fr;gap:14px;align-items:start;background:var(--sup);border:1px solid var(--borda);border-radius:16px;padding:14px;margin:6px 0 16px;box-shadow:0 1px 2px rgba(0,0,0,.04)}.contagem{display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;border-radius:12px;padding:14px 8px;background:linear-gradient(135deg,var(--tinta),#2b4a9a);color:#fff;min-height:7.5rem}.contagem b{font-size:2.4rem;line-height:1;font-variant-numeric:tabular-nums}.contagem span{font-size:.85rem;margin-top:4px}.contagem small{font-size:.72rem;opacity:.8;margin-top:6px}.contagem.sem{background:var(--cinza2);color:var(--tinta)}.contagem.sem code{font-size:.7rem}.preparo .legenda{text-align:left;margin:6px 0 0}.prep-lado{display:flex;flex-direction:column;gap:10px;min-width:0}.prep-lado>.acao{align-self:flex-start}.topicos summary,.provas-ant summary{cursor:pointer;font-weight:600}.topicos summary{display:flex;flex-wrap:wrap;align-items:center;gap:6px 12px}.topicos .prog{font-weight:400;color:var(--sub);font-size:.85rem}.topicos summary .barra{flex:1 1 8rem;height:8px;border-radius:4px;background:var(--cinza2);overflow:hidden;min-width:6rem}.topicos summary .barra span{display:block;height:100%;width:0;background:linear-gradient(90deg,var(--s4),var(--s5));transition:width .2s}.topicos ol{margin:8px 0 0;padding-left:0;list-style:none;columns:2 18rem;column-gap:18px}.topicos li{break-inside:avoid;margin:0 0 6px}.topicos label{display:flex;gap:8px;align-items:flex-start;cursor:pointer;font-size:.9rem;line-height:1.35}.topicos input{margin-top:3px;flex:0 0 auto}.topicos input:checked+span{color:var(--sub);text-decoration:line-through}.etapas summary{cursor:pointer;font-weight:600}.etapas ol{list-style:none;margin:8px 0 0;padding:0}.etapas li{font-size:.9rem;margin:3px 0;padding-left:20px;position:relative}.etapas li:before{content:'○';position:absolute;left:0;color:var(--sub)}.etapas li.feita{color:var(--sub)}.etapas li.feita:before{content:'✓';color:#1a7f37}.etapas li.prox{font-weight:700}.etapas li.prox:before{content:'➜';color:var(--acento)}.etapas .q{font-variant-numeric:tabular-nums;display:inline-block;min-width:2.8rem}.provas-ant ul{margin:8px 0 0;padding-left:18px}.provas-ant li{margin:4px 0;font-size:.9rem}.provas-ant .pts{display:block;font-size:.78rem}@media (max-width:560px){.preparo{grid-template-columns:1fr}.contagem{flex-direction:row;gap:8px;min-height:0;padding:10px;flex-wrap:wrap}.contagem b{font-size:1.8rem}.contagem small{flex-basis:100%;margin-top:0}}.subabas{display:flex;gap:8px;overflow-x:auto;padding:4px 2px 10px;margin:6px 0 8px;scrollbar-width:thin}.subaba{flex:0 0 auto;border:1px solid var(--borda);background:var(--sup);color:var(--tinta);border-radius:999px;padding:8px 14px;font:inherit;font-size:.9rem;font-weight:600;cursor:pointer;display:flex;align-items:center;gap:6px}.subaba .n{background:var(--cinza2);border-radius:999px;padding:1px 7px;font-size:.75rem;color:var(--sub)}.subaba .mais{background:var(--novo);color:#fff;border-radius:999px;padding:1px 7px;font-size:.72rem}.subaba.ativa{background:var(--tinta);color:var(--sup);border-color:var(--tinta)}.subaba.ativa .n{background:rgba(255,255,255,.2);color:var(--sup)}.concurso{display:none}.concurso.ativo{display:block}.concurso-topo{display:flex;align-items:baseline;flex-wrap:wrap;gap:6px 12px;margin:6px 0 12px}.concurso-topo h2{margin:0;font-size:1.2rem}.concurso-topo .qtd{color:var(--sub);font-size:.85rem}.concurso-topo .inverter{margin-left:auto}.linha-tempo{list-style:none;margin:0;padding:0 0 0 22px;position:relative}.linha-tempo:before{content:'';position:absolute;left:7px;top:6px;bottom:6px;width:2px;background:var(--borda)}.linha-tempo>li{position:relative;margin:0 0 12px}.linha-tempo>li:before{content:'';position:absolute;left:-20px;top:7px;width:10px;height:10px;border-radius:50%;background:var(--sup);border:2px solid var(--acento)}.linha-tempo>li .quando{display:block;font-size:.78rem;font-weight:700;color:var(--sub);margin:0 0 4px;font-variant-numeric:tabular-nums}.linha-tempo>li .card{margin:0}.linha-tempo>li .quando{text-align:left}.linha-tempo .meta>.tag:first-child{display:none}.linha-tempo>li:has(.card.oculto){display:none}.linha1{flex-wrap:wrap;row-gap:4px}.linha1>*{white-space:nowrap;flex:0 0 auto}@media (max-width:560px){.dia-artigos.destaque{padding:10px 8px;border-radius:14px}.dia-artigos .card{padding:12px 12px}.dia-artigos .linha1{gap:8px}}.prev-auto{background:var(--cinza2);color:var(--sub);border-radius:6px;padding:0 5px;font-size:.68rem;font-weight:700;text-transform:uppercase;margin-right:4px}.prev-contas{display:flex;flex-wrap:wrap;gap:6px;margin:4px 0 12px}.prev-conta{font-size:.78rem;font-weight:700;border-radius:999px;padding:3px 10px}.prev-grade{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px}.prev{background:var(--sup);border:1px solid var(--borda);border-left:5px solid var(--cinza2);border-radius:14px;padding:12px 14px;min-width:0}.prev h3{margin:6px 0 6px;font-size:1.02rem;line-height:1.3}.prev-topo{display:flex;justify-content:space-between;gap:8px;align-items:center;flex-wrap:wrap}.prev-sit{font-size:.72rem;font-weight:800;text-transform:uppercase;letter-spacing:.03em;border-radius:999px;padding:2px 9px}.prev-tipo{font-size:.75rem;color:var(--sub)}.prev-resumo{margin:0 0 8px;font-size:.9rem;line-height:1.4}.prev-info{display:grid;grid-template-columns:auto 1fr;gap:3px 10px;margin:0 0 8px;font-size:.85rem}.prev-info dt{color:var(--sub);font-weight:600}.prev-info dd{margin:0;overflow-wrap:anywhere}.prev-not summary{cursor:pointer;font-weight:600;font-size:.85rem}.prev-not ul{margin:6px 0 0;padding-left:16px}.prev-not li{font-size:.84rem;margin:4px 0;line-height:1.35}.prev-not .q{display:block;font-size:.74rem;color:var(--sub)}.prev-rodape{margin-top:8px;font-size:.76rem;color:var(--sub)}.prev-ed{border-left-color:#1a7f37}.prev-ed .prev-sit,.prev-conta.prev-ed{background:#e6f4ea;color:#14532d}.prev-au{border-left-color:#2b4a9a}.prev-au .prev-sit,.prev-conta.prev-au{background:#e8eefc;color:#1e3a8a}.prev-re{border-left-color:#7c3aed}.prev-re .prev-sit,.prev-conta.prev-re{background:#f1eafe;color:#5b21b6}.prev-an{border-left-color:#b7791f}.prev-an .prev-sit,.prev-conta.prev-an{background:#fff4d6;color:#7a5200}.prev-en{opacity:.6}.prev-en .prev-sit,.prev-conta.prev-en{background:var(--cinza2);color:var(--sub)}@media (max-width:420px){.prev-grade{grid-template-columns:1fr}}.prazo.abre{background:#fff4d6;color:#7a5200;border-color:#f3d48a}.cargos{font-size:.82rem;color:var(--tinta);margin-top:6px;font-weight:600}.pci-vagas{font-weight:400;color:var(--suave,#666)}.prazo-fecha{background:#c62828;color:#fff;font-weight:800;border-radius:999px;padding:3px 10px;font-size:.78rem;letter-spacing:.01em;box-shadow:0 0 0 3px rgba(198,40,40,.15)}.tag.salario{background:#e8f5e9;color:#1b5e20;border-color:#c8e6c9;font-weight:700}.selo-grupo{background:#5b3fd1;color:#fff;border-radius:999px;padding:2px 9px;font-size:.7rem;font-weight:700;letter-spacing:.02em}.autores{font-size:.84rem;color:var(--tinta);margin:-2px 0 6px;line-height:1.4}.autores .mais-aut{color:var(--sub);font-size:.78rem;white-space:nowrap}.dia-artigos{margin:18px 0}.dia-artigos .dia-topo{display:flex;align-items:baseline;gap:10px;margin:0 0 8px}.dia-artigos .dia-topo h2{margin:0;font-size:1rem;color:var(--tinta);text-transform:none;letter-spacing:0}.dia-artigos .dia-topo .qtd{color:var(--sub);font-size:.85rem}.dia-artigos.destaque{padding:14px;border-radius:16px;background:linear-gradient(135deg,rgba(255,196,0,.14),rgba(26,127,55,.08));border:2px solid var(--s5)}.dia-artigos.destaque .dia-topo h2{font-size:1.15rem;color:var(--tinta)}.dia-artigos.destaque .dia-topo h2::before{content:'★ ';color:var(--s5)}.dia-artigos:not(.destaque) .card{opacity:.82}.dia-artigos:not(.destaque) .card:hover{opacity:1}.temas-art li>.sem-art{grid-column:1/-1;min-width:0;margin-top:2px}.temas-art li.top-semana{background:linear-gradient(90deg,rgba(255,196,0,.16),rgba(255,196,0,.04) 70%);box-shadow:inset 4px 0 0 var(--s5);padding-left:12px;border-radius:6px}.temas-art .pt-lista li.pt-top{background:#fff8e1;border-radius:8px;padding:7px 8px!important;margin:2px 0}.temas-art .pt-lista li.pt-top a{font-weight:700}.temas-art .pt-bot.tem-top{background:#fff4d6;border-color:#f3d48a;color:#7a5200}.temas-art li.forte{background:linear-gradient(90deg,rgba(255,196,0,.12),transparent 55%);box-shadow:inset 3px 0 0 var(--s5);padding-left:10px}.temas-art .selo-forte{display:inline-block;margin-left:6px;font-size:.68rem;font-weight:700;color:#7a5200;background:#fff4d6;border:1px solid #f3d48a;border-radius:999px;padding:1px 7px;white-space:nowrap;vertical-align:middle}.temas-art .sem-art{margin-top:4px;font-weight:400}@media (max-width:560px){.temas-art .painel-tema{padding:10px;margin:8px 0 4px}.temas-art .pt-num{grid-template-columns:1fr 1fr;gap:6px}.temas-art .pt-num b{font-size:1.05rem}.temas-art .pt-lista a{flex-basis:100%}}.temas-art .sem-art summary{cursor:pointer;font-size:.78rem;color:var(--acento);list-style:revert;display:list-item}.temas-art .sem-art ol{margin:6px 0 4px;padding-left:0;list-style:none}.temas-art .sem-art li{display:block;padding:5px 0;border:0;font-size:.84rem;line-height:1.35;grid-template-columns:none!important}.temas-art .sem-art .estrelas{color:var(--s5);font-size:.78rem;white-space:nowrap}.temas-art .sem-art .rev{color:var(--sub);font-size:.75rem;white-space:nowrap}.temas-art .sem-art summary{list-style:none;display:inline-block}.temas-art .sem-art summary::-webkit-details-marker{display:none}.temas-art .pt-bot{display:inline-flex;align-items:center;gap:6px;font-size:.76rem;font-weight:600;color:var(--acento);background:rgba(43,74,154,.08);border:1px solid rgba(43,74,154,.18);border-radius:999px;padding:3px 10px}.temas-art .pt-bot:before{content:'▸';transition:transform .15s}.temas-art .sem-art[open] .pt-bot:before{transform:rotate(90deg)}.temas-art .painel-tema{margin:10px 0 6px;padding:14px 16px;border:1px solid var(--borda);border-radius:14px;background:linear-gradient(180deg,rgba(43,74,154,.05),transparent 60%),var(--sup);box-shadow:0 1px 3px rgba(0,0,0,.05)}.temas-art .painel-tema h4{margin:14px 0 6px;font-size:.86rem;color:var(--tinta)}.temas-art .painel-tema h4 small{font-weight:400;color:var(--sub);font-size:.74rem;margin-left:6px}.temas-art .pt-num{display:grid;grid-template-columns:repeat(auto-fit,minmax(110px,1fr));gap:8px}.temas-art .pt-num div{background:var(--sup);border:1px solid var(--borda);border-radius:10px;padding:8px 10px}.temas-art .pt-num b{display:block;font-size:1.25rem;line-height:1.1;color:var(--tinta);font-variant-numeric:tabular-nums}.temas-art .pt-num b.sobe{color:#1a7f37}.temas-art .pt-num b.desce{color:#b42318}.temas-art .pt-num span{font-size:.72rem;color:var(--sub)}.temas-art .pt-lista{list-style:none;margin:0;padding:0}.temas-art .pt-lista li{display:flex!important;flex-wrap:wrap;align-items:baseline;gap:4px 10px;padding:7px 0!important;border-bottom:1px solid var(--borda)!important;font-size:.85rem;line-height:1.35}.temas-art .pt-lista li:last-child{border-bottom:0!important}.temas-art .pt-est{color:var(--s5);font-size:.78rem;letter-spacing:1px;white-space:nowrap}.temas-art .pt-est i{font-style:normal;color:var(--cinza2)}.temas-art .pt-lista a{flex:1 1 18rem;font-weight:500}.temas-art .pt-rev{font-size:.7rem;color:var(--sub);background:var(--cinza2);border-radius:999px;padding:1px 8px;white-space:nowrap}.temas-art .graf-tema svg{display:block;width:100%;height:auto}.temas-art .graf-tema{display:block;width:100%;height:auto;margin:4px 0;color:var(--acento)}.temas-art .graf-tema text{font-size:10px;fill:var(--sub)}.temas-art .graf-tema circle{fill:currentColor;opacity:.55}.temas-art .graf-tema circle:hover{opacity:1;r:4}.temas-art .graf-tema .g{stroke:var(--borda);stroke-dasharray:3 3}.temas-art .sem-graf{font-size:.78rem;color:var(--sub);margin:6px 0}.temas-art .spark{display:block;width:100%;max-width:240px;height:24px;margin-top:4px;color:var(--acento)}.temas-art .sobe{color:#1a7f37;font-size:.75em}.temas-art .desce{color:#b42318;font-size:.75em}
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
.ev.insc{background:var(--verm2)}.ev.abre{background:#fff4d6}.ev.prova{background:var(--azul2)}.ev.res{background:var(--verde2)}.ev.isen{background:var(--cinza2)}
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
.cal-evs .estrelas{font-size:.75rem;letter-spacing:0;white-space:nowrap}.ev-tit{min-width:0}@media (max-width:760px){.cal-dia{grid-template-columns:64px minmax(0,1fr);padding:9px 12px}
.cal-evs .ev{flex-wrap:wrap;gap:2px 8px}.ev-tipo{min-width:0}.ev-tit{flex-basis:100%}}
.chave{display:inline-block;width:12px;height:12px;border-radius:3px;margin:0 5px 0 12px;vertical-align:-2px;border:1px solid var(--borda)}
.lista-cal{display:none}
.lista-cal h3{font-size:.9rem;margin:16px 0 6px;color:var(--sub)}
.lista-cal .ev{white-space:normal;padding:6px 8px;font-size:.88rem;margin-top:5px}










.meta .prazo,.linha .prazo{white-space:nowrap}@media (max-width:760px){.meta .prazo,.linha .prazo{white-space:normal}
.bloco-topo{flex-wrap:wrap}.bloco-topo a{margin-left:auto}
.linha{flex-wrap:wrap;gap:2px 8px}.linha a{flex-basis:100%;order:2}.linha .estrelas,.linha .quando2{order:1}
.linha .prazo,.linha .tag{order:3;white-space:normal}
.ferramentas select{flex:1}.ferramentas .acao{width:100%;text-align:left;padding-left:2px}
.card{padding:12px 14px}.card h3{font-size:.98rem;padding-right:0}
.card 
.ficha-topo h1{font-size:1.3rem}table.datas td:first-child{width:40%}
.hoje-topo h1{font-size:1.4rem}main{padding:16px 12px 70px}
.cal .dia{min-height:60px}}@media (max-width:760px){.stats{grid-template-columns:repeat(4,1fr);gap:6px}.stat{padding:8px}.stat b{font-size:1.15rem}.stat span{font-size:.7rem;line-height:1.2;display:block}
.cal-grade{display:none}.lista-cal{display:block}dl{grid-template-columns:1fr;gap:2px}
dt{font-weight:600;color:var(--tinta);margin-top:8px}}
"""

JS_GRAFICO = """(function(){var M=['jan','fev','mar','abr','mai','jun','jul','ago','set','out','nov','dez'];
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
t.querySelectorAll('.graf-tema[data-v]').forEach(desenha)},true)})();"""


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
function abrir(id){if(!document.getElementById('p-'+id))id='hoje';window.scrollTo(0,0);
document.querySelectorAll('.painel').forEach(function(p){p.classList.toggle('ativo',p.id=='p-'+id)});
document.querySelectorAll('nav .abas a[data-aba]').forEach(function(b){b.classList.toggle('ativa',b.dataset.aba==id)})}
window.addEventListener('hashchange',function(){abrir(location.hash.slice(1))});
abrir((location.hash||'#hoje').slice(1));
document.querySelectorAll('.paginas-abas').forEach(function(barra){var p=barra.parentNode,
 bs=barra.querySelectorAll('.pag'),ss=[].filter.call(p.children,function(c){return c.classList.contains('subpagina')});
 bs.forEach(function(b){b.onclick=function(){bs.forEach(function(x){x.classList.toggle('ativa',x==b)});
  ss.forEach(function(s){s.classList.toggle('ativa',s.dataset.p==b.dataset.p)})}})});
(function(){var ls={};try{ls=JSON.parse(localStorage.getItem('topicos')||'{}')}catch(e){}
 document.querySelectorAll('.preparo .topicos').forEach(function(d){
  var cs=d.querySelectorAll('input[type=checkbox]');
  function conta(){var n=0;cs.forEach(function(c){if(c.checked)n++});d.querySelector('.feitos').textContent=n;
   d.querySelector('summary .barra span').style.width=(cs.length?100*n/cs.length:0)+'%'}
  cs.forEach(function(c){c.checked=!!ls[c.dataset.k];c.onchange=function(){if(c.checked)ls[c.dataset.k]=1;else delete ls[c.dataset.k];
   try{localStorage.setItem('topicos',JSON.stringify(ls))}catch(e){};conta()}});conta()})})();
(function(){var p=document.getElementById('p-acompanhando');if(!p)return;
 var bs=p.querySelectorAll('.subaba'),cs=p.querySelectorAll('.concurso');
 function ver(i){bs.forEach(function(b){b.classList.toggle('ativa',b.dataset.c==i)});
  cs.forEach(function(c){c.classList.toggle('ativo',c.dataset.c==i)})}
 bs.forEach(function(b){b.onclick=function(){ver(b.dataset.c)}});
 var inv=false;try{inv=localStorage.getItem('acomp-antigos')=='1'}catch(e){}
 function ordem(){cs.forEach(function(c){var ol=c.querySelector('.linha-tempo'),li=[].slice.call(ol.children);
   li.sort(function(a,b){return a.dataset.i-b.dataset.i});if(inv)li.reverse();li.forEach(function(x){ol.appendChild(x)});
   c.querySelector('.inverter').textContent=inv?'Últimas primeiro ↓':'Mais antigos primeiro ↑'})}
 cs.forEach(function(c){[].slice.call(c.querySelector('.linha-tempo').children).forEach(function(x,i){x.dataset.i=i});
  c.querySelector('.inverter').onclick=function(){inv=!inv;try{localStorage.setItem('acomp-antigos',inv?'1':'0')}catch(e){}ordem()}});
 ordem()})();
document.querySelectorAll('.painel').forEach(function(p){
 var chips=p.querySelectorAll('.chip'),busca=p.querySelector('input'),ordem=p.querySelector('select'),
 lista=p.querySelector('.lista');if(!lista)return;var filtro='';
 function aplicar(){var q=(busca&&busca.value||'').toLowerCase(),
   divs=!filtro&&!q&&(!ordem||ordem.value=='novos');
  lista.querySelectorAll('.divisor').forEach(function(d){d.style.display=divs?'':'none'});
  lista.querySelectorAll('.card').forEach(function(c){
   var ok=(!filtro||(filtro=='novo'?c.classList.contains('novo'):c.dataset.et==filtro))&&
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
    if e.get("fim") and e.get("inicio") and dia_de(e["inicio"]) > hoje():
        # ainda nao abriu (dado oficial do PCI)
        return (f"<span class='prazo abre' title='inscrições de {data_br(e['inicio'])} a {data_br(e['fim'])}'>"
                f"abre {data_br(e['inicio'])[:5]} · até {data_br(e['fim'])[:5]}</span>")
    if e.get("fim"):
        dias = (dia_de(e["fim"]) - hoje()).days
        if e.get("aba") == "oportunidades" and 0 <= dias <= 14:
            # pos-docs e bolsas: o prazo perto do fim fica bem visivel
            texto = "fecha HOJE" if dias == 0 else ("fecha amanhã" if dias == 1 else f"fecha em {dias} dias")
            return f"<span class='prazo-fecha' title='inscrições até {data_br(e['fim'])}'>⏰ {texto}</span>"
        return selo_prazo(e["fim"])
    if e.get("inicio") and e["inicio"] > time.time() - 86400:
        return f"<span class='prazo nd'>inscrições a partir de {data_br(e['inicio'])}</span>"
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
                     f"<span class='n'>{n or ''}</span>"
                     + (f"<span class='n nv'>+{contagem[aba + '_novos']}</span>" if contagem.get(aba + "_novos") else "")
                     + "</a>")
    links.insert(6, f"<a href='{raiz}calendario.html'{' class=ativa' if ativa == 'calendario' else ''}>Calendário</a>")
    return (f"<header class='topo'><div class='topo-in'>"
            f"<a class='marca' href='{raiz}index.html'><span class='logo'>★</span>"
            "<span><b class='serif'>Meus feeds</b><small>Concursos, editais, pós-docs e artigos, "
            "em ordem de afinidade</small></span></a>"
            f"<form class='busca' action='{raiz}index.html' role='search'>"
            "<input type='search' name='q' id='busca' placeholder='Buscar em todas as abas…' "
            "autocomplete='off' aria-label='Buscar em todas as abas'></form>"
            f"<div class='quando'><span class='pulso'></span><b>Atualizado em {esc(atualizado)}</b><br>"
            f"próxima atualização às {proxima_atualizacao()}</div></div></header>"
            f"<nav class='abas-faixa'><div class='abas'>{''.join(links)}</div></nav>")


RODAPE = ("<footer class='rodape-site'><div><img src='{raiz}favicon.svg' alt='' width='22' height='22'>"
          "<b>Meus feeds</b> · gerado automaticamente a partir de páginas públicas · "
          "confira sempre o edital oficial</div><div>"
          "<a href='{raiz}index.html#hoje'>Hoje</a> · <a href='{raiz}calendario.html'>Calendário</a> · "
          "<a href='{raiz}arquivo.html'>Arquivo</a> · <a href='{raiz}saude.html'>Saúde das fontes</a> · "
          "<a href='{raiz}index.html#feeds'>Feeds RSS</a> · <a href='#'>topo ↑</a></div></footer>")


def pagina(titulo, corpo, scripts="", raiz=""):
    if "id='busca'" in corpo and "JS_BUSCA" not in scripts and "p-busca" not in corpo:
        scripts = (scripts or "") + "/*JS_BUSCA*/" + JS_BUSCA
    return ("<!DOCTYPE html><html lang='pt-BR'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<meta name='color-scheme' content='light dark'><meta name='theme-color' content='#16215a'>"
            "<meta name='description' content='Concursos, editais, pós-docs e artigos em ordem de afinidade.'>"
            f"<link rel='icon' href='{raiz}favicon.svg' type='image/svg+xml'>"
            f"<link rel='icon' href='{raiz}icone-32.png' sizes='32x32' type='image/png'>"
            f"<link rel='apple-touch-icon' href='{raiz}icone-180.png'>"
            f"<link rel='manifest' href='{raiz}manifest.webmanifest'>"
            f"<title>{esc(titulo)}</title><style>{CSS}</style></head><body>{corpo}{RODAPE.format(raiz=raiz)}"
            f"<script>{JS_DIAS}{JS_GRAFICO}{scripts}</script></body></html>\n")


# ---------------------------------------------------------------- icones
# Estrela dourada num quadrado azul/verde-azulado (favicon, tela inicial do celular).
FAVICON_SVG = """<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'><defs><linearGradient id='g' x1='1' y1='0'
x2='0' y2='1'><stop offset='0' stop-color='#16215a'/><stop offset='1' stop-color='#127c86'/></linearGradient></defs>
<rect width='64' height='64' rx='14' fill='url(#g)'/><path fill='#ffc93d' d='M32 10.5l6.1 13.6 14.8 1.5-11.1 9.9
3.2 14.6L32 42.6l-13 7.5 3.2-14.6-11.1-9.9 14.8-1.5z'/></svg>"""
ICONES_PNG = {
    32: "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",
    180: "iVBORw0KGgoAAAANSUhEUgAAALQAAAC0CAYAAAA9zQYyAAAtWklEQVR4Xu19CZRcR3nuV3Vvd88qaTSaGa2WtVmbJVk2BhNjywY7spENcbB08AOeIZAcnh3s5Jkl5IU3Esk7L+aEEJbjJeANSxA8EDBeiMMWk8fybGxzLFt+eA0EYzS2ZjSj2brvUu/8de/tvlv13J7uHk333O8cg9Sqvl236quv/vrrr78Y6g7BsGu/hof3WwAT3s/1XXxDu9DsbTZjqwFzJ4R9JsC6IMQyML4CwqayrFi94jc9uB9EPncR/lwoCiq/X2X5ej1X+X6Kf5imfVi4wDTl4RQQAGOwxctg7BUBexjQHgfYE5zzX7GpscNHnzw47qMWw65dGh7+twAH6oESYWqN/n6OfwPHwwdM79GL33r9Zo2x1wPYI2z7LABrGNcYGAeELdtJ2DZA/8UhJXUQkUE7q6QGwMEYUYjB60NhWwICLzHGHxMMD2im9cjvnrjtmWLFd+3S8fAFNnBA0cnVofaEJiIfOcIwMGBR1Xovv65PiMxbhbCuAuy3cC3LZbtbJr08IIQNQcotnLowWaeIcCiVKVVqBclDbK+XUgt3KqM+ZNSHjDOmAUwjDYdtFWyAfR/gX2Wa9eDg/73tqKzw3r0aBraIWhO7loRm2NWveYrctee60zWuXQ1LvIdnsn1CWBCmQUpM0w4RmYGRNHuzWBjE8ciHDlKlVpA43D6zQuq4/nBEyjEaNcZ1MM5hmcZRznE3E/ZdR39++1OytlKxHybxU/V2RagNoeVocxS5e/f1G1mWfQwC7+KZbNY2CoBlOSRmIAITm6PVj32dlNQRJLXtZ9v8UIsPEZvsSIBrGtcysE2jwIBDVsG+8djh239ZUmyHQ9WgekLv6telKu/dm12SX/lRCHyYa5mFtjFFg47sZ5p/YkyImEVdSuryyltU4IQL1rlDahc2kdsCYzrXcrAtY4QBfzc4OfIpHBkouGpdXHPNBFUQup+jH8CBA3bPnut3C41/mmuZrbaRJ7PClEaU30uR1FRISd3kpHa9JGSDMq5znoVtm09DGDe8+vidD4F4JTGzRePMCO0zMZa87c/6GdP2y3WcVTABoVDksH0X+sBP5JTU84HUjsQJYTGe0eXfbHv/4ONfOlCNCVI5oV0yL9n9J8uQa7+D67nddmHSlradt8iLMyf8SLKoS0k9X0jteLpogaXnuLAKD9mYet9rjx16xS+cSVEZoV17ufuy687mWuZecG2ZMKfIvNATkTQldW1JWpzkYkd/mYV30no4PzDDzZfo70dm6VA9bGEyPadDmK9Ypvn2Y7+489HiGi0hkhPaR2am6Q8xxrqEZThkjlS0jDmRkjoltWNsuIghtZbRIexhyzJ3V0pq1wCfBkUy/7ezmU5kRpcwDXLFlcjsDOUQ3A9UwyZJ+djvShdgPJI8049webnzFQPl71VZvl7P9RB5P8U/KOvhlBfhAtOUL3ZQ0nIeONOFZZInpEvT9Ie6z3jv2dKLRhxMANXPleDazGRmQM88xIAu0O4PecoVM11qfvigbKNUqd2RolJqm2k6hxAlpfY5I1Qor9C0jT0wYC3e86evRybjKLNl2mCa871pR19IDaopnyp1ENUq+9xXau5wzVHqxTv+6+vl5h1xsgzKKTR9UfRefl2vpelPMs57hUlTATRSHeeLMZsjZdWpBuVT70cQSWcAhRDOvc2XsE0Ni2m6JoQ1yPLYPvjUbYOulMYGN6nZvvce4qywODvI9EyvXAASmV1ldn62BjayH0ns31Sp55lSQyPuMZ7pFVlxUKro3r1KIY4nNBngA/us7rdfv5/lWi8ShuuaC5EvJbVi7ksXiopBl1QAQw1LC0Uzb3I9d1HPzvftl6aHYpEY7RLX8F78tj+7iGf1fxWGSdLuKHMcUvMjZhHsIql/WFW+WnNC9dxGND+oLYQ0P7hpGr8/9Is7vhe3SIw6dfbu5cAWbXFh5DDX9dOEaZBhXibM0z2/IBupBjayH+mOYv0GS0OSWtiMZ7iwzWdfnTqxDUdgAQPOyRAXQZODyExejcLwh3mu9TTHbnbJTFBOsd4Tk04pHmpQPrWpFdN7+POE/vK57P1gjAvbINPjtCUtnR8GBixHgEso/YXcIffcY/dc/ufrmZ79mDDyMoA13C7xBCpGOacLxTgkJVNxnIfIVy9bPaQr0b8nrYfzzVnZfGFMo1MwHPxjPTvfvx4D99h+V16J0HRsijFha+ITTM8ukAf75HEoqm3yF0sXirGUliHh8WRPWD5pORVJVYOl8UjN6OAp0zMLGMQn5MFr4q4L9w/krD4gFv/B9ZuYlnkCtpVxWRwwjSMGXZmdwtSmVhA1XSgGEY7pKMMpbx5wiSgAbli22Dn0xG3/D/39jGLzHYXe5WyiMMY+wPRszj2CXdKEGdhVqVInVF6VQqoUtV7PbSylZhRyyvVMTmP2ByTBKcOAa/lKs6L9ig/2tPDWwwDvcdMIRJtOFSGVKjXF9MYzOFVqhSJXrdTCSZ0gXp0w8tvGnzz4Kj2RyyQwgMiJlktZprUXtuXazjFIlbqEiMOzShtZpZCpUgdR4iAjrnI929uW0S+VKr2rX+PoPSLkOS6Gq0FJQhK70tKFYrgJql74paR2kdSdS8F4lGGLXS053HvESe6y5A8/skEw8QwE2dRuwhcPZcwJB8mnlPm6UJTvTb56Va6gas2Vepk1Kg7MwPR0miA5VwLcKs9BAcZsYZqbX/vFnc9JQ9qGdS7PZDXvbFcAipk0NT+SmR/UfDTvGZaT8SwW1Zor83WhKPVU2FzLaIzzc+mvzsqQ4TKpy8WGTW5OOEhefj55P6hVTJthUauFVYsKKJgpqWu6+eJylpJwCYjLJKF79l7TISBeJyzDyWw0g4VfSur4JqB91pEpjks3j+LDbx7EyJQGjdL41UtR6/VcxfvNlCs1JjUXlM+I8df17Lqmg1vIbWFcWwmLJka3iimpS4iQJOmCRXr2oWsMV55xHFfuHMbyhQbyFmXsjE5qJdJEfjBWL5TlFV+v2qyZu6SmhDCCMb6Sj+W3cAasZ5y0JLQySUldFamJl5Mmw/qeKZx1ygTaFpg4b90YxvMM3EuTXS/y1eu5c5bUQhCHBbCeC/BtTgwSpUMNLVlSUs+Y1BoXGM9z7N1xHJ0LDcBmuHLHSFRu60W+ej13LpJapvLlsBnbxhklHpcJxov5mYNIST0jUluCoS1n422nj0gyizzHW7eOYN2SAiYNigMr91yP96n5EUCYi97fKS+19InaZ3HBWFeIwjEbBophqWjvmQyCZvJ+kDqP5Tl+b804zlgzDjvPYdsMbQsMXLLlBCYK3Fkc+lEvRa3XcxWUmEnfE2qxUGSCdXHG2DLJbuduAbUapaRWt01ooUhNlTcZ3rZ1BDxrw/b2qiyG95w1hNaskAo+rZCkSh2PKBddhcYyThf0yFx5chIMNXJqU5dxsYXb2vmANk/Ik7FioYF37BgG8o4ak2qLAsfWlRPYvHQKE4YGHrfREnluan7Ewk9qxpjkMOcruHvbVPKpIjo6HCg7onJzpZHND3IbjReY9Gj0LSnAps0Utw0smyHbZuHK7ccxZZK3I76vUlJPI6wRSnnCYwv3iogwKVOlDqICpZZXxwDvPXvIid/wmRZSkA2OK3ccR1erJXcR6+YfVil7vWaACIcq5FSo/Axt6pjogqSKmrRcFS/WaEpNRCblXbvYwBvXjgF+nzNty3IB22BYvXQKZ66awBgtDulOsGq9GZE2Do/HpIpXpVdlDpA6PlwmKVmTlpsnpCZbebyg4ZLNo+hYYMDydgV9oAUiz9h49+uGpAmiVNJIm01D0krLK7hbt8E1Q65UqtS+2I1wgylaKF0oKm1cSvyX022858xjoIwRcZDuugLHJZtG0bfAQMFP+nopZLErm1+pE2YRTW3qIKKkJnOC/Ms7V05g66oJiILmmBMxwmoZDD1LCrhsywjG8ixYLiV1pKkJSZW6ZHIop6BUqePbJkhqasgJg+OdO4eRbTOD5kSU1vKTd2wfka47/8JRIiX1jEkdtKFTUrtwG8LfHrFt45Ca/smwOHo7DFy6eUSaFMUApBjIf8sznLNmzNkKj4uTTkk9I1LzaTdTIgKdmh9hUJzXaJ7jzetPYO3yCdgGETpSrNSUDDAtjo5FBvbuGMa4txUeWZ/UyetQ7NNp+lJVLsKJMPkS1jvp7B/6vXLmh6vQSV9M8SbzeqFIL+/4nt+x/bhsoOJWdxnIJjMZLt86ghbdtxWektqBYkx4n6tIXb8TKknJX+kM4Cs/F/zUMu7Z4FjXncclW0aKW93TwdsK375qQi4kaUFJC8vYzkyqeLVS1AZ26YW8HKlSx6uD2qYmN9wE+Z43jaK9M973rAL5oTNtFq7aOYwpg86/+ZAq9YyUOsbLkZK6ElJT1Fxrxirre1ZBXiNW4Ni9aRQLva3wlNRRe0M5YziN5Tc/FF6OlNRJSC19zwbH5r4pGUWn8j0rCc0ht8LXLpvEBRvGSlvhKalnTOro1ne9bN96PbdoN85y0nU3B0Te5Lhy+zCyrdP5nuNBC0imC+zbMYwC5e6IK5aaH4nNjyihA4MjVWqlUnMn58aCFhNXbhsGTK5ozPIgG5yOZ1208QTWdRcwFRP/EVuHdKEYhEvV6mM5fAoZ2/JN6tLTGDBW0HDBujGsXjoJ2++lqADES9vk6F4yJYOa6OhW3JZ5SmofYqcxx0qpTSzHPCQ1tSmZCPt2DIHrvmNWM4SwGS7fMgLOKPVxBfHXqVIHULtYjnlEaiLzlOn4ni/aMAqRdzMizRDOVjjHeRtOYMeKCYzT8SxnvyYeqU2tMAU9hY6QMd4+SbfJHWiawIm8ht0bR6WpQCaDSiiTgL5LsdMtHQb2bBlxNlk80qakDpG3/Lou2hPTNmD5B84HpSbPREvGxr5tQxCWqsEqg7cVftnmEbRnLfdUeMyGjh+pUkeU2rWha0zSJjY/yPdMwURb+ybxe+tOAGRuxMQ9Vwp6hp3XsHPNuMznMVZ8bkrq+EEcz1mfDZ2SWiIiuEFCUYOR/UyuOq1lZr5nFeTxrKwl83nkAz7plNRJSR3aKUxJXZbUbr7nrlbyPQ/JE9zxjvyZQR7Pymsyn8fKhYVSplJ/paY1Cb1pWFFQ+f0qy9fruZHZPmxmBH84ZqcwJbWK1LQYJN/zmSvGsbp3yol7roG54ecg5fHo656SZgeZNsGDAqlST6fUip3ClNQqUlMW7XfvJN+zlSjuuVLIWGoGuZ0ug0mnMYEimOcLxTI7hSmpAzM9o40Ujr4OE5dsPA4Y1fmeVXDMDi5jqzcsmcKUQdnawqVTpVYp9TQ7hSmpPVLT1E/b0pdtPo6exXlYRDSV3VgFPJ80xVZfuJ4i8FTXWKSkjiN1gp3ClNQeq+Uxq63DjhlQBzIHYAPvPGMILf5t9dT8UChzsYtU8dDhL85vUssEjAbHGcsncO462uouf6q7WsjjWXkNb1w3hq1LJ53Foep4VqrUAZSJh05J7YHMDQrkv3TjcbR2uMesqmXtNKDjWeTndjKVhtyDqVIrlTpKaEJSn6KynG8O8KPa8vV6rq+6cQdvKe6ZfM/v9HzP9WazF2RDmUq3D8vfdjKV+hozJXUsqdUrG1WnNaz5UQK9gvzPS/Pu/pmIStM9KbL356wm5Knu160Yx6YV407cc/g6iTrAyVTKsbrPyVRKdchyJ3F68T/NqWfpPZx0CuQViV2wzgOXnu4oskxkHO0WaoC4e5bD5ZXlvO+HCijKFztB+mLdH6Zss9w9BunVxfu+7Mz4+6Pp02KKLXqWzNPslKU45iLc+7fpE8Nm8gpjCXk/pkOeiUkd7zrjGKBR3DOFdqoun64tyCetZ0y8+8wh/OvTi2TtSxlLnWslM1zI/0o1Kr0nDYAI3DYLcpvap/jaJfi+7tzWGs8VSR1FnybnSpUcdOEQehZJTe9Opz0ckskflsShziNCeWTytxBd8UCX7vhBf6PLu+RUHENq3VWyIiTDnTsC+zoKAQWjqpg2sHyBgd7Ogry1yvs1WwA5zcaeOvqeVfC2wvdsHsHes46hQLY0Hdlym44G+uBoFr8dzUB3P3f60tGnoyd02UbhFqJBYcqB61MIyUoBncP5Da9SbrvRwM7q4fIOaEDRTFHM7e4Wo00o2Y6JBbB6UrPud300OIzjlJqgEqVweWU55+U1ZmM0r8tiUumEk2mI3FPdbYZPSR2iU6Os75pCe85y/k04am0KhsUtJrb2TUCqrNs/1Caksmu68li1aArCpr0j58fpm9Qxm5ZMOhFyvrpSHRa2WOA50/kdj9Ge+hiUVVHJvfqC6pJxp5LAqBawp3SMTJIXxP0Ht75E2l8O5uSAD7yKJvCfx7J4aSgniehXZsYEnn6lFUMTmhQEp2ud2XJ8SsPzr2WlGJXI7vzp2Lju5BVxf8gbRAtabVj+aifmiqKhE3CwpNAeqh0liqmHGpwC16/YOIxrz3kZpsllUDsRi156Qc7C2q4pObVRw3odQ39fRETXbZ8EuKBydH9oHIiUPqJ7yiWfa8avhUmZ7Tw1SfiZTp3CJuhsQSpyPv6GIRKFrg4zWhUGvLGr4L5LaHTKWwO8kRoCKXf09QGD4fi4HmgD+QQm8OJrOYxOOYOAlF/XBTTdxk0/6ME3n1yItgzNwLOj1FFCx00RRQIplDrBlEIv1Jqx8a1fLsbyzgJuvPRFIGPJ6DJJSjIdFMHydN5OBIjmVIQophrMzlQXTzmZ4CUOdMgy1j4+WdJcGofxu5KuaaBoNzpJo6q66o2kNRjTBvT7i9pjBg6AnWvHnR0NqkcL9SnHXwysxLeeXIhWj8wqwUzKqYQcdIZc3NvVQanpZ4jUn/rJSvz0N524/YpnsX7JBPLjGehyxR40A/xtEGxkr8KekTZ/UW7gajVun9jTOTQRTnG5Bsm1W3j+1214/12n4EfPd6C303QuKQ4jgQDOVFgri+Xwj5JYhQtJYoxC2mBY2lnAI7/txFvu3IYfPt+FHC3S6Hnu/TlFt1qZS6JSzD7C/SK7W/aZQK7TxA+PdOKiz6zHI79uw7KFhmtmKOqZgCtFUitm0zhUHstRA1KTN2NRq4mRvI49h7biph+vBG8xQQuWwEU6KeY0qK+oz3iLjZu/24fLblqPkSkNi1qskvuTMIukVuS2C0EVVlZFRWn1TW6g9pyND31nHa4e2IRRCslsMV2XUoq5DFr8aa0WRgsa3nvbGnxoYKXsy6zuuVLDHJodpZ55LEcNlJoWimQN97YbuPvJXlzy5a146ncd0DuMkk86xZwDuUX1ThNP/aYVl35uPe5+tEvay7RAL3ozKjATaml+RAldyRRRA1ITDMHQ127g8d91SFLfe7gHGQoCIsKfXAdDCh+oL6hPMgsM3PtoFy79/Ho8/nIr+jrNoIkhOaSQ5DordfWxHDUkNdleY4aOdw5sxN9+fzW0nJ3a1XMEnr1MfXLjt1fgqjvWyMMHi1ot9Wx6Ekgdn5ejUpJWWl4xSmn3j4KBOnM2Pv691bj66xtxnE5s5NxosxQnBdJebrFwPK/hvXeswce/vVz2EfWVE3pQwcKvRlxRDRZ1Xo5Kf7jS8gpSk9uStqGXdpg4dLgHu27fjid+2wm93Sg1XopZg9z56zTxi1+144LPbMShxxZj6ULT7adQNZKaEzXiShypy+flqPSHKy2vbAAn8q2nzcRzQy3YfffpOPTYUrlYpCsgUru6/vDsZX2Bga/8ZAl237Qez72WQ0+HZy9XaSPXjCvBekRPfVdr99Ssog6paWqjVfX7792Av3xwLbSsldrVdYbfXv4fA6fgA4dWyz7ojPiX5x6p43cK50xFnfjfjCZk8NKNP16JK76yRdpytU7DlcKBJf3LJo5PafjDW9fjxu/3obPFRkZzY7HDHJ4zXHEqpt4pnDMVdWxq+q+nzcD9z3Xhgju245FfL4DWlpogtYI0MegcY4eJR17sxIWf24j7jyyUJgb5lqV/WTX7zhmuhK7Gm7ujz2lJ0+bobjXx/HALLvryNtz5yDJorYasd5LbW1PEw8vWpLWbuPPfe3HxFzbi+WM5dLeV8S7NUaWefqdwzoy+EqnbMxYymo0P3LcBf37fBtgUT6BTMLlqlZlCBWozeaWGLvDfv7Yaf/xPq5HRbbRnySXn0qPM4j2AOcCVKKEJc3T0efWyhJPhvrvVwOcfWYa33r0Vg+MZJw4kJXViOPEYJgbHdOy56TR8/t/70N1uyrYtnTSZzs8c+rmTTOrkO4UnuaJh+41OspALb0mbgYd/tRDn3rYdj/xqofRXp6698ii65DoNPPJCJ970D5vx8AudWOK1XeTrjUPqynYK5xipSbJJkRe1mDg6nsHvH9yKm//PSrmzSGGN4YO1KehgsRPySTt/N/9gGXbfchqOjukynDcwu0XMjMYgdeU7hXOU1C06nVgWuObBtbjm3g0Ytxh4zkpNEB/IxKA2oba59qtrcO3XV8uTQnRfTKyp1oCkntlO4RwkNbmVqP2Xdhi4+bGl2HP36XhxqAV6WHnmKYiweruJl47lcNktG3HLT3uxdIEhz9bbgjLTKBqmwUg9fQZ/D3PM+I/Wy0lWQLuLS9sN/OzlTlx4+3b88Lku6G10HGh+bpl7Mcq0tvjhMwtx4Rc242f/2YG+TkPu/pXs5Qou+5zD5keyDP4NRGqCPOLVYmKkoGHPoS3z9ohX6YiUhZt/uAyXfek094iUqQj5bHxSJ8/g32Cklke8NPeI14NrcfU9m+RxoflyxMsJ+TQxWuB475c34EPfXO0ekZou5LOxSV2bU99z0KYmyCNeAujtoCNePfPmiJdzRMrAU79tx6W3bsLdj3e7R6TIXg7tM8Tazo1LanUsR1GRE0ZUJS1X6XNV5addxJQKkAnS1+E74vVkDzJN6K8uHpHqNHDv40tw6T9uwuO/bS/ayw5i3G9NROranvqe46QmXysdG3rn1zc5R7yyJpju5XBrbBCZ6V3kEanvrMRVB9dhrMDlOxczqobtRj+Rm4TU08dyqBSywWxqgpc6oTNryiNe7/vGRrw6oUME0tE2HsiKoHegd3nfoXX4+HdWBY9IEVmTuN+agNRRQvtmpQiSKnDScpUOFlX52I7wd2KpgJM6gaGn3cTXn1mCyUkdXGtslSZ1pneYnNDxjae65LsVUwr4MQ9I7cRyxBFQSZLGt6kph96JgoZdq0ewaskkbIOSmDeeMnugulO2/1U9k9i1dky+m/KG2yYndbxCq8wJlUKqyiclf6XPVZVXDsJgBalaUxbD+atHwTKUlb9xyeyBNo7oXc5fcwJT1jR3KDYxqYOxHPNEqWnDoTNr4cLVo4Dp3EvS6JDvYDFcsHZUvhtFHMbbzi6alNTJtr6byPygjqcrLk5ZmMe2vnHA1NT5ohsIMue1wbFt2QROWVRA3tRKA1XZf+EXbHyXXvKt7yYhtbwEyNCw65QTaKEziVbzKDTdiNDSbmLXmlF5r6K8yyaOpE28UFTb0E1qfsiNMi6k/UzXMjSB+VyE8y4C568Zk6FagcAjH7cjaCKldmI5KlHfSsrGNeJJXChS1WmTgU6P7zplBKD0vXFXnzUo5K1Zhobz14y6CWH8i8MYc6IJlVqt0CpPQtmRPrddeuSumzQ17OidQO/CPGzq8AYlbxyo+W2ToXdRATuWTWBSXqkck39AKUqNb1MHYzkqUd9Kys4RpZYLQpPhLWtGwLNW/P0fDQ5y39G7vXndKPK0PohIVnMrdXVb3w1GakoEmdNtvGH5qHRxNYO7LqKp1Cc2wxtWjskLQ72cG0E0L6nj59xKiFpJ2ZOo1FTNKZPLuxDPWDYuXVyzdcXxbMJz352xYhxrF+cx5fnZk5gTTWBTq+OhKyFqJWVPEqkd+5njrGXj6OwoSBdXM9nP/iWPZTJ0LjBw1opxeel90Y6eB6QunY6M691KiFpJ2ZNEasrlccna4aZz14UhpN0hsHvDiLMk9PdNk5M6mOupiUlNtwN0tZo4Z/kJeTWyMninCSAV2eQ4Z9UYulrdVA7zhNS+RWGZhUIc0eXIj/mHSsrOklKTf5Z2zrb3TWDNkgkIud3dvKDoO2FwrOmbwvalE5igs5ThLaQmVepQvzYnqWncFWyO81aNgMmkjrNL5tjY5DqDgpOYbuG8NSdQoGxJiWbfxvd+xOwUNh+pKTw0wwUuXn0coI5WzSJ1QDGVQGZ2s6M6ZjTDRWtHZaZWupI6Fk2m1IqZt3lI7cQ+c6xbNIltS2fPXUeqTEe+KCn78HgGLwy2QWt37r+ejVzWxei75eNY53ffxaGJSF1mp7A5SE0d67nrFnTkZ8VdJ1WZQ2Zs+sGzi3HBXVvxxttPxz/+dDl41gbPWHXPZU0Dmdx3CxYYOHPFBCbpVA7FrSjXOGGmN6b5Mc1OYROQmhZIIHfdkOyxekbXFVW51cQJk+Ej96/D5Qe34sXjLdKmvea+dbji4Ga8cKx1VtTac99dsuG43CWtSSipH0kGQewAql/ejwSHZBub1DTtd7W47jqrfu66gCo/14Xzb9uOv//pCrTnLLTqQi5WKJf1A8914bzbtuHWn9RfrcPuO8pP0uykjid0xJ3WmKTWOGQw//aecazpro+7LqDKlqvKh7bguaFW9Hg2szsz0BUPi1tNuQV/7f31V+ui+67Hdd8ZdIrFlzqpCc2PaeKhY+aXRO4fFyfZT11vd12sKv9sBdqzNtoyodzUbrsRqSkGu6jWX6qvWkv3XcbCeac67jtJ8iY2P9QKXSRl45Jauus0gYtPHampuy6iyg+sx+Vf2VpSZfd65wjctqQteDKFpFpbHNfW0bb23HcXrxtBhpfcd81Kak4LpuKATTQFNYb5QbWkqV266/rGahZd5/mVpQfj+S6cf/sOx1aWquzLhD9tWzqklmrd7trWdVDr0uFZn/uOZKxJlVoqdJHUEdvZhwZT6mJ0Xd9YTdx1zm6fc2vUsSkdH3nQp8odCv9yAlJ7al8vtS667zoNnLU8Gn3XbEpdNDmakdSOu264anedVGXyVLSY+MbhXpxz2xn4zM9WoM1vKxfJG2JxAlITAmr9bBdqqdbSfccELlFE3zUTqQM2dDOROhBdN0N3nZOe1tnto1u2/uifN+Kqf94o70SkRZ2n2tH1xsxIXVTrNtcTUiPbuuS+O6GMvmsWUke8HM1Aaie6jtx1Y1jTPT6j6DrPVqYs+N94sg9vuvMMfPlwn/Rp5ygLPmUmikOVSl1Ua831hNRArSPuO0X0XTOQOtbL0eiklu46i+G8laMVR9cFVHkigz/65iZc9c1NGJwgVTalYhdz4Sk4XQtSS7UWrieE/Nak1nfPfJcx7L5TRd81OqmVsRyNTGpavOWku66y6LqAKh92VflJV5U1926SMBPqSGqp1mTy+P3WX9yGW39c+S6j332XowSVqoo3uPejbCxHI5Ka+EWxz0s7CtjSTbnrpj8MW16VnauWAxlKZ5nUpJoRv3WFau2577b0TMhr72gGU4bRNjCpY00O/+BtNFKTu26Cjh8tP4GuzumTyRBRnKuCyYPRhzfdldRWntnCL7qADKGMDR7xW5NaJ4wJkUloLIauBYY8mkUneKaLvmtE8yOe0CF/dCORmjqOOn7XquMA3fetCK8js4T+jTZIpK38rc246lubXVs5pMpKs2L2SR3wW5Nt/W3Ptm6ZNoJPxmHrNnatOeEM5Njd4ODeQ6OROnEsR6OQWi6kWky8edWI8jAs2coUk0ynSA4+sQznf9lV5VbyYDgDQrVtHf189kkd8ITQLiN5Qr64fVrbWuYhMTnefOqI3Mgpf1m9iwYzP9QKHTN65zqp6WUomP+0xRM4dTFF11FOihI8VSa/8gtDrbhi4HRcfd8mHJ3ISr8yEd25xy+G0KFZK4CTROpYv7W0rePVmtqCDs+eumQKp3XnnZwdMvquRN5YNBCpg3k5FP3YKDY12YRE6AtPGUGmxQycCimqctbGrY+uxHl378QDLy6WIZ4UwBRR5QYhdVGtPU+IVGuFJ4ROsdgMmVYTF64dkYkrI3fLlOFAI5gfctAGGNvApCZ1JfeatJ/dk84BVR5uxRX3nI5r/2WDvGOFTBMisvIUSwORWnpCAn7rta7fOqjWXu67XaeOyjx/toiZpBuX1IKCc6Phcw1IamczhWNZRx5vWOokk5HXnZGtXFTlM/HAS93SvKDs9slsyMYwPzw4fmvITaAHnl0UUWtBsa0Gl8kcly0wnBQHssOTrwXmrFIzzriw7ZeZplF7NLRS07CcsDScs+wEOtoLME0uPRhSlb++Ddc+dFpJlUUwa/L0NmRjkbrkt7ZkssZrfWqtdxiybTo6DJyzcky6OEtZpBqU1AKCcQ4I+2Wab14B/YX0TL6P76UU/TgXbWrPXXfuilHpU9YzNm79+Uqcd/BMaSuTN4CUq6jK1ZJ02oVUcnI4qHF5dwaiCViejvGpNbUNhcGeu+oETG+DReXDawzzQzgcxiv0v058ZaCDGo/UdACUAof2bRzEf7zajrd/I6TKcbbyPCC14wnxnWW8by3efnAT/uN3bdh3+msy3588PBuwOpIPrrljfsg6D3PG8Jhkt39t1GBKTeYGbTJsWjyB+1/sxrl3nY3vvLQ4ma08D0jteEJKZxm/89winHvTDtz/yy5sWjIp2664NGxIpWbCuaqAPca6P/hX/0Xo+iEYhg0WusBADj+fD0DlDgi4MisrX3x+3LPjPpNViv4DfZTjAsfzOrKajRbdPQ4VU9Z5RsjjmrSch2rLK9+t+APBClZb3vdcnQtJ4oLJsKjFcq6uCDWHv3wAZerhPMMtMG19Q+9ZTXkhbKZluG1b7+JC2M/DtiywGKlqIKWm2lPHdGTNoF85qQInLVc0zSIUcKD4+GRtvgRNSaeCZH6R770jZ8eTOfAejWB+MCZs2xKW/TzXtMwR2OI30HUGESM7jURq7pz7i7xFUvIlLdcEpPYyospXVg7C4osGVXpuLRQFNI0JYf1Gy9tH+Ks3HRgTDD9nuk4qEp9otoFInVghFX01n0gdQBmSxk49c4XUAjbjOvnSf/7qwzeNybUAs3G/wwSVIeON4sbzfgQ7LaGZkLRcEyh1w5Oa1oNETyHup3eRhObAj4VRsEDe6WmnoJTUsah2ECjG2ky8DokUdQbmRKLn+ma+WXHpMc5ty7CEzn/scHnvXu21pdoLwjJ/xLJZ+swKLgpCSM2P6s0albKnpA4OmunaQ8BiepZOLvzotdd1vUBc5tiyheHAAcrhcxe4FozUKfvAVKlTpfZhtm1qCXI/c2YLfhdxGINbaJ6kYwwMfR+8ocfg7YfBWI9zZ7DvnH5ZH2FlfufAiEnkeyzj16zAT11RWaetgqjW7+whaZ2nbZv6+akDqGE9auyndjZTbPHqpJHfNv7dW16lTqMtQoH+fu3oLZ8ehG0fZNkc+b2swF5oqtSp9yPW9CScLJeesHgmywSsg+PfvWUQu/o14rK340mSTNtFXxKFQt7dMXTHplvhlNQpqecOqSkylNumkRfQviS5+7BzSYFDaLI/9t7Dh27+m2eEsL7GWlopmNhZHPpHYUrqlNRzgtTC4tkWDsv82tCDn30Ge/dy4ICP0IQtTwtKXKyD/7VtGKPgnIKGA1EacTNMkPPpQjEWqUsviKrOKFKYM+fCNEaZZv21TLa9ZUuRp6XzN6TS+wZo5/B5YZo3spYWDuZXaZ+9lCp1qtQnT6ktns1xyzZufPW+m57Hvn1ccjdoS/h0luR7yxata9A+zDOZ00ShEI3CK+d5IMjxkno/YlGtt6SGXgcH03hL6hX956F4TipBlB5F1ekZ2kh59lhr1zbgiIWBAe8KG4nwCUnnqQcOFBjsa+XbBs65h8ZBqtSpUs+WUjsWAtFfCGFfi4EDhbgRGT3yOzBgob9fH7r5f33PNvKfZC1tGiDMKHlT70dpfCeMESnqQZXlp9tBq8CV5hIlSMvw8+fCNjkTJs+1aLaZ/+TQA1/4Hnb165KrIaiaBth7j4aBfVbXNZ/4Ls/mLhL5KROM6dEpL8FUkZofqfnhR8WHBITJ9JwuzML3Xrvvsxd73IxrVHXmpIGn6WdZJm++W5jmIMtkdUBYqVL7EFGyKpU3ZNFFp/NplDTy/RqXPxlKTfEaWkYXljnIId4tfc4D+1RDogyhya/X388Gb/vfR2EULhdCDDMto0HYMamFU/OjZuZEhJThObXGJK10EMwmqYVtM13TiHu2ZVw+eN/njhIn6da8cLNEXkOJvXs1slW6//gvzhYtrQ8xoEuY5PmQfuoQUvOjiGq9GR7ma+yHTecEdUq2MSzMyd3H7r/5UY+LarKWVWgX7iLx2Bf/9lE2NblbAMNMz9IPpeZHan5UFMvhIMEMI4TFdDrKi2Fhmg6ZFYvAMNQ2tB8HDpjk+QiRWoNIvR8pqROSNFCsHKlpAUhHeDEM09h97P7POWR++IBZTpk9JCM0IUxqIV5huVZdkjqC1KYuIl0oKgZ9HKmFyTItuoB4BUblZI4ZWgnguvOW/MlfLrOzmTtYtmW3mBqnW2hokyE0QFKbuojUpg7Cv5ssBO1Gg2VbuSgUHmKT1vtee+gfXkliM4eh9kOXg7tQpCKL//R/9jOu76c/i0KB1For5fhIuv2dtJyD9JCAonPCg0ZZzvv+NNvekWI13yanC6elW07+lGXvf+1bf39A/tnHsUowM0IT+vuLoadd135iN+Pap5me3SoKU1Qx2oShlKbFuCqJsg2ckjoW1Sp72TaP6ZRqyycbLEI6FcB1pucgzMLTtm3eMHzvZx+SvJKULgUcVYKZE9qDZ7Dv7c8u7sNHwdiHmZ5dKKYmKWVXkNiqxiq2a0rq5ia1HJ10Gkpn2RYIozAigL8b0n79KQwMFCpZ/KlQPaFD00P3B/9qo53JfIzZ4l0sm82KQh6wKNWYLEm+a/VvplF61Z99LJoJNTYnis+N/CF+9i2Vo6h6W74Y1zSpyEa+AMYon+KNx7792V+GOVQNakNoB4zOJkpvCICu6/pPZza7GrZ4D8vl+mBZNCJpk8eSL0vEjiwi09DT0mwVg4YxP4QtD4fI4AmmMT0DynArjMJRxvjdlmXfNfzNTz8l39CZ4Wk9Vm7+ToxaEtoB2UBHttJ+u1w09l738T4TubcKG1cxG29h2QxtygCmCWGaZJbQVjq9vOfro/8v2d6q1wx9XlwoJiyvjOlOuuBSCJVSIVXlqyWp6rnFz+up1KS+3g9QaKfMIMAZ1wCN1nmM1NgG2Pc5419l+tSDg//0uaNFRaaTJr7g/Fqg9oT24Cwa6TRB0U+9+PpPboZpvx5M7IGwz4KNNUzTmcxP7aROkKEisLyt+tSmjkW1g2DaQZ9wEDBemmRlH1oQtkXi9BIYf0yAPQCOR4a+9qlniu9BinwB7FoT2UP9CF1SCIb9+zXs308pe4st1XfDDe1GoWObEGw1s8VOYZtnMsa7hBDLGOcrYDk3BiqVVKFMqVIrdK62Sk3n+hjdaSLAXmG2NSw07XHO2BO2YL/KZK3DRw9+etw3XTHs2q/h4f20IFTVsCb4/75pLEXfgCq1AAAAAElFTkSuQmCC",
    192: "iVBORw0KGgoAAAANSUhEUgAAAMAAAADACAYAAABS3GwHAAA8MklEQVR4Xu19CZQdxXnuX9V976ya0Wg0GqENbWiXAO/ESGKxTWxsMDYjIDkc21l4L85yHsFO7LzzIiZ5L7YTGxzngAPBYGxHyJItgXGc9xwThxB8YhMHbAzEC8ZgwAakGc0+c3upd/6q7nu7+1Z1V93bdzbdj6ODNNNVXV31L1/99VcVgdkDgYEjFOAowNGjXvm1+w/ava2Tmyxa2u5Ta7fvu1spwAYA0g8+WwrgdwOAHWsmSzY6+EHVzyNI/o6lPKz6laqMyfMmz4YwLVP1rSkdoaxblCGyBzLKQPiADy4QMsIIPUXBf8ln7BlqFX4IzH/c8+lTJzv6n4YHB91y6wYGLP73o0f9SiWNBWls9QBw8CCFJ3cSOHqgLPS9l31wFfG9vcDgQmDeGwBgPQHaDZSKvmM+MOYBFzhtoctQAtmgadcdVSTF6JsIqcmzCNXz/Hea7Sk/Jnle8qPoe6uUQPV8rK3hQ4T/BwRFjQYdiePqjYAPP2OU/jtj8E1WdB86+a07X4wpw9EdDGAQlaFhaJwCcMF/koTWvmfgj7utaedtAOwAMLafUruHd5HvAfM9AN9ngP8Bwd4Jek1thOSCERmZTCsVjoWmANWjBDJBnVMlkGhV45SAjyrXVBYdW0oIsQD/oIb7njMMhD7IKDnieexrw9+9fYQ3E71CAxWhAQrACAwcpaHF73vHhzYz8H4TmHc1oXQ97wqvhILviw5BA8HNg2hL1UCYWvYclUDanhwVx1QJ8mjPXNGh6m8V7h1lgKHBo5RYqAwEDeLPCKWHmWN95pVHb/1JRRHyp0b5KgDXVsHve97xP3ZaQG8A8A9Qq9DhOw4KvcflnKAvZHKBVylA6uAnPaSp0hhQiXo8gczbmCqB6nmTb5grOqT81mB0GeN0h1BqEasAvudOEAJHCLBPvPTIHU9EFKEyh6wTOSkAI3DwRgKDg37/FTes8Dz2R4yx/0Ytu5M5M6jo2GAaEMEIFIIq7ShToc7RE6gGzkTo0hRnTpVAYlnSBbW+OUFG3QKcDvvIj6hVBOZ54wzIbdShf/nS9//2ZYCDFODGgC7Xh/oVIGL1ey//wK8R8D9Cqb3OL00LwScEZz6V95hYa5NnpR4iRyVI9UA5zCMUVTQ0WjV/6JBAdXuQHglFoC0oTs8Box9++bt/eygvb1CfAuw/aGMYa9ml16+2LPoJsOhV4DnI4VxgfHZTXb+JdW/SoUAwpJ22sKNDik9S0DNUBI8QyybURvn6ouvSG4a+d9sLoQzW6gfCuJQpCI/yPDjo9r3zA2+htvUwsayrWGnGY57vAxBbxL4kqEx3IwgeTZaoqiFSWKW60jKBKsrKyNrD5+SKtqtgWgafT5ZRflMD21OuWtIRyvaEBjvxgOr5sP+jf8moW9jOSOMIsRkKlzvjEWpdZRX8h/tefd1b+DoCyqLM2GogrcnKoRZqStiKKz54PfO9jyO/Z57rcsEvI4OzV7m8yA9k1qFJh053OlSBz1xCLRuA+AD0Ay9/97abIwqg8i1SGHoArmkMJ7zLL7vhVqD0Jua7hHku8rT4aq3KqqdC4QnSkGlJQtSg6yrLm9qeGqx1EqaeII/2aFnvBFSeQGu8MsY6rT1UeAPOiii9acVrfutWOHgQSzAxQdaHgVRg2JIA7D9o9S0d+3uwCwdYaQqtfpzrm1pqE09gMn8Ikcc8opEcPIrke0wnxmm2T/cb8pwYp7YnMUDKb411UFyyxdKpRwuttu+5R17pPOPX4cFBTCHgDEVHDTS1pSL8vT1j95ACCv+0E1CeuBKlcXAVdMvI+LqxJYm8TNd7pFl1U2uteh6Rx5yg3vbEymty/LQ5QWYfm3iCqvbgTNP2nSmHUuvA8rEX74H9+61AJlRvjkHnIZzw8ud6vz9+mNDCAFp+QsDW0/BaND2jTB5WPWuOIp2HNDAaU/5kyTvm1BOYtEd8RF25Q5meQNEexlxqt9q+7xx95e2rr+YNGRzEh1M9QbYHGBiguMC1/LHRW6hdHGDOJGb44QQkfd6ta9VDmFh3ad0mlkQMU/l/MjMga08t/N60TDM6JEd5jCQDw39EbN+ddqlVHFh+//O3oMxy2c1AugcI4vzLr7jherALNwWcv2z5ReGMaE8j5wSR11dQY3ukdQVIfoPKE6TWkYP3MPUEebQnnYPLofIEWn1sMn5VcwKMlLk4J2BO6Q9ffvQzN8P+/TY8+KBynUCtAMEKb+/lf3gxsaz/xzysg1XirZFJDK8kzdGYKoG0LkXHqOrW6uyEhCsFTDLOeQi0SsHKPzehHzkomFLhVb9IGfe5o0OYIuETaoHnuZecfPTOB6LZCkkoFAAnvTeS5Vc4/UBK32aMrQUR6oy7lPJHBj2RpxJIO1dXCSKFtYU68qBumUYKXRTN6FA1Uj0T8zF7AoD83Afy+hPfvf2lQFWrRlbOkTCdGQZ9xqY+BZaNwh/m9MRRnv0jgjlB5qw/RAZnD6qUvjD5DpP5Q+L1FUQq1f2GZnRIIKO/mCyalNnHGfIRK5+MDhHKMPOYWmuBuZ/C7DoA+XygWgE49TngLX/3H15D7OKVrDTlAcWdCxItjHx85nTbRKBToaE4SWR2tlIrsqFSgjSYToxlUH6T6hcp0G1PWtWZ8mHQrtiEN1vBpKDEYu6MZ1nFK5e/+reuATjqlbdcys0eQqQ1r/reTM8MdR4nQFYy30FOVVGUDHpQnhirnuOvSTY5Y+JjUsZk/hAij3lEkw4JZMqHZOKqQnLukVF3VQMEFcLUnV/atHX3i48sHwaIh0bjHmDgAA95Tlszf0IKxTN4igPfqKtWmTKadEg+jFJ6FkDX8sb6P+nu5a9tKD1LpR+q9oTiKWl/poeukQ4hFWK+D7R4huNN/wnfX5wIjVZejRl1g4Ns+VUfOou53n+C77YF5C0m2mqrmVTAgPmptNbEqlfVHYXuxLiGSa6q7rT2zIYnaEaH5JBHqwJ2bk0xyl514pE7fgyAC7tis33FuuMGdh5FdT5MLLsDGEMJjiQ161qesnmrTIxVqNJ8DU3XLSN9TqN+mbtTWXHZz/Ow6tEulKG5WCZHUvYECMoyl2mffZiTtAEu68EvEcL6+30D12/2ffo98P222O8Rcu3S4HyRwlocTuP5WHtCpMwjTOccjZwTSNseIA/voexj1S/SxlBRJvnj1JCkQliDn9d17lBG3QL8IfEkIVPgwdmvPPqZn4is0UFfeAA8twcAPJ9cR+xiO57boJ57m3mCZnTIALV4jyRM5wRp0G2P6p1c6BQvUM0JUtsT/tLUk3Mv4FFabGcUruO1BF4gdOKsZ+C6bsvv/AEQsoZ5Hu7qkq8R1OsJVFortUTN6FAMqX2nGV3RtepR6JbJ0xNoyUmGfMTq8H1CbJwUP++CtSs4d4hQzO/Hb6XQcSnYxTXB5ha58Mc02twTNBfLIlDNK4SrlttBxY+lZUw9QR7tib3TVD4kz2d4D7NUeEqZ7/rEstdQ8C7lfbZ/v0XhAlwlw9MIrasrJ7OluK4YTD9SPWUoQ3eSm4oMFylDZmcn3K8JVAKdhlqUIAlTJcijPap3psnUrNEhvkmGUSAiXfqCC3z+6t6rP7gKSuwpIKwLmI8PVT7DxBWFUJUpT3y4yuWbQBdUGYfCRUrbZ+JOEy/L+N5Kv8QfDDtZxTDEazQnolE06VA1RDcyfgohY6O+z7affPTOFznV8T3YS4qFLvDxkM6E6dHSaHNP0KRD/Pgn8HCdPQ/6EUVzsawaoo8J+MyjVqGLWGQvPsQVgDL/YiAE4/4xG11GmhKoHsqc/Z/GdIgI4W8r+tBZ9LkScJhSFq1xqbHuNOjSMy3jmUAj6VDZpVJGGL1YKABuegHyOvBcfDWtNNrAqpcfNShTHvHTb2cZJuqemrLhnXtOwXvOG4LhSRtsmsY1a5gYNxfL5KBA+WkSwF6Hsk+XrxzbCAAb+BHl4pTm2HlEcdeaYhZqVIJghSJxDpLcKlR5G632JExgsoyUfmRMolUT9VQrHv8mVIJ3nTsCV507BK22zz1C1CZIoWt5o2jSoaQwEXFULWxYPvnCRsoY7CAWqZ78mgp0mqaoBLXs7k4TOhQcBjftUDirfxpeu3YStp8xDeeum4KJkgU0TaHLeqx4SKdswhZUQVV3GnTbk9a+TPkw+Lik3FYXFQTUsrqoT3dQQuzd4mif6n0LxkoQs6ZNOiSDRRlMlCi8fecIdHa6QIs+XL7nFEw7BGj0KJtUgTFUgiYdikNcxIKEfzf1XW9r4HvLbERuzDUFOkYDNMtEPMFijw7hhBcnv1eec4rvUwKHwhW7R2BZhweuiEpXIKVnAUyVgI+L7nikKJjiV9rtiZXXbY/45vx2lvGADwaEtlJC6QYRNw4urIgJcNjZVX8JdCbVOcofUpU5DeiQRRhMliw4d+0UnLtuAliJgu9SOGvVFJy3cQLGZyz+jDZqUYIkTAU6DbrtSZObTPnQErqEfAZlwqKE4TU0eEnTBgyD9nMFCCfACrlt0qFEJ2YKUuT58K8EONV519nDYLfixBfD0gBgMbjy3GHw8KYg2fg26VBMoKWeQAX5nAAXw7BEPwXCesTNNBJ/m+z4WjyBaZlFSodQsB2fQF+nC5ftHAEoUc75ucWfofCr20ZhTU8JZjy8OE4ymk06lK0Esn6LMZqKJeLHijLooYyxJUEMRl48DyVQuZVMd7d4okOUMhifobB38zhsWDkNfomW56aeS6FvWQku3jrGn8EQqTF06UcqhVH8UlX3wqVD4oh/wpZg5K1QrSUZk5NarHotZcoNWwyLZUh3BP0BihdgVXOogXOGeZSIe+daBNq0zOkeHQIopGx4z1kJZK5INd9I/HyhL5Zx7u9S2LC8BJdsGwXAyW5k5Re9A9Ig9A7bV07DpBOsCTQyGhPFaRwdqna2KjcYE+A4H6tKYkmr4zSkQ8jzJ2YoF/6epQ7POol2Ef7d8wi0dTpw6a4RmCxF1gQaST/SoBrDRrbHRPaqjKSW0FVIRSDQcrYZoys5e4LYZC6jbqmiLTw6hJGeos3g3Uh/FDfcYi4irgm8++xTsKQVE+QifWNKbbixUgiE4senKx2KJL8lEOuonJXgNKJDOMlCSrNn9RSct2EcWClOf0Lgc7gusGftJLx63QRfLY6vDKcItOJXxkogU5xa6q6lTIySKf9hvsc4NXoWHouibHBSKyJoRofkSPQLCvGUS+Adu4ah2ObhzlRFQVyZJDw14l3nnIIZjyaPJFMLdBpMPYEMpgKdR3tMZC/BFKrWCVJQoUCZSiBRpXqV4DSgQ5je0NPmwbt2nwJwcKFLvdLLfzdD4R07RqB/iQOOJ1kYq0WgTcucRtGhlCiQyto36VDM4lQZjuAHBHikB9Mbzls/DtvOmAI/jO4ogDTIdyisXTED+zePwdiMJSJEVYamSYfiNDqBoHt0cofwDPV4aUXfKn/OeaO8Adp1x2DWHp7FpJKohGuMS24Kn0zjAar+kQDlFE9X5bF/O4jvZ0BkZTG48pzh9C9rZDQmDYuMDgUewEzoGpI2scjoEH7OjEthbY8Db9uOsf/EpFbpBRiQGQpv2jIGG5eX+N4BLuuyyZwpteFKn+I9VFqcxzqBCrrtKTdbg4onDF9a7lBtWyBVpjUPTxD70GqjXYWyuwtMukxQ6vEEKRQnhsR78Uzt8ZIFF28ZhRXLZni6g2qsY59JcE2AQle3A2/dPsKjQbEM0SYdCmBmtFV0SHiAGoVObjESPzWtu0qqzJRgvtAhbIdNAQ6cM5x+7IkUDMDHtIlT0GIzHh1KhY5mJaFredOgalYj25PWFcr2iI+QRYckUSAzzWrSoWqFx8nsVInCtv4pOH/jGBDc7pi16T0CTIZjMxRet2ECzl6N2yWRPiUMgYknUMFUCRZhdEgRBTJVgpgbEcjDE5h6j3lCh1DYcfHr7TtO8fQGTHPIsOFVwPWCYqsHl+F2STexXTKEiRKoGmCqBHxsdeUjZb6h+JV2e2LlddtT7QnkqRA6Aq0ahCjyUALVi5QdGH7k3EWHMI1hSYsH79ozzNMbVHKQBpEaQeCdu05BT7tku6QKtb1MXpuqj2UwFej0j9drT1r7MuVDPCBPhqvR8jbpEHCqgolvr1k3AXtWi22PaYtfKoRrAltxu+SGcRjHybCMRuFYmXgCU8VJE+w8PEG97YnJqrknyP0UaC3vYapg3O0qXI5ygCqeYDY32iP9mfEIXHn2EE9r4NscU82dGnzya/k8Qc7zg1XhjO+tOMwG0o8o8lACU++hZBYxQZGKYqV/xN/UyXDxr0z9Z7JSKU4TOlTyCKxc4sKl23Dbo+Em9wS4xZ+x4K3bR2H1UpevK/Bu1NUolRKkoZY5QRKmAp1He9L6JMVoJMKgCcTcq6kSSHxzvUqQR3uMOip4OM3qRn4nUh9suPCsUVjTN83TGmqRwRBYNZ4agesIF28d5esK5Ts7ZW2SdHlNAm2qBAs4OpSdDBezOKZKoOGSTKlNHe2ZjZ1l+DlX7hnmh8xkrklogNfBAK48Z0gsiMX2CSgqqDI0TTokE0WEXjJcDLUogcSzRFGLEsTsZAQZQtGo3CGUsSmHwqa+abhw8yiQMJGtTvD1g5IF+zaOw7b+GZjkGaWqj0xBnmVMXj/P6VC1j9Zy96ZKsPjpENIfjP1fuv0UdHWVaor9y4A9h+sI7Z0uXLrzFEw6YWpEhJ416VDGupNaXoM5gKZA10E/pD6o3jlBHe3Jmw5htKet4MO7d+O2x9pCnyrwMKpL+JZKcZ9A2HGRDszwfBWH2aRDUbmJzAEMlKBG+qE0cQucDokjDymcu3oCXrMOtz0mUhfqRLhd8uw1le2SlQQ5leQ36VDcQEpQ3hIZQlcJYoxGU3FiPD+jjOmcII/2pMlR1e8i9CPIDMBjT965axislvRtj7WCb5ds8fneAlxniA9Vkw7JjWiSeFRTcclKsKZA10E/pKq5QOkQdhceebi83YHLduC2RzzaMI/4Txx8gzweq75jFPo7XSiFC2Myb6xS5qo+btKhagUITZqUlqT61XQtrNJGuUuSv1ezbnlhqb4l21NrdCjM+9+3aQw29U/yIw+1LrowBMoq1n3miinYt3kMJqTbJVWSnwKVEtRSxuT1SiU1qSQc2xRFzpBj9UqwrifIg36kNXKe0yFsHj/yECe/Vj6xfxW4XyEAV549nLLG0KRD+vJEslaCDSxvLYKqcgsLhA5h9yD3X99Tgku2jIhtjwZ5/6YQRyha8KYto7Chdya+XVI16k06lBIijS6E6bok1XOqAQislhQmE09TBaujPbp0CCMxeOrDm7ecgp7uYNuj/EtzAdaNawLd3Q4/ZjG2XVI1UTdBI+lHGlSd1sj2BO/UWwnW9QSnGR3CE55bbB8O7BmKpyg0Gh6BgbOHgu2SkZeplKA6+CEg+7kun47CtMw8yh3SPxxXVwliFl+TQsUeyyhTiycwLRM8n7ZYFh55uPOMKThv/RiwnFIfsoA0CNcZXr9+AnafMVU5STpEmieo+l1EEXQF2tRaq57ncqIrH4pKVIotq1vxrRmH4yag2+B4b6b+U9WwtCqMBbqO9qjoED/y0CFw2Q488tDlWxgVw5Qr8B34rkKbB5fvGYap6EnSikHWz5+OQCV0aTD1BDKYKlid7ZErANcgRc26SrBY6VDQL3jk4VI88nDXEAA/8iT/2L8K4XbJy3fidkm/+nZJ6fgFDW/SIYHyHEDGx5SWJCysadVjA6FZZhbpUCgLYRfg/5HaiD9M3OFlMZ7ohtQDT2uwKeO8Hw+sesM6vNBiMvfUhyyI7ZIWbF81BW/YMM4jUXh8CrYN/2B7+R8L2x39JrGCXP4js3NJw9dA+hGDrkzl3B47q7N5h8iMGzZE3LRX0ahMI5ioTFl3UKVkgse/P0iS549FBowkGxApHzYVz4bhtAaP3uFJZYxvN0TgOf54XyA+w29vxKhL9HfB8xj9KU3a8O7dQ/zIQ3+GmF1vmgOwfdRmfOP9Vx9dBiVPUCPeJWGOC+6o5HsIgCsCfjmmUofHroe/iylE8HwVAYiMdWyYsfrIHoXK7yryEXteNeYy6MqeDpLyGqCiAIoHyla8HiUIezNcyQmOKOL3YeELAqIdFU4ufLxzBUvzggHgmZAovD7eMx0ILoZj+DhXd3qoMDYOLBEWXNzOCNBiiZu6uosurwmzOQvU5wdaLWlxeX3L2lygwKC71YNWm0GLxWBJKz7P4PLtw9pHHuaN8HZJpEE3XvZz3oVjUxaUXMI9wsiUxaNUQ5M2p0xj0xa4HuEnTuOZRfg83kSDmHEI71dUIDzLFMEv7S6PS2hnymEBDr7izZUN+1T8jG/jZPj/UHQqv+OKhkWCZ7iy8rENbi0NrbuOYVXJa5qCScqQ3l//o7hoR1+ehMrCJ8uonguEHdvo+AAj0xbY6KaDjkDhRCDFwGeKFgqk6MCOosfNdleLJ/5d8KC9gMLKoKtVXLvS0+rwb8Rn8PcFi8HyNpc3D/k6Cn570YeWQNC7W7i5h6VYJzAoFgSF4DcH2oEkWIEU8AHFv+MoBh84bTd26VcHXHNd8WRoibF54T0EnpBMFHwu4B7hSoIe5NSMxX83OmPxfKbpEuFZregZRybEda0nJmz+O1xzGJ2hvC+HJ0S5kUmLKwoqFP4eveXYtDhvGU/GwHc4rngfNqnkCMVDJeMeOFC47jYxznHPkhAiXdmLQqNMNQVqpCfg2g8wXaLw5s1DcOWuV8D3KLQXPSgQBstaxUAua/W4hWst+FBEBSEArVwBANptvOFbcHKhOcH/uWwGR4kHchoqXJVwlAUlMBehsIQeio9S4F1cYcoqFKoCtHZVVGGWge3yxsVFn7x/w/8HfxEiB1DAf1vCg3W0iJ/1dgWKE/YbN8+B1JQrSnxQYA+E6Q5+id7YEwI/GWzcx+gUKlLJIXy+hF56aNri7R2aEt4IlQ1p3Jf+Yyn80xNd0FpIOUG7QXRIPgdooBJgB6CF/9Zz3XDRhhH4vf3P8SgK/xN2flQgY8Ia0iUCLLAqnNmqNF2G8hVjYaFI+DI6n0gI0JxLugLYzNBzpqFMNRFB/7LyfWXiYwWF1NfgMPKFpXngAAC6CsJzLgmULKZUYcwR31FgALYPt3xtJXzrJ518Eh8bx1miQ3ZNmqWrjYrn8Nscn8Lvf3Uz/PNPl8Ltl/2YpxOXpgqcEkVHoSyTUeEMJnrhsM1X4ZxPiBny4B9J4y4uj6691TElCzxofNYA3PLjVVEnhwtw3efXwbH/XAq9na7Y9CNTPt1gS9qcIDScSWBAIOY3JQ8ooeoojXAWZyiEQX9XCe7/4TJ409274dFfdkCxs8Q7IRqOTIbs6hifJhoMbpjCP0G4NQwrC/kkUOxy4dGft8ObbtoM93+/G1YuFfM2A8ejv0algexjUVRxV0QdSoDACVRvhws/HmqDt9y9B77w6Eqw2h1ebeaR4E0sGODcANmt1enCF77VC5f89Vnw41daueVHj1BGmjxpGFYhk4pKFD+uLRkuihyUoLPo8ZDn+45tgQ/9343g4kTX9ssx+CYWLjAyhBNdt8DgQ0fWwG98dj0f685WPy78IVTyJBNuXdmL1p0oU3syXI5KgHFgjBtjzP2v/m0tXPb3O+HFiQJYra58mb+JBQG07la7B78Yt+HyWzfBx/+pH5Z1uHys+QKjobWWwlQJEqhWAK5piv5VNdikjKJu5IAeEFjR4cADT/fAxXfthoee7Qa7w+GdZcQRm5hT8NCsT8Be4sJDP+qEi27eAg881QUrOl0xltHBNFWCcHJRiwGWeBn14ZVzoAQIXHTpaXPh+bEWeMcXdsLffXuVmBdg/kvWVUFNzDlwjHCsrA4X7viXPrjsls3wwqkC9HS6fGzlVtyMtwuDmyhjKq/BbF1+MJZEU+Iap3qbgfdQNhjAZQTag+Su99+/CX7/vrNgBhe/Cl5zXjCPwfl+wYcSZfD7h86E99+zjoe124tM8P0UsTH2BDKYKkF8S6ShFjZSCTgdwv4isKzdg1sfOQPe9rld8OxIC1htwo02Mb+AWzWtdheeHS7A227ZAp/+1z5Y1uFxMfGCrBJhuVPaXYsM1ukJElGg+aUEyHhQ2Fd0uPDwz7vggjv3wD/9pAesDoe7WqMV4CYagjCnx1riwjee7IYLb94GDz/dCSuWuJUktyTCxQKpFTeUwTrpkHwSnJN70XZJqVZBzAuWtnowNG3DFYd2wM3/ugYoZmTSSgpwE7MPvgsO9xu0u3Dz11fCFbdv5nk+S9tcnnwnFU4d1KIEMiXTUDBxLlBUAGWz7BA1cCztMhlKgItmmMjVZvvwwa9v5GsGY8g5W5rzgrkAUh7s+zEf4Dc+twH+6NgaPjaY04NzuBhqEWjTMjVGh9QrwbU0QAVdxVE9x91cGAUSxxB+7rF+uOTuXfDUiTYeJWrOC2YPnO93uvDUy63wq3+zBT7/772wvFNkloYbiarGMk2edOUjyxDXQIf0KVAUpg0OBFjHJWUpgcgnp3y94NFfdsKb7toD9z7RF8wLFAlVTeQCsYsOwFriwH2P9cCbP7UVHn2hHfqWiAXLzLUalRKkwdQQS2mP4gXlZDiVZs1TOoRwPApdLS6/MOKaI9vgzx84k7tkYlW2ODaRH/gtlbg3o8WH//3VNXDNnZtgsmRBV6sv4vsyIZNNdmsRaNMyBnQo457gALU0QAVd75FBhxCeT/muL9y+eOM/nwlXfXE7DOHNjC0GF0s3kQme0tDqwXDJgqvv2gQ3/sNqWNLi876PUc+UtZ0Y5hEdqo0CRaEr0LWUSVOCABgOxT99HQ4ce7IXLr5rDzz2iw6wg3lBpltuQgmenoIpDZ0OPPZ8O1z8qa1w7LEe6Fvi8P3GZb6vM1BJzBM6pJ8KMd/oUMy94mZuAr3tLvxoqBXefPduOPRoP58XIJopFObgfRakMB/6dh+85Zat8KNXWkQKs3QhMgx7Kha75ikdyk6FSFrheUqH0ArhwJRTq49vgQ99bSP4zdRqY4gUZh/8gg8fOrYWfuPvN/DV3M6WRApzlYeO/GCB0CH1HWG1YI7pECoBDh6m2y5tdeEvH14Dl2Nq9aTdTK3WBOf7bS68OGHDO/9uC/zVA2fwhS3LqpyRlE5nVUKQgjmkQ7WlQsxzOsTTcRmB/g4Hvv70UrjoM3vg4WZqdSoqKcwOPPzTJXDxp7bD1/+rm1/H5DFxHIq2VV9AdCj7jrAQeXC4BifQVQZIWCEMz+EmmxfGWuDtX9gJd3z7jOaWSwk436fAk9nueKgf3nHbVnhhtAjL2qMpzBGOL8MCpUN6d4TVgnlAhxA4L2gvePwMn9/5ylnwB1/ZzNN1qd1MoUCEKcwuYfAHR9fD+4+s532FZzXJJ7s1eAITzDId0r8jLOoJopjndIgPcrBJY1mHA7d8exVPrX5utJlaHaYwP3eqCG+7bSvc+vAKvmVRpDDLFrciNEB3kjuf6VB5P4CptV6AdCjkuCs6Hfi350Rq9Td+fHqmVldSmB34xlNL4cJbtsO/PbNEbFlMppnLxnqx0KFYKoSpEpiglrp1y2gFHSoP8dTqNhdOTNnwzkM74JMPnV6p1dEU5r9+YBVccecWfv4nnp2K6SUcWn0awNQTmGAW6FB9x6LI1gjm0zpBYrEsBHLbVtvnp0F/4B83wvu+vBXG8YhRPJ5lEe8243y/xePf+puHNsEHvnIm7wPsiwrfV0x2pZPcGifGUq8SOVUrSbG1Jt0RGMhg/ceiLEA6hAhXh5d3OPD5x1bAJXfthqdOtvEYePS8+8UC/Cb8tv96pQ0u+fR2+NwjffzbeV9UWzK5J1iEdCi/Y1F0oUttYhqtqFx3P6iiMp5aHeQR4dGMF9+5B7759FKAgreo0ie4shc9+OaPu+HiW7fDY5jC3OlkpDBnWHcTq5wWItVFg+iQXAFCdyT9SIU0LlA6hAi3XL40UYCXRluA2P6i2m/Mz1u1fHjpVBFeGi/A0nbk+4kBM7Hui4gOiWQ4XaEOYZLOmlfdJkqZNokr/67yEP5tyqWwtmsGLtpwCqBkla8RWgzgVyKVLLho8yis7S7xb1UaVJW1rjJwsslyjXOC1LFNjICJ7GnIq9oDlAtr0o9aUEvdumXSlCDxcXjZBgrFnpWTsKKrxC97qMXjzlfgt+A3reguwe5VUzDlUHHBiFYfRaRT+/mFs1imlwynK3QqpcnTy+ThCWLWS1yQgTTogvWnACw/kue+eMBz920fLtg0wsOdqbcam1j3BU6H9JLhTIQuqgQm7kuGWcodwvAg3im278xRAI+WL3xbTOCX2LkU9q8f4/etlcO9WnQxYdkWER3ST4arRQlMYOplTNqTMsgoGNMehU09M7CjbxLAwbMtF98+MnG5NoUdK6dgU+8MTLt4XWoGZ5dbJfHTNMVJQjm2ug+moBauGiljngxnKqgyLzCPJsZ4Zee0a8F5a0ehvR2PXVSnRy1k4DCg1W9rd+G8M8dgysVbICM5zmlCajIxjiHCpUyVQErD8l8sM0+GM7G8C4UOEQYXrh85bc5UuWDTaOJScQ2rbqIEus8mmFUFkQp0FafG6FDj7wirBaZexkQpE32LE8K+Dhdev3oMoGwVFydCGvSGtRM88Q3XAirdoaEEKm6jGi8ZdAXaqNIAKiVIgfpkOJ1KTQV1ntEhFIgph8DZK8ZhXc80v3o1vPF8MYLfxOgSWLtsGvasmgjWA2K3VYjPPo3oUH3JcCaWdx7SIRQIvK51L0Z/cBP4aXABB//Ggg97N4xx70erZoEankCX4kh5vIaSxdBYOlR/MlwtSmACUy9j0B482wYzIfetGxGXR6vetYjADzD0KOzbMAathWDNQ1egU6GhOEkox1b3wRRo0qHq06ENBEilqPGfK75yjukQNmvapbChZxrO7Z8AcBZX+oMKeJw5hkPPOWMCNiyb5n3Ah8hUCUzKSOuu0RNI31t7dIgqd/c00PLOBzqE+TGY/vC61WPQgRfxxSaEixc4rPitHZ0uvHbthEiLCOcBpkogNZYKwTZRmBBpnkApn4mxy4gOpW8Bmg0lMEGO7SGB2dt/5giwRbjwlQWcClywcTS4iCqCWpRAxW1MKKWuQBtVGiCFDkXmACkn/MqQR5qCStMbnDuEfY0hQDz24/w1o0A4DVh8q78q4LcSh8AbzxyDZe0Oz4OKyZ+pEphY93lGhxKT4EAJqtyIoivzVgIT91WHUgr6Y8GuvglYv2wKGKcBSnlZdODhUIfC+t5p2LVyCqZKERqkMkoqalOL9zBRmKz2IJTymU2HqqNASrMxC0pggjrag3o74xE4f+0ov9ZzrsKfmKFZOWF5doHfTIs+nL9+DGYw/UPWn6aeQG6VxE9NDIyuQBtVGiDxoZJUiEA9tTpEXmm6VcgoI9Na3UhSVt3BQKDQ4X1jF5x5as7Cn+IAWjygaw4v9PAI7N80Ci24BqJt+DIE2sS6zwM6lJIKsTjpkLD+FNZ1T8OrV47zFOFyFGQWUD6Tp8OBZ4db4OmhVrA6xbWvs+kN+IYYh8KrV03AuqUlmMljl1gUut7DRGHKBi45UJEf6HqPwKhmp0LIUAf9qILmgkUqDNoThj9fs2ocuvC+YRz49NpzQ/maoTYX7nl0Bey7axfsu3MXfPY7K4G2uLPqDfCbcZdYV6cDr1o9AZO4DpK2S0xXoHUGyqTDdQXaqNIKC8lIhVh8dIgPPCOC/lA2KzfIlK1+uwMvTBTg2qNb4T1Ht8HotM3j8L99fDMcOLwNfjZaBKvDnTVvwONelMGFm0aDeVCGZJoqgYl1nyM6pJkKsQjoUNDBGPLraXVh75oRTn8aHf7kVh+5fpsDhx/rh713nA2Hv78CetodsC3gdxngzTb3PtkL++7YDXc/0j9r3iDMDt27fgx6yidBK8Y6i36k6Y6u4pgoTFZ7gvleFoOpVoC0gguZDoHI9Jx2KGxdPgmbe6eAcf4v76N6EZ5Filb/eW71t8G1X94KQ1M29OL9ZcEZnHhgFV77ise4j03b8FvHN8NV92yDZ9AbtDd2biCyQyls7p2GrX1TlbSIvD1BmuCY9H8D6FDKhhjZRGNhL5Zh5iNOgM9fMwJW0ePnZDYCodXHk9gOPbYC9gVWf1mbA0WLVY4hjLwelcC2GPcGx5/qhf1/twc++x+NnxtgH1itrgiHBgEBsSSYkRyoa9Wjllq3zCzSoYwNMQqTL3NVBhNRtfuqTE6URiP5HoMQKUZZCjbARbj7qwHZn+IiacIt9wvjguu/N7T6mG/kSyI9ke8R3kBc6jE2Y8FvHz+Le4NnG+kN+KSIwEUbR6GAJ2IEgh9TAuXYyoxkRsxft8ws0SHKwhZpf2QKZkMJTBBpD/615FFY1TnTkPBnOcLT6sI93+uHvZ85Bw4/jlzfrVh9zT5GJRDewIHjT/bC3tsb5w14CBjDoavHYVWXA6VIUiAqQWaCiK5ApyKoxMQha/ZlFp3jHsBcCQL1lDViNpRA5gUyPEEY/nzVynHoXTIjDr8yUSYFYhGeyQJc+6Vt8J5j2wKuLzbZx+L7mQMn+hbr5d6g3YWxkgW/fWwzHLgn/0gRdwAehd6uErxq9XglO7TczpSxjtKbGDIE2sS6N5gOlSfB5koQ4YlVAqmQljnMHcJXo0BdiIdfYfgz07RloyrCE1r9NgcKNuMH7wokOiRTCSplyt6gI4gU3b4b7v5OvpEi3hcWgws3jvL3lYcpaOdipkOxKFBtSqAS9llQAgNg1KWr6MH5q0f4jqh6wp9VEZ4vb4drj4dWX3D9agWrRQkEYt5gJv9IEe8Ll8L5Z45BV0vijoSIEmTajAVIh6rCoOZKMP/pEIb7cPPLluWTsH05Hn5V+9mfsQjP9/ph351nc66PacWxCE+UHsToRASZniDOFSpzAxeOP9EL+3OaG3CL71DYvmIKtvRN8b6KhYcXKx3id4RJ+Ji5EsxvOoT8H7f+vXHNKBRakZennowpRSzCM1EEtPrvvRetfkHE9THCIy+aYEG1eIJKmfBOAz43wEjRsSBSNFL7ugHWju3Hvnnj+jHeV1X5UYuRDonbYRUDrjOR0cUc0yFOcXHJf90p4FuhDBGP8KyEvXedA4efWAE9bS4UbTG3iFn8TNSiBHHg/CIWKcJ1g0fqXDdgBC7cMMr7Skp3FiEdSk2GM1eC+UeH0L1jaG9lRwleu3KMu3rd7M+qCM+x7fAebvVt6G2LxPWTk/s0apMTHeJzg+Ae5Mq6wWY4cKi2SBHvE5fCa1ePw8olDpRUXnKR0aGMZLhaQqTziw4J/m/Duf3jsLJ7Wvvs/6jVP4xx/c+eK6x+uwOF6GpumetrWvWgexK8SPpPuVepfk90bsBzimqIFGHzfZfAyp4SnIuHZmF2qKWY9i4iOqSVDGfuCVIwy3QIBxYT4PZj9qfFMnPuYxEejOsf3w7X3rc9ZvWV0RATJZBLt/72vigwpye6boCRomOb4apDQU4Rpn1r7DfgO+MsH/ZvGK0cm6gcL9GAhb5YVq0AMQtVgbkSzAM6FNx4jmf/712DZ/+nH30Yi/B8fyXsu1tY/aocHkUfiZ9reoJY8MGgTPnl8jLRdQNcRd5/2x7t/QbhHQJ4Uh6/QyCcL2UogdDahZk7ZJAMt/DoUHj2/1nLpmHX8gnl4bdlrt+G+fpFbvXfe18Y4RFRI+luLV1vpnquAXSIW+WYN4hEijJyisL06F39U3DW8hmeOVsOh2p4grISZCpMiOBBrf7JKBMzKBnPRn5tnAxn7gnmjg6F4c/zVo9AK4YqJYdfxSI8P+iHvXdjhKdfRHhCrp/HCnbaIOdMh0Jwb2AHOUU/6IW9t+1OjRSF4VDsq/PWYjg0cVqehhIstMUy9clwCSWKwlwJ5oYO8cEgDPatxfBnXBHLcX20+sj179sO77lvBwxNF+IRnnI/pEhwvZ6gQXSo7A1YkFM0Y4ucokNbM3ef7duAh2ZhOLRGepaHVY/KYFV9Cu8hfU7taeInw2m7rvlPh/BT8PTj/g4HfmXVaIz+xCI8j6+EvZ97VWD1gwiPaq2gkUrQIDpU9gbldYNoTtGKqt1nggZZ8CvrxqF/iSO/UE/DEywUOoRzAEd0UgYfk3y0uSeYPToUpj/s6RuHNd149r/QdRR+tPrPTxbh2nt3wLX3JyI8oafQtepR6JZJs44NokPcG5TXDTwYm7akkSL+nEthzdJp2HPGZCQtwswTLJDoEE+KGQtmOpWLYxvqCWaHDuEpyLgAhru/mO3zv2Ncm+/S+sFK2Pf5c+Hwk/18EUmawxOzyAk00hM0kA6F3yQiRWIv8vEnlsF+nBtETqbAvmIFH84/c1TsD8DTImQdkiknKWMdpTcyK5JWd/10iAVjOIYKMCz+kfjIzI+roDZP0NiN9hjTbi/6sH+t2Pzegru00OrftwPee3+C6/O2KD5Y16rn7QnK7zWzvFqCWl43oJGcIrEXGU+maOlw+Ir5/vWjvA/5+kCN7ZmfqdQ43JgIRIcpAHuJEEt4yORHNlwJFKhT6PDb8BrQtUtw99cYEMuHQ0/0w94vCKuP+fpKqy9Dne2JK4emQKdplMG4KC1tUEdlL7IDx3+wDPbdthvu+o9+IBaD16wZh7Vd4kpV3uw6lGBeRYdwbk8tlPiXKGPwDKdAYYL8rCpBY+gQhj8nHAvesmEIxgHg1+7dLaw+Zm7Gcngk1GY+eYI6hK68OJXmmYLvL+9FDjJMrzu2Cd79+e0w7BJ4y5ZTMFGKhENrVIL5tViGM30eAH3GJpb1Q95H2Avh4JcZUfCXKENKdmgyvAiYahxMJ2RqL60LFTB4OHlnm7SOwIcrrDWnPwUfTk4V4E1feDV8/+VO6Osoge8nMjcR4YDG3quoX9kP6e3R+gZV3WEbRUw3vktXa1wyykTG2vWhfDLFvU8ug/96ZQ/s6Z+AjuQBwkn5CJHRHvwEnoguG2tlHRkyKOmWcj8l21Mea+R0qAP2D23iuY+DZUdFQWDWlUCBGoQOO7rN9uHYj/rAIgxWdJQiKcuZzjgdNbRHu0yaEqgkJEPoVEZCbmhwJ5vYytnX4cDzI0X42VALnweot5CaKWVWkM1IoFORojjcRjOgzHmcEmo96fv+KFC+6B2XjgVMh3BzClquVtybG8vXT/KeiMJHgc/pPluuQ1F3tXmJyHOijKqKWaJDoUvEPivaDDpaFMKfR3tU3yrtr+Bhrf5JDGq8DBOy7o/6UHySnlgOPyUEniG2jTSo2jzOqhIEXx7rXIWAaggdKoE8hydFCZK/mk9KEBMMA8VJCoRS6eO/EKvlKRmqdbRnzqJDjDFCLfy2Z05MLvkphcFBF4B9hyeNqHb1zboSKKDUftUvUgYvrYwuGtmelE/SFmiVoEdRpfCKQg1oz5wslqGMU5sRwr4DDw6K5VFGrAfEJDjlM2dVCQIXIOt01UDkqQQyLzCfPEEe9CNPJcijPapxlRqxOugQ53iMuIw8gFVzBaCMPeSXSqNALAsIq8p/qrYkGg1IYD4ulonObdIhqZDV4glMywTPzyIdwvi/xTxnlBbch4QCHDxIT94y+CIQ8iApFBkwknq4wex6ghTMhicwQSPbk2Ydq62TXKAVzCZXT5BWmbJ/RKFZoUOM+cQq4DLYgye/csuLKPvoAcJdYYeDM/lEk7Rc0mx4giYdSh2PPOhHFFX0T6E5aQJdS5nyRzZyZ5mg+YwylHWAfxFZcPiH9Vz3x93UbvkBULqGuS6mx1S2S1bHhipqW9bflJNUJeX5YplhmXKUNlmfsn2qX6S11aCM6tlGtieleZXfVa1OyhF7LKNM+deadcf6WLNM8JjQH1P5yHqe+YTalPn+815patfwN24fQdlHIWcwcMQavv1jI4yQe8Au4tv9dBcQYFYnxiloJP2oBY1sj6ruNDOubI9Bn5pa9Tra0xA6RMAndgHnfPdw4R84gglwTFj5HU9w9bEY3M6c0iRgoJSrYAbFQcyqEjTpULzPE2jSIVX/oCxbvleaJJTcHpX5ig1AjTh6wOv53RvvooXie9n0pAdBmmhsgbhJhwSqaJiiY5p0KNFfc0CHGPNIsdVijvPZE//wyffBwIAFR4962LAKzxdegFgt7CPMK02IhOk4K0vFrHoCA9cdIs91AhM06ZDETUWg7J+K3qhsSGVsFe8IJxOEEOa5E+DTj3DOsmNHucqKAgwO+jBwhJ64afBH4Pm3kbY2imGjqreoGtykQ6d17pBaGAPkQc+0ZC/6Qu6qfVJspcxnt534x5t+BAMDmP1Qlut4lbgafOONZNWJlp5pmHmcULKSuS7yp8gBWhF9bNKhhHsP/92kQ0rZ4DJZ7qi46c6QJ/PoEEZ+LOIz/5ctVtvuF89uGYbBG1GeJR6AW3DC4MknyYu3/MlJRsgNYBUiNCipWSlo0iE5mnQogUSHKPunYmdUOiIVT1zWpQVCwLrhxXs/ehJlOyr8MdISw5EjFhw44PX+7p8ehWLrlWx6wuORIVncOK1FSU3P0PAoal4nkL2jkRNRhTETlq7pCZR9n4cnUI0rwseJb5vFnNKXTnz15oEwyJOhggECKrR8xOlnXsu3GWNrwcP9QlEqFPsC9YfOhRIkmib9d+Vbk31SQR6K01SCxiqBbKw59bEpMPJzZnmvP3G8+yWAOPUJoTgcF6nQTnLik3/xC/Dc9xHLQg+A+WwJkVD5rAiadEiOJh1KIDc6hHsdGRDq+YS978TxT/4CBqqpT7oCII4e8ODgQfvkrX/+APO8D5LWNtxF4FUPXHOxLIakYJ/mO8vKSOP3pqvMseeTuUPMo8UWi/nsgyfvu+kB2H/QDmP+MqiaVUGwQLbs9278NC22/Hd/atwFQu1qetCMDlWhuVhWzX9SGGfd0SHmu7TYYfulmb89cf/NvxNd8FIhWwFw4eDgQf5c7xA9DIXiAJuacIEQtRKYfGRDJ8ZB5fNlYmySaBcijzJafWwWkpQS+yqFL39EXP4a0R7GXKvYajPXOfrKOUuu5i8cHMQ3qd7GoaMAfM8Yf/rgjVbPSXIPLRavZNNTeKZoQekJ5o0SBFZovigBb04zOmQkHwo9ivzcIcXWArilL50YXnINPDjoiRdU4v0qyCfBVSDi2sDBQW+4l13DXOcIaW0voNYpJ8axlb8EZn1i3NhjGIUpUdgSWT/Mp+2VMTNoNhGV2tCqOVA49pp1m7WH4VG+pKWtwDz3iKnwIzQVIFgkQyo0OOgO9fjXMLf0adLWzg8UwrBTXMQ1HMusK4ECqqY2c4ek8l2Gqt9iApysw0AJVC8Kq+BpOgxIsc323dKnT+7pQMvvAiBdz7b8VU3TBxPBUELYsj/4s+sJg48D+JS5rgtAAoUIkcLBE4+Yb4BA/pZRv5RpoNGQfG0eMf/yNxlQHJNnua3JYd3ChJ5WjVMCsboyuL7pnIB/r6wBzCX8HB884YF+4MSX/+pmQdO5dqR9XRX0PUBFZ8TR0gcZHfrUn97MgLyVEfIsaW3Dg4WQe8kT6JSWNqGLmc9V0Nxon4CuN1M9hzClLLG6Miy8ad3J9qDVx9TmQpvNKH2WUPJWLvwHD4Y3HRkJP6IGBQj0cpD4uE4w9Df/6+swM/NG5nlfJC1tFrFwBY65zVTqNCnThKqKPOiZVvMyBDphu6TIY07ArTpzUbZ4Xr/vfpFR942vfPnjX+dxfpHdaSz8Mf2qGZHNBb3X/59fY773EWLZ69j0FM/HAMLTJ8RhpFkOKunuVJ8k+XmTDiWgS+lUz8XGKoPahMifDjFu9QmxaKEVfM9/Dih8+OTRjx3ir4zIXq2o1QNUgDtrMHcIj1e5+X8emrG91zLH+QTY9jhfPeZUnXn8TPZQ5ZSWLWFSMp+roEmHEtD1HqrnYuaxFk9QDx1iKPiYuEYwoQ2oNc485xPTvvtaLvyc8jCStsKri7TPN0ewaowFe97/ZztpAW5gHjtA7EIHc0oAnhumUgivkGnhzSe55p4g5R26VjQK0zLJ5/OY5NbSnsyxkLjvzDKSB6q+t+w+hLXn2xItC6wiMMedIBYc8XzyieEv/+UTeVn9KPJVAN5HXDMpplPjP/uu/4vNnuv/JjD/amJZ65EKcWXweXapuIdTbL+Mt6VJh+QGyFTBJHJbRlLZVHXH6siNDqHA4/gjv8cL3Cg/tYEH1b2fMUIPW4x85pWjH/2JEHzcsz4gZCZH5K8AIdBN4QaEYPNxz3Uf7Yai8zZC/APA2H5i2z1c5j0XGEZQfX4OMUaYsGMCheDNy54/5DknkAlMI4UuzVovjhCpiDvzk8dReIOxJZTww0csm5/G6bvOMAPrQUr8Ix7Qrw0f/Rie2yN4Pu7hjWxjzBONU4CYIuwkPLs0QO/vfmyVb5f2Et+/EHzvDQBkPQHSDXhQHbbI94HhdS7l87kjUqllpQTM6VDKe1Lf20BrbVo3/4Q626PVx5qegA8o3jSJYXox5eRMx/dHgMHPCLH+HSj5JiMtD508PPhiWW7Q4uNBDQ0S/BCNV4AyGIEjRykcPQqxycvBg3bvKWsTlLztrEB2g+NtBUI2AJB+YGwp+F53ZYFtNuYEgRLIhGA2PIH0vXUKdJqXCdEQOoSpMnQEGD2FlzEyYM9Qav+QsdLjwKynTr7c/rRYvQ2A1h4GMBW/5rCmKf4/3VxFJvjmfzMAAAAASUVORK5CYII=",
}


def escrever_icones(saida):
    import base64
    (saida / "favicon.svg").write_text(FAVICON_SVG, encoding="utf-8")
    for n, dados in ICONES_PNG.items():
        (saida / f"icone-{n}.png").write_bytes(base64.b64decode(dados))
    (saida / "manifest.webmanifest").write_text(
        '{"name":"Meus feeds","short_name":"Meus feeds","start_url":"index.html","display":"standalone",'
        '"background_color":"#f6f5f1","theme_color":"#16215a",'
        '"icons":[{"src":"icone-192.png","sizes":"192x192","type":"image/png"},'
        '{"src":"icone-180.png","sizes":"180x180","type":"image/png"}]}', encoding="utf-8")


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
            + ("<span class='selo-novo'>NOVO HOJE</span>" if e.get("novo") else "") + "</div></div>")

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
                if d and rotulo == "Inscrições" and not d[1]:
                    # data solta: e o inicio (ou nao da para saber), nao o prazo final
                    extra = (f"<span class='prazo nd'>início em {data_br(d[0])} · fim não identificado</span>")
                else:
                    extra = selo_prazo(d[0], "em" if prova else "até", "já passou" if prova else "encerrado") if d else ""
                linhas.append(f"<tr><td>{esc(rotulo)}</td><td>{esc(campos[rotulo])}<br>{extra}</td></tr>")
        if linhas:
            meio.append("<div class='secao'><h2>Datas importantes</h2><table class='datas'>"
                        + "".join(linhas) + "</table></div>")
        info = []
        for rotulo, valor in campos.items():
            if rotulo in DATAS or rotulo == "Temas da prova":
                continue
            if isinstance(valor, str) and (len(valor.strip(" .:")) < 4 or valor.rstrip().endswith(":")):
                continue                     # campo que veio vazio ("Pré-Requisitos:")
            valor_html = ("<ul>" + "".join(f"<li>{esc(v)}</li>" for v in valor) + "</ul>"
                          if isinstance(valor, list) else esc(valor))
            if rotulo == "Remuneração" and e.get("salario_brl"):
                valor_html += (f"<br><b class='salario-brl'>{esc(e['salario_brl'])}</b> "
                               "<span class='pts'>(câmbio do BCE, aproximado)</span>")
            if rotulo == "Documentos pedidos" and isinstance(valor, str):
                valor_html = "<ul class='docs'>" + "".join(f"<li>{esc(v.strip())}</li>" for v in valor.split(";")) + "</ul>"
            info.append(f"<dt>{esc(rotulo)}</dt><dd>{valor_html}</dd>")
        if info:
            meio.append("<div class='secao'><h2>Sobre a vaga</h2><dl>" + "".join(info) + "</dl></div>")
        temas = campos.get("Temas da prova") if e["aba"] in ("concursos", "farmacia", "acompanhando") else None
        if temas:
            lista = temas if isinstance(temas, list) else [t.strip(" .") for t in re.split(r";|\n", temas) if t.strip(" .")]
            lista = [t for t in lista if not resumir.frase_de_regra(t)]  # tira "a prova tera 50 minutos..."
            if lista:
                meio.append("<div class='secao'><h2>Temas da prova</h2><ul class='temas'>"
                            + "".join(f"<li>{esc(t)}</li>" for t in lista) + "</ul></div>")
    meio.append("<p class='legenda'>Extraído automaticamente da página e dos PDFs do edital. "
                "Confira sempre no edital oficial.</p>")
    corpo = (cabecalho("../", e["aba"], contagem, atualizado) + "<main>" + topo
             + f"<div class='grade'><div>{''.join(meio)}</div><aside class='lateral'>{''.join(lado)}</aside></div></main>")
    return pagina(titulo, corpo, raiz="../")


# ---------------------------------------------------------------- inicio

def _card_compacto(e):
    """Linha curta (aba Hoje): estrelas, titulo, fonte e prazo."""
    return (f"<div class='card compacto s{e['estrelas']}{' novo' if e.get('novo') else ''}' data-id='{e['guid']}'>"
            "<button class='ocultar' title='Tirar este item do site (neste navegador)'>✕</button>"
            f"<span class='estrelas' title='{e['pontos']} pontos'>{estrelas(e['estrelas'])}</span>"
            f"<h3><a href='e/{e['guid']}.html'>{esc(e['titulo'])}</a></h3>"
            f"<div class='meta'><span class='tag'>{esc(e['etiqueta'])}</span>"
            + selo_item(e) + "</div>"
            "</div>")


def _cargos_curto(cargos):
    """'PROFESSOR SUBSTITUTO - FÍSICA GERAL' -> 'Física geral'; junta os repetidos."""
    vistos = []
    for c in cargos:
        parte = c.split(" - ", 1)[-1] if " - " in c else c
        parte = parte.strip().capitalize()
        if parte not in vistos:
            vistos.append(parte)
    texto = " · ".join(vistos[:4]) + (f" · +{len(vistos) - 4}" if len(vistos) > 4 else "")
    return "Cargo: " + texto if len(vistos) == 1 else "Cargos: " + texto


def _selo_local(e):
    """Cidade e pais da vaga (pos-doc no exterior), se o resumo achou."""
    local = dict(resumir.campos_do_registro(e.get("registro") or {})).get("Local")
    return f"<span class='tag local'>📍 {esc(local[:60])}</span>" if isinstance(local, str) and local else ""


def _card(e):
    fim = e.get("fim") or 0
    return (f"<div class='card s{e['estrelas']}{' novo' if e.get('novo') else ''}' data-id='{e['guid']}' data-et='{esc(e['etiqueta'])}' "
            f"data-pts='{e['pontos']}' data-ord='{int(fim)}' data-visto='{int(e.get('visto') or 0)}'>"
            f"<div class='linha1'><span class='estrelas' title='{esc(e['ranking_nome'])} {esc(e['nivel'])}'>"
            f"{estrelas(e['estrelas'])}</span><span>{e['pontos']} pts</span>"
            + ("<span class='destaque'>DESTAQUE</span>" if e["estrelas"] == 5 else "")
            + ("<span class='selo-novo'>NOVO HOJE</span>" if e.get("novo") else "") + "</div>"
            "<button class='ocultar' title='Tirar este item do site (neste navegador)'>✕</button>"
            f"<h3><a href='e/{e['guid']}.html'>{esc(e['titulo'])}</a></h3>"
            f"<div class='meta'><span class='tag'>{esc(e['etiqueta'])}</span>"
            + selo_item(e) + _selo_local(e)
            + (f"<span class='tag salario' title='convertido pelo câmbio do BCE; valor bruto aproximado'>"
               f"{esc(e['salario_brl'])}</span>" if e.get("salario_brl") else "") + "</div>"
            + (f"<div class='cargos'>{esc(_cargos_curto(e['cargos']))}"
               + (f"<span class='pci-vagas'> · {esc(e['pci_vagas'])}</span>" if e.get("pci_vagas") else "")
               + "</div>" if e.get("cargos") else "")
            + (f"<div class='motivos' title='{esc('; '.join(e['motivos']))}'>{esc(' · '.join(e['motivos']))}</div>"
               if e.get("motivos") else "")
            + "</div>")


def _com_divisores(ordem, novos):
    """Cartoes com um divisor "Novos hoje" antes dos novos e "Anteriores" depois."""
    if not novos:
        return "".join(_card(e) for e in ordem)
    return (f"<div class='divisor novo-div'>Novos hoje · {novos}</div>"
            + "".join(_card(e) for e in ordem if e.get("novo"))
            + "<div class='divisor'>Anteriores</div>" + "".join(_card(e) for e in ordem if not e.get("novo")))


def _bloco_preparo(nome, prep):
    """Topo da subaba: contagem regressiva, programa, topicos para marcar, provas anteriores."""
    if not prep:
        return ""
    partes = []
    etapas = prep.get("etapas") or []
    proxima = next(((t, n) for t, n in etapas if (dia_de(t) - hoje()).days >= 0), None)
    if etapas and (proxima or len(etapas) > 1):
        if proxima:
            dias = (dia_de(proxima[0]) - hoje()).days
            grande = ("<b>Hoje</b>" if dias == 0 else f"<b>{dias}</b>") + \
                     f"<span>{'' if dias == 0 else ('dia até' if dias == 1 else 'dias até')}: {esc(proxima[1])}</span>"
            partes.append(f"<div class='contagem'>{grande}<small>{data_br(proxima[0])}</small></div>")
        else:
            partes.append(f"<div class='contagem sem'><b>✓</b><span>etapas com data já passaram</span>"
                          f"<small>última: {esc(etapas[-1][1])} ({data_br(etapas[-1][0])})</small></div>")
    elif prep.get("prova"):
        dias = (dia_de(prep["prova"]) - hoje()).days
        if dias > 0:
            grande = f"<b>{dias}</b><span>dia{'s' if dias != 1 else ''} até a prova</span>"
        elif dias == 0:
            grande = "<b>Hoje</b><span>é o dia da prova</span>"
        else:
            grande = f"<b>{-dias}</b><span>dia{'s' if dias != -1 else ''} desde a prova</span>"
        partes.append(f"<div class='contagem'>{grande}<small>{data_br(prep['prova'])}"
                      + (f" · {esc(prep['fonte_prova'])}" if prep.get("fonte_prova") else "") + "</small></div>")
    else:
        partes.append("<div class='contagem sem'><b>?</b><span>prova ainda sem data</span>"
                      "<small>ponha <code>prova</code> ou <code>etapas</code> no secret MEUS_SEGREDOS_2 "
                      "(bloco acompanhando)</small></div>")
    lado = []
    if len(etapas) > 1 or (etapas and proxima is None):
        lis = "".join(
            f"<li class='{'feita' if (dia_de(t) - hoje()).days < 0 else ('prox' if (t, n) == proxima else '')}'>"
            f"<span class='q'>{data_br(t)[:5]}</span> {esc(n)}</li>" for t, n in etapas)
        lado.append(f"<details class='etapas' open><summary>Calendário do concurso</summary><ol>{lis}</ol></details>")
    if url_segura(prep.get("programa")):
        lado.append(f"<a class='acao' href='{esc(prep['programa'])}'>Programa da prova ↗</a>")
    topicos = prep.get("topicos") or []
    if topicos:
        itens_ = "".join(
            f"<li><label><input type='checkbox' data-k='{hashlib.sha1((nome + t).encode()).hexdigest()[:10]}'>"
            f"<span>{esc(t)}</span></label></li>" for t in topicos)
        lado.append(f"<details class='topicos' open><summary>Tópicos do programa <span class='prog'>"
                    f"<span class='feitos'>0</span> de {len(topicos)} estudados</span>"
                    f"<span class='barra'><span></span></span></summary>"
                    + ("<p class='legenda'>Tirados automaticamente do programa; confira no PDF.</p>"
                       if prep.get("topicos_auto") else "")
                    + f"<ol>{itens_}</ol></details>")
    provas = prep.get("provas") or []
    if provas:
        linhas = "".join(f"<li><a href='{esc(l)}'>{esc(d)}</a><span class='pts'>{esc(o)} · {esc(str(a or ''))}"
                         + (f" · {esc(org)}" if org else "") + "</span></li>"
                         for d, o, a, org, l in provas if url_segura(l))
        lado.append(f"<details class='provas-ant'><summary>Provas anteriores com gabarito ({len(provas)})</summary>"
                    f"<ul>{linhas}</ul><p class='legenda'>Do acervo do PCI Concursos (busca: "
                    f"“{esc(prep.get('busca_provas', ''))}”).</p></details>")
    if not lado:
        lado.append("<p class='legenda'>Para a preparação completa, acrescente nesta linha (secret MEUS_SEGREDOS_2, bloco acompanhando): "
                    "<code>programa</code> (link do conteúdo programático), <code>topicos</code> (lista) e "
                    "<code>provas_pci</code> (ex.: \"professor física\").</p>")
    return f"<div class='preparo' data-c='{esc(nome)}'>" + partes[0] + "<div class='prep-lado'>" + "".join(lado) + "</div></div>"


def _painel_acompanhando(itens, preparo=None):
    """Uma subaba por concurso; dentro, os documentos em ordem cronologica (linha do tempo)."""
    aba = "acompanhando"
    preparo = preparo or {}
    intro = f"<p class='intro'>{INTRO[aba]}</p>" if aba in INTRO else ""
    if not itens and not preparo:
        return (f"<section class='painel' id='p-{aba}'>{intro}"
                "<p class='vazio'>Nenhum concurso acompanhado. Acrescente uma linha no secret MEUS_SEGREDOS_2 (bloco acompanhando).</p></section>")
    concursos = []
    for e in itens:
        if e["etiqueta"] not in concursos:
            concursos.append(e["etiqueta"])
    for nome in preparo:                # concurso ainda sem documentos tambem ganha subaba
        if nome not in concursos:
            concursos.append(nome)

    def quando(e):
        return e.get("publicado") or e.get("visto") or 0

    # abre na subaba do concurso com novidade mais recente
    com_novo = [e for e in itens if e.get("novo")]
    inicial = concursos.index(max(com_novo, key=quando)["etiqueta"]) if com_novo else 0
    botoes, paineis = [], []
    for i, nome in enumerate(concursos):
        docs = sorted((e for e in itens if e["etiqueta"] == nome), key=quando, reverse=True)   # ultimas primeiro
        novos = sum(1 for e in docs if e.get("novo"))
        ultimo = max((quando(e) for e in docs), default=0)
        botoes.append(f"<button class='subaba{' ativa' if i == inicial else ''}' data-c='{i}' role='tab'>"
                      f"{esc(nome)} <span class='n'>{len(docs)}</span>"
                      + (f"<span class='mais'>+{novos}</span>" if novos else "") + "</button>")
        linhas = []
        for e in docs:
            t = quando(e)
            rotulo = data_br(t) if t else "sem data"
            dica = "data do documento" if e.get("publicado") else "quando apareceu na página"
            linhas.append(f"<li><span class='quando' title='{dica}'>{rotulo}</span>{_card(e)}</li>")
        paineis.append(f"<div class='concurso{' ativo' if i == inicial else ''}' data-c='{i}'>"
                       + _bloco_preparo(nome, preparo.get(nome)) +
                       f"<div class='concurso-topo'><h2>{esc(nome)}</h2>"
                       f"<span class='qtd'>{len(docs)} documentos"
                       + (f" · último em {data_br(ultimo)}" if ultimo else "") + "</span>"
                       "<button class='inverter acao'>Mais antigos primeiro ↑</button></div>"
                       "<ol class='linha-tempo'>" + "".join(linhas) + "</ol></div>")
    return (f"<section class='painel' id='p-{aba}'>{intro}"
            "<div class='subabas' role='tablist'>" + "".join(botoes) + "</div>" + "".join(paineis) + "</section>")


def _painel_itens(aba, itens, quadro=""):
    if not itens:
        vazio = "<p class='vazio'>Nada aberto agora.</p>"
        return (f"<section class='painel' id='p-{aba}'><p class='intro'>{INTRO.get(aba, '')}</p>"
                + (_subpaginas([("Lista <span class='n'>0</span>", vazio), quadro]) if quadro else vazio)
                + "</section>")
    etiquetas = []
    for e in itens:
        if e["etiqueta"] not in etiquetas:
            etiquetas.append(e["etiqueta"])
    novos = sum(1 for e in itens if e.get("novo"))
    chips = [f"<button class='chip ativo' data-et=''>Todos <span class='n'>{len(itens)}</span></button>"]
    if novos:
        chips.append(f"<button class='chip' data-et='novo'>Novos hoje <span class='n'>{novos}</span></button>")
    if len(etiquetas) > 1:
        chips += [f"<button class='chip' data-et='{esc(t)}'>{esc(t)} "
                  f"<span class='n'>{sum(1 for e in itens if e['etiqueta'] == t)}</span></button>" for t in etiquetas]
    ordem = sorted(itens, key=lambda e: (not e.get("novo"), -e["pontos"], e.get("fim") or 9e12))
    intro = f"<p class='intro'>{INTRO[aba]}</p>" if aba in INTRO else ""
    lista_html = (f"<div class='ferramentas'>{''.join(chips)}</div>"
            "<div class='ferramentas'><input type='search' placeholder='Buscar instituição, área, cidade…'>"
            "<select><option value='novos'>Novos do dia, depois estrelas</option>"
            "<option value='pts'>Só por estrelas</option><option value='prazo'>Prazo mais próximo</option></select></div>"
            "<div class='lista'>" + _com_divisores(ordem, novos) + "</div>")
    if not quadro:
        return f"<section class='painel' id='p-{aba}'>{intro}{lista_html}</section>"
    return (f"<section class='painel' id='p-{aba}'>{intro}"
            + _subpaginas([(f"Lista <span class='n'>{len(itens)}</span>", lista_html), quadro]) + "</section>")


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
              "desde a última atualização, por seção, do mais ao menos afim</p></div>"]
    for aba in SECOES:
        itens = por_aba[aba]
        novos = sorted((e for e in itens if e.get("novo")), key=lambda e: (-e["pontos"], e.get("fim") or 9e12))
        ver = f"<a href='#{aba}'>ver todos ({len(itens)}) →</a>"
        if novos:
            partes.append(f"<div class='bloco'><div class='bloco-topo'><h2>{nomes[aba]}</h2>"
                          f"<span class='qtd'>{len(novos)} novo{'s' if len(novos) > 1 else ''}</span>{ver}</div>"
                          "<div class='lista-compacta'>" + "".join(_card_compacto(e) for e in novos)
                          + "</div></div>")
        else:
            partes.append(f"<div class='bloco'><div class='bloco-topo'><h2>{nomes[aba]}</h2>{ver}</div>"
                          "<div class='nada'>Nada novo hoje.</div></div>")
    # artigos da ultima noite
    if artigos and artigos[0].get("data"):
        dia = dia_de(artigos[0]["data"])
        lote = [a for a in artigos if a.get("data") and dia_de(a["data"]) == dia]
        partes.append(f"<div class='bloco'><div class='bloco-topo'><h2>Artigos do dia</h2>"
                      f"<span class='qtd'>{len(lote)}</span><a href='#artigos'>ver anteriores →</a></div>"
                      "<div class='lista'>" + "".join(_card_artigo(a, True) for a in lote) + "</div></div>")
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
    contagem["hoje_novos"] = 0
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
            + ("<span class='selo-novo'>NOVO HOJE</span>" if novo else "")
            + ("<span class='selo-grupo'>grupo seguido</span>" if a.get("_seguido") else "") + "</div>"
            f"<h3><a href='{esc(url_segura(a.get('link')))}'>{esc(titulo)}</a></h3>"
            + _autores_artigo(a)
            + f"<div class='motivos' style='white-space:normal'>{esc((a.get('descricao') or '')[:280])}</div></div>")


def _autores_artigo(a, mostrar=6):
    """Linha de autores (os primeiros e "+N"), tirada do resumo guardado do artigo."""
    m = re.search(r"<b>Autores:</b>\s*([^<]+)", a.get("descricao_html") or "")
    if not m:
        return ""
    texto = html.unescape(m.group(1)).strip()
    extra = 0
    mais = re.search(r"\s+e mais (\d+)$", texto)
    if mais:
        extra, texto = int(mais.group(1)), texto[:mais.start()]
    nomes = [n.strip() for n in texto.split(",") if n.strip()]
    extra += max(0, len(nomes) - mostrar)
    linha = ", ".join(nomes[:mostrar]) + (f" <span class='mais-aut'>+{extra}</span>" if extra else "")
    return f"<div class='autores' title='{esc(texto)}'>{esc(', '.join(nomes[:mostrar]))}" + \
           (f" <span class='mais-aut'>+{extra}</span>" if extra else "") + "</div>" if linha else ""


_MESES_CURTOS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def _rot_semana(w):
    return f"{w[8:10]}/{_MESES_CURTOS[int(w[5:7]) - 1]}/{w[2:4]}"


def _media_movel(vals, n=4):
    return [sum(vals[max(0, i - n + 1):i + 1]) / len(vals[max(0, i - n + 1):i + 1]) for i in range(len(vals))]


def _mini_grafico(serie):
    """Linha curta da tendencia semanal (media de 4 semanas). Com menos de 3 semanas, nada."""
    if not serie or len(serie) < 3:
        return ""
    larg, alt = 160, 26
    vals = _media_movel([v for _, v, _ in serie])
    topo = max(vals) or 1
    passo = larg / (len(vals) - 1)
    pts = " ".join(f"{i * passo:.1f},{alt - 2 - (alt - 4) * v / topo:.1f}" for i, v in enumerate(vals))
    dica = f"Tendência semanal de {_rot_semana(serie[0][0])} a {_rot_semana(serie[-1][0])} (média de 4 semanas)"
    return (f"<svg class='spark' viewBox='0 0 {larg} {alt}' preserveAspectRatio='none' role='img' "
            f"aria-label='{esc(dica)}'><title>{esc(dica)}</title>"
            f"<polyline points='{pts}' fill='none' stroke='currentColor' stroke-width='1.6' "
            f"vector-effect='non-scaling-stroke'/></svg>")


def _grafico_grande(serie, un="artigo"):
    """Grafico semanal dos ultimos 2 anos (% dos artigos de cada semana com o tema e a media de 4 semanas).
    Vai so como numeros curtos (data-*): o desenho e feito no navegador quando o painel abre (JS_GRAFICO),
    para a pagina nao pesar com dezenas de graficos de 104 semanas."""
    if not serie or len(serie) < 2:
        return "<p class='sem-graf'>O gráfico aparece a partir da 2ª semana de dados.</p>"
    import datetime as _dt
    ini = _dt.date.fromisoformat(serie[0][0])
    ws = ",".join(str((_dt.date.fromisoformat(w) - ini).days // 7) for w, _, _ in serie)
    vs = ",".join(str(round(v * 10000)) for _, v, _ in serie)
    cs = ",".join(str(c) for _, _, c in serie)
    return (f"<div class='graf-tema' data-u='{un}' data-ini='{serie[0][0]}' data-w='{ws}' data-v='{vs}' data-c='{cs}'>"
            "<noscript>O gráfico precisa de JavaScript.</noscript></div>")


_TEX = {"alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "theta": "θ", "lambda": "λ",
        "mu": "μ", "pi": "π", "sigma": "σ", "tau": "τ", "phi": "φ", "chi": "χ", "psi": "ψ", "omega": "ω",
        "Delta": "Δ", "Gamma": "Γ", "Omega": "Ω", "times": "×", "pm": "±", "sim": "~", "approx": "≈"}


def _sem_tex(t):
    """Titulo com TeX das revistas ($\\alpha\\text{-}\\mathrm{MnTe}$) em texto legivel (α-MnTe)."""
    if "$" not in t and "\\" not in t:
        return t
    t = re.sub(r"\\(?:text|mathrm|mathbf|mathit|rm|bf|it)\s*\{([^{}]*)\}", r"\1", t)
    t = re.sub(r"\\([A-Za-z]+)", lambda m: _TEX.get(m.group(1), m.group(1)), t)
    t = re.sub(r"_\{([^{}]*)\}|_(\w)", lambda m: m.group(1) or m.group(2), t)
    t = re.sub(r"\^\{([^{}]*)\}|\^(\w)", lambda m: m.group(1) or m.group(2), t)
    return re.sub(r"\s+", " ", t.replace("$", "").replace("{", "").replace("}", "")).strip()


def _semana_html(artigos, serie=None, c2a=0, c30=0, seta="", un="artigo", c7=0):
    """Painel expansivel do tema: numeros, grafico semanal de 2 anos e os artigos dos ultimos 7 dias
    (mais estrelas primeiro). Dos artigos, so titulo, link, revista e estrelas; a lista some em 7 dias."""
    artigos = artigos or []
    if not artigos and not serie:
        return ""
    ult4 = serie[-4:] if serie else []
    fatia4 = (sum(v for _, v, _ in ult4) / len(ult4)) if ult4 else 0
    cor = {"▲": "sobe", "▼": "desce"}.get(seta, "")
    c7 = max(c7 or 0, len(artigos))
    top = f"Top {len(artigos)} {un}{'s' if len(artigos) != 1 else ''} da semana" + (f" (de {c7})" if c7 > len(artigos) else "")
    numeros = (f"<div class='pt-num'><div><b>{c7}</b><span>{un}s nos últimos 7 dias</span></div>"
               f"<div><b>{c30}</b><span>nos últimos 30 dias</span></div>"
               f"<div><b>{c2a}</b><span>em 2 anos</span></div>"
               f"<div><b class='{cor}'>{100 * fatia4:.1f}%{(' ' + seta) if seta else ''}</b>"
               f"<span>{'das' if un == 'vaga' else 'dos'} {un}s nas últimas 4 semanas</span></div></div>")
    if artigos:
        lista = "<ol class='pt-lista'>" + "".join(
            f"<li{' class=pt-top' if n >= 4 else ''}><span class='pt-est' title='{n} de 5 estrelas'>{'★' * n}<i>{'★' * (5 - n)}</i></span>"
            f"<a href='{esc(link)}' target='_blank' rel='noopener'>{esc(_sem_tex(titulo))}</a>"
            + (f"<span class='pt-rev'>{esc(rev)}</span>" if rev else "") + "</li>"
            for titulo, link, rev, n in artigos) + "</ol>"
        titulo_lista = f"<h4>{top} <small>mais estrelas primeiro · somem após 1 semana</small></h4>"
    else:
        lista, titulo_lista = f"<p class='sem-graf'>{'Nenhuma' if un == 'vaga' else 'Nenhum'} {un} do tema nos últimos 7 dias.</p>", ""
    resumo = top if artigos else "tendência"
    n_top = sum(1 for _, _, _, n in artigos if n >= 4)
    if n_top:
        resumo = f"★ {n_top} com 4-5★ · " + resumo
    return (f"<details class='sem-art'><summary><span class='pt-bot{' tem-top' if n_top else ''}'>{resumo} · gráfico de 2 anos</span></summary>"
            f"<div class='painel-tema'>{numeros}<h4>Tendência semanal <small>% {'das' if un == 'vaga' else 'dos'} {un}s de cada semana; "
            f"a linha é a média de 4 semanas</small></h4>{_grafico_grande(serie, un)}{titulo_lista}{lista}</div></details>")


def _bloco_temas(titulo, dados, legenda):
    """Todos os assuntos dos ultimos 2 anos, com barra, quantidade, % e os ultimos 30 dias
    (cada assunto tem o painel expansivel: itens da semana e grafico semanal de 2 anos)."""
    lista, total, total_mes, tendencia = dados or ([], 0, 0, False)
    topo = (f"<div class='temas-topo'><h2>{esc(titulo)}</h2><span class='qtd'>{total} itens em 2 anos "
            f"({total_mes} nos últimos 30 dias) · {len(lista)} assuntos</span></div>"
            f"<p class='legenda'>{legenda} Cada item conta uma vez por assunto. A barra e o número são dos "
            "últimos 2 anos; a coluna da direita, dos últimos 30 dias"
            + (". ▲▼: o assunto subiu ou caiu no último mês em relação ao resto dos 2 anos" if tendencia else
               ". As setas ▲▼ (o que subiu ou caiu no último mês) aparecem com 60 dias de histórico")
            + ". ✦: tema descoberto sozinho (palavras-chave e expressões que passaram a se repetir)"
            + ". A linha embaixo de cada assunto é a tendência semanal (média de 4 semanas, até 2 anos)"
            + ".</p>")
    if not lista:
        return ("<div class='secao temas-art'>" + topo
                + "<p class='vazio'>Ainda sem dados: a contagem começa na próxima atualização.</p></div>")
    maior = max(x[1] for x in lista)
    # destaque: temas com varios itens de 4-5 estrelas nos ultimos 6 meses (os do quartil de cima, minimo 3)
    fortes = sorted((x[7] for x in lista if len(x) > 7 and x[7]), reverse=True)
    corte_forte = max(3, fortes[len(fortes) // 4] if fortes else 3)
    un_l = "artigo" if titulo.startswith("Temas dos artigos") else "vaga"
    linhas = []
    for nome, c, c30, seta, *resto in lista:
        marca = (f" <span class='{'sobe' if seta == '▲' else 'desce'}'>{seta}</span>" if seta else "")
        nf = resto[3] if len(resto) > 3 else 0
        forte = nf >= corte_forte
        top_semana = any(n >= 4 for *_, n in (resto[1] if len(resto) > 1 else []))
        if forte:
            marca += (f" <span class='selo-forte' title='{nf} {un_l}s de 4 ou 5 estrelas nos últimos 6 meses'>"
                      f"★ {nf} de 4-5★</span>")
        graf = _mini_grafico(resto[0] if resto else None)
        if len(resto) > 1:                 # painel expansivel: artigos ou vagas da semana e grafico de 2 anos
            painel = _semana_html(resto[1], resto[0], c, c30, seta,
                                  "artigo" if titulo.startswith("Temas dos artigos") else "vaga",
                                  resto[2] if len(resto) > 2 else len(resto[1]))
        else:
            painel = ""
        # o painel fica fora da celula do nome: ocupa a linha inteira, embaixo dos numeros (cabe em tela pequena)
        classes = " ".join(c_ for c_, sim in (("forte", forte), ("top-semana", top_semana)) if sim)
        linhas.append(f"<li{f' class={chr(39)}{classes}{chr(39)}' if classes else ''}><span class='nome' title='{esc(nome)}'>{esc(nome)}{marca}{graf}</span><span class='barra'>"
                      f"<span style='width:{100 * c / maior:.0f}%'></span></span>"
                      f"<span class='n'>{c}<small>{100 * c / max(total, 1):.0f}%</small></span>"
                      f"<span class='n ult30' title='últimos 30 dias'>{c30}</span>{painel}</li>")
    cab = ("<li class='cab'><span class='nome'></span><span class='barra-vazia'></span>"
           "<span class='n'>2 anos</span><span class='n ult30'>30 dias</span></li>")
    return "<div class='secao temas-art'>" + topo + "<ol>" + cab + "".join(linhas) + "</ol></div>"


def _subpaginas(paginas_):
    """Subpaginas dentro de uma aba: [(rotulo html, conteudo html)]. A primeira abre."""
    botoes = "".join(f"<button class='pag{' ativa' if i == 0 else ''}' data-p='{i}'>{rot}</button>"
                     for i, (rot, _) in enumerate(paginas_))
    corpo = "".join(f"<div class='subpagina{' ativa' if i == 0 else ''}' data-p='{i}'>{html_}</div>"
                    for i, (_, html_) in enumerate(paginas_))
    return f"<div class='paginas-abas'>{botoes}</div>{corpo}"


_SITUACAO = {"edital": ("Edital publicado", "ed"), "autorizado": ("Autorizado", "au"),
             "recursos": ("Cargos liberados", "re"), "anunciado": ("Anunciado", "an"),
             "encerrado": ("Encerrado", "en")}
_TIPO = {"escola": "Rede de ensino", "universidade": "Universidade", "instituto": "Instituto federal",
         "militar": "Forças Armadas", "nacional": "Nacional", "saude": "Saúde estadual",
         "federal": "Órgão federal", "pericia": "Perícia oficial"}


_LEGENDA_PREV = {
    "concursos": "Concursos de professor de Física que ainda não abriram (ou acabaram de abrir)",
    "farmacia": "Concursos com vagas para farmacêutico, no Nordeste ou nacionais, que ainda não abriram "
                "(ou acabaram de abrir)",
}


def _quadro_previstos(previstos, aba="concursos"):
    """Subpagina "Previstos" de uma aba (Fisica, Farmacia)."""
    previstos = [x for x in previstos or [] if (x.get("aba") or "concursos") == aba]
    if not previstos:                   # a subpagina aparece mesmo vazia, para nao sumir do site
        return ("Previstos <span class='n'>0</span>",
                f"<p class='legenda prev-legenda'>{_LEGENDA_PREV.get(aba, 'Concursos previstos')}. "
                "Nenhum concurso previsto no momento. Os cartões aparecem sozinhos quando o Gran ou o Google Notícias "
                "publicam sobre um concurso previsto do Nordeste ou nacional (se for só anunciado, precisa ser confirmado por mais de uma fonte).</p>")
    cards = []
    for x in previstos:
        rot, cls = _SITUACAO.get(x["situacao"], ("Previsto", "an"))
        pci = x.get("pci_achado") or {}
        if pci:
            rot = "Abre em breve (PCI)" if pci.get("em_breve") else "Inscrições abertas (PCI)"
        linhas = []
        if x.get("resumo"):
            linhas.append(f"<p class='prev-resumo'>{esc(x['resumo'])}</p>")
        info = [(k, x.get(c)) for k, c in (("Exigência", "exigencia"), ("Quando", "quando")) if x.get(c)]
        if pci:
            datas = " a ".join(data_br(pci_mcp_ts(d)) for d in (pci.get("inicio"), pci.get("fim")) if d)
            info.insert(0, ("No PCI", f"<a href='{esc(pci['link'])}' target='_blank' rel='noopener'>"
                                      f"{esc(pci['titulo'])}</a>" + (f" · inscrições {datas}" if datas else "")
                                      + (f" · {esc(pci['vagas'])}" if pci.get("vagas") else "")))
        if info:
            linhas.append("<dl class='prev-info'>" + "".join(
                f"<dt>{k}</dt><dd>{v if k == 'No PCI' else esc(v)}</dd>" for k, v in info) + "</dl>")
        # rodape: so a fonte e a data da ultima mudanca de situacao (sem lista de noticias)
        rodape = []
        if x.get("link"):
            host = urlsplit(x["link"]).netloc.removeprefix("www.").removeprefix("site.")
            nome_fonte = (x.get("fonte") or host or "Fonte") if x.get("auto") else (host or "Fonte")
            nome_fonte = "Fonte: " + nome_fonte
            rodape.append(f"<a href='{esc(x['link'])}' target='_blank' rel='noopener'>{esc(nome_fonte)}</a>")
        post = x.get("post") or {}
        if post.get("l"):                       # linha manual: post mais recente do Estrategia/Gran sobre ela
            rodape.append(f"<a href='{esc(post['l'])}' target='_blank' rel='noopener' title='{esc(post.get('t') or '')}'>"
                          f"{esc(post.get('f') or 'notícia')}"
                          f"{', ' + data_br(post['d']) if post.get('d') else ''}</a>")
        if x.get("mudou"):
            rodape.append(f"última mudança em {data_br(x['mudou'])}")
        cards.append(
            f"<article class='prev prev-{cls}' data-s='{esc(x['situacao'])}'>"
            f"<div class='prev-topo'><span class='prev-sit'>{rot}</span>"
            f"<span class='prev-tipo'>{'<span class=prev-auto>auto</span> ' if x.get('auto') else ''}"
            f"{esc(_TIPO.get(x.get('tipo'), x.get('tipo') or ''))}</span></div>"
            f"<h3>{esc(x['nome'])}</h3>" + "".join(linhas)
            + (f"<div class='prev-rodape'>{' · '.join(rodape)}</div>" if rodape else "") + "</article>")
    contas = {}
    for x in previstos:
        contas[x["situacao"]] = contas.get(x["situacao"], 0) + 1
    chips = "".join(f"<span class='prev-conta prev-{_SITUACAO.get(s, ('', 'an'))[1]}'>"
                    f"{_SITUACAO.get(s, (s, ''))[0]}: {n}</span>" for s, n in
                    sorted(contas.items(), key=lambda kv: list(_SITUACAO).index(kv[0]) if kv[0] in _SITUACAO else 9))
    html_ = (f"<p class='legenda prev-legenda'>{_LEGENDA_PREV.get(aba, 'Concursos previstos')}, "
             "do mais adiantado ao mais incerto. Quando o serviço oficial do PCI encontra o edital, o cartão muda "
             "para \"Inscrições abertas\". Todos os cartões são criados sozinhos a partir dos posts dos blogs "
             "Gran e Google Notícias, com peso pela confiabilidade do site (o link leva à notícia mais recente) e somem após 90 dias sem novidade. "
             "Os previstos não entram na lista principal.</p>"
             f"<div class='prev-contas'>{chips}</div><div class='prev-grade'>{''.join(cards)}</div>")
    return (f"Previstos <span class='n'>{len(previstos)}</span>", html_)


def pci_mcp_ts(txt):
    """'2027-01-29' -> timestamp (meio-dia, para nao virar o dia por fuso)."""
    try:
        return time.mktime(time.strptime(str(txt) + " 12:00", "%Y-%m-%d %H:%M"))
    except (TypeError, ValueError):
        return None


def _data_iso_br(txt):
    t = pci_mcp_ts(txt)
    return data_br(t) if t else str(txt)


def _painel_artigos(artigos, recorrentes=None):
    dados = (recorrentes or {}).get("artigos")
    temas = _bloco_temas("Temas dos artigos", dados,
                         "Assuntos de todos os artigos lidos das revistas (não só os 5 publicados por dia).")
    rot_temas = f"Temas <span class='n'>{len((dados or [[]])[0])}</span>"
    if not artigos:
        return ("<section class='painel' id='p-artigos'>"
                + _subpaginas([("Artigos do dia", "<p class='vazio'>Nenhum artigo publicado ainda.</p>"),
                               (rot_temas, temas)]) + "</section>")
    # um bloco por dia: os 5 do dia mais recente em destaque, os dias anteriores mais discretos
    dias = []
    for a in artigos:
        d = dia_de(a["data"]) if a.get("data") else None
        if not dias or dias[-1][0] != d:
            dias.append((d, []))
        dias[-1][1].append(a)
    dia_hoje = hoje()
    blocos = []
    for i, (d, lote) in enumerate(dias):
        destaque = i == 0
        if d is None:
            nome = "Sem data"
        elif destaque:
            nome = ("Os 5 de hoje" if d == dia_hoje else "Os 5 mais recentes") + f" · {d:%d/%m}"
        else:
            nome = f"{d:%d/%m}"
        blocos.append(f"<div class='dia-artigos{' destaque' if destaque else ''}'>"
                      f"<div class='dia-topo'><h2>{nome}</h2><span class='qtd'>{len(lote)}</span></div>"
                      "<div class='lista'>" + "".join(_card_artigo(a, destaque) for a in lote) + "</div></div>")
    return ("<section class='painel' id='p-artigos'>"
            + _subpaginas([(f"Artigos do dia <span class='n'>{len(artigos)}</span>", "".join(blocos)),
                           (rot_temas, temas)]) + "</section>")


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
        if e.get("inicio") and not e.get("fim") and ((e["guid"], "inicio") not in vistos):
            vistos.add((e["guid"], "inicio"))
            eventos.append((dia_de(e["inicio"]), "Início das inscrições", "abre", e))
        for rotulo, (nome, classe) in EVENTOS.items():
            if rotulo == "Inscrições":
                # so o FIM conhecido vira evento; data solta (inicio) entra acima como "inicio"
                d = (e["fim"], True) if e.get("fim") else None
            else:
                d = resumir.data_do_campo(reg, rotulo)
            if not d:
                continue
            chave = (e["guid"], rotulo)
            if chave in vistos:
                continue
            vistos.add(chave)
            eventos.append((dia_de(d[0]), nome, classe, e))
    return sorted(eventos, key=lambda x: (x[0], -x[3]["estrelas"]))


CURTO = {"insc": "fim insc.", "abre": "início insc.", "isen": "isenção", "prova": "prova", "res": "resultado"}
SEMANAS_NO_CALENDARIO = 9


DIAS_NO_CALENDARIO = 60
TIPO_CAL = {"insc": "fim inscrições", "abre": "início inscrições", "isen": "fim isenção", "prova": "prova",
            "res": "resultado"}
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
              "CALSCALE:GREGORIAN", "X-WR-CALNAME:Meus feeds: prazos e provas", "X-WR-TIMEZONE:America/Sao_Paulo"]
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

def _pagina_saude(det, contagem, atualizado):
    """saude.html: cada fonte, a ultima leitura boa, quantos itens trouxe e o ultimo erro."""
    agora = time.time()

    def quando(ts):
        if not ts:
            return "nunca"
        h = (agora - ts) / 3600
        return "agora há pouco" if h < 1 else (f"há {h:.0f} h" if h < 48 else f"há {h / 24:.0f} dias")

    linhas = []
    for slug, d in sorted(det.items(), key=lambda kv: (not (kv[1].get("erro_q", 0) > kv[1].get("ok", 0)),
                                                       kv[1].get("grupo", ""), kv[1].get("nome", ""))):
        com_erro = d.get("erro_q", 0) > d.get("ok", 0)
        parciais = d.get("parciais") or []
        estado_ = ("erro" if com_erro else "aviso" if parciais or d.get("n") == 0 else "ok")
        rotulo = {"erro": "com problema", "aviso": "atenção", "ok": "funcionando"}[estado_]
        detalhe = ""
        if com_erro:
            detalhe = f"<div class='erro'>{esc(d.get('erro', ''))}</div>"
        elif parciais:
            detalhe = ("<div class='erro'>" + "<br>".join(esc(x) for x in parciais) + "</div>")
        elif d.get("n") == 0:
            detalhe = "<div class='erro'>A página abriu, mas não trouxe nenhum item.</div>"
        nome = (f"<a href='{esc(d['url'])}'>{esc(d.get('nome', slug))}</a>" if url_segura(d.get("url"))
                else esc(d.get("nome", slug)))
        linhas.append(f"<tr class='{estado_}'><td><span class='bola'></span>{rotulo}</td><td>{nome}"
                      f"<div class='pts'>{esc(d.get('grupo', ''))}</div>{detalhe}</td>"
                      f"<td>{quando(d.get('ok'))}</td><td class='n'>{d.get('n', '–')}</td></tr>")
    problemas = sum(1 for d in det.values() if d.get("erro_q", 0) > d.get("ok", 0))
    resumo = (f"<p class='intro'><b>{len(det)}</b> fontes · <b>{problemas}</b> com problema agora. "
              "Uma fonte com problema costuma ser um site que mudou de layout ou ficou fora do ar; "
              "o resto do site continua funcionando. Itens = elementos que a página trouxe antes dos filtros.</p>")
    corpo = (cabecalho("", "", contagem, atualizado) + "<main><div class='ficha-topo'>"
             "<a class='voltar' href='index.html#hoje'>← Início</a><h1 class='serif'>Saúde das fontes</h1>"
             f"{resumo}</div><div class='tabela-saude'><table><thead><tr><th>Situação</th><th>Fonte</th>"
             "<th>Última leitura boa</th><th>Itens</th></tr></thead><tbody>" + "".join(linhas)
             + "</tbody></table></div></main>")
    return pagina("Saúde das fontes · Meus feeds", corpo)


NOMES_ABA = {"concursos": "Física", "farmacia": "Farmácia", "oportunidades": "Oportunidades"}


def _pagina_arquivo(lista, contagem, atualizado):
    """arquivo.html: itens de 4 e 5 estrelas que sairam do site, por mes."""
    abas = [a for a in ("concursos", "farmacia", "oportunidades") if any(v.get("a") == a for v in lista)]
    chips = ("<button class='chip ativo' data-a=''>Todos <span class='qtd'>" + str(len(lista)) + "</span></button>"
             + "".join(f"<button class='chip' data-a='{a}'>{NOMES_ABA.get(a, a)} <span class='qtd'>"
                       f"{sum(1 for v in lista if v.get('a') == a)}</span></button>" for a in abas))
    por_mes, grafico = {}, {}
    for v in lista:
        mes = datetime.datetime.fromtimestamp(v.get("saiu") or time.time(), FUSO).strftime("%Y-%m")
        por_mes.setdefault(mes, []).append(v)
        grafico[mes] = grafico.get(mes, 0) + 1
    meses_pt = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
    maior = max(grafico.values(), default=1)
    barras = "".join(f"<div class='mes-barra' title='{n} itens'><span style='height:{100 * n / maior:.0f}%'></span>"
                     f"<small>{meses_pt[int(m[5:]) - 1]}/{m[2:4]}</small></div>"
                     for m, n in sorted(grafico.items())[-24:])
    blocos = []
    for mes in sorted(por_mes, reverse=True):
        nome_mes = f"{meses_pt[int(mes[5:]) - 1]}/{mes[:4]}"
        itens_ = []
        for v in por_mes[mes]:
            datas = []
            if v.get("f"):
                datas.append(f"prazo {data_br(v['f'])}")
            if v.get("p"):
                datas.append(f"apareceu {data_br(v['p'])}")
            extra = " · ".join(x for x in (v.get("i"), v.get("loc")) if x)
            itens_.append(f"<li data-a='{esc(v.get('a') or '')}'><span class='estrelas'>{estrelas(v.get('s') or 0)}</span> "
                          + (f"<a href='{esc(v['l'])}'>{esc(v.get('t'))}</a>" if url_segura(v.get("l")) else esc(v.get("t")))
                          + f"<div class='pts'>{esc(NOMES_ABA.get(v.get('a'), v.get('a') or ''))} · "
                          f"{esc(v.get('et') or '')}" + (f" · {esc(extra)}" if extra else "")
                          + (f" · {' · '.join(datas)}" if datas else "") + "</div></li>")
        blocos.append(f"<div class='secao arq-mes'><h2>{nome_mes} <span class='qtd'>{len(por_mes[mes])}</span></h2>"
                      f"<ul class='arq'>{''.join(itens_)}</ul></div>")
    vazio = ("<p class='vazio'>Ainda vazio: os itens de 4 e 5 estrelas entram aqui quando saem do site "
             "(prazo vencido, encerrado ou uma semana sem prazo).</p>") if not lista else ""
    js = ("document.querySelectorAll('.chip[data-a]').forEach(function(c){c.onclick=function(){"
          "document.querySelectorAll('.chip[data-a]').forEach(function(x){x.classList.toggle('ativo',x==c)});"
          "document.querySelectorAll('.arq li').forEach(function(li){li.style.display=(!c.dataset.a||li.dataset.a==c.dataset.a)?'':'none'});"
          "document.querySelectorAll('.arq-mes').forEach(function(b){b.style.display=b.querySelector('li:not([style*=none])')?'':'none'})}});")
    corpo = (cabecalho("", "", contagem, atualizado) + "<main><div class='ficha-topo'>"
             "<a class='voltar' href='index.html#hoje'>← Início</a><h1 class='serif'>Arquivo</h1>"
             "<p class='intro'>Concursos, pós-docs e oportunidades de 4 e 5 estrelas que já saíram do site, "
             "guardados por 2 anos. Mostra com que frequência e em que época a sua área abre vagas.</p></div>"
             + (f"<div class='secao'><h2>Itens arquivados por mês</h2><div class='grafico-meses'>{barras}</div></div>"
                if barras else "")
             + f"<div class='ferramentas'>{chips}</div>{vazio}" + "".join(blocos) + "</main>")
    return pagina("Arquivo · Meus feeds", corpo, js)


JS_BUSCA = r'''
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
   var h=document.createElement('h3');h.className='busca-aba';h.innerHTML='<a href="#'+aba+'">'+(nomes[aba]||aba)+'</a> <span class="qtd">'+achados.length+'</span>';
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
'''


def escrever_site(saida, entradas, artigos, grupos, sufixo, atualizado, base="", recorrentes=None, preparo=None,
                  saude=None, arquivo=None, previstos=None):
    """Grava index.html, calendario.html/.ics e as fichas; apaga fichas de itens que sairam."""
    por_aba = {aba: [e for e in entradas if e["aba"] == aba] for aba, _ in ABAS}
    contagem = {aba: len(v) for aba, v in por_aba.items() if v}
    contagem.update({aba + "_novos": sum(1 for e in v if e.get("novo")) for aba, v in por_aba.items()})
    contagem["artigos"] = len(artigos) or None

    escrever_icones(saida)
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

    if (saida / "temas.html").exists():   # pagina "Temas que mais caem" foi removida
        (saida / "temas.html").unlink()
    eventos = eventos_de(entradas)
    (saida / "calendario.html").write_text(_calendario(eventos, contagem, atualizado, base), encoding="utf-8")
    (saida / "saude.html").write_text(_pagina_saude(saude or {}, contagem, atualizado), encoding="utf-8")
    (saida / "arquivo.html").write_text(_pagina_arquivo(arquivo or [], contagem, atualizado), encoding="utf-8")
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
    rec = recorrentes or {}
    n_temas = len({x[0] for chave in ("posdoc", "oportunidades") for x in (rec.get(chave) or [[]])[0]})
    quadro_op = (f"Temas <span class='n'>{n_temas}</span>",
                 "<div class='temas-duas'>"
                 + _bloco_temas("Pós-docs", rec.get("posdoc"),
                                "Assuntos das vagas de pós-doutorado (Brasil e exterior) que passaram pela aba.")
                 + _bloco_temas("Outras oportunidades", rec.get("oportunidades"),
                                "Assuntos das bolsas, editais, chamadas, FADE/ICTi e trabalhos extras "
                                "(concursos não entram).")
                 + "</div>")
    paineis = hoje_html + "".join(
        _painel_acompanhando(por_aba[aba], preparo) if aba == "acompanhando"
        else _painel_itens(aba, por_aba[aba], quadro_op if aba == "oportunidades"
                           else (_quadro_previstos(previstos, aba) or ""))
        for aba in SECOES)
    corpo = (cabecalho("", "hoje", contagem, atualizado) + "<main>"
             + "<section class='painel' id='p-busca'><div class='busca-topo'><h2>Resultados</h2>"
               "<span class='qtd'></span><button class='acao limpar-busca'>limpar busca ✕</button></div>"
               "<div class='busca-res'></div></section>" + paineis
             + _painel_artigos(artigos, recorrentes) + _painel_feeds(grupos, sufixo)
             + "<p class='legenda'><span class='chave-s' style='background:var(--s5)'></span>★★★★★ alta (destaque)"
               "<span class='chave-s' style='background:var(--s4)'></span>★★★★☆ boa"
               "<span class='chave-s' style='background:var(--s3)'></span>★★★☆☆ média"
               "<span class='chave-s' style='background:var(--s2)'></span>★★☆☆☆ baixa · ★☆☆☆☆ muito baixa. "
               "O ponto verde marca o que é novo. "
               "Itens com poucas estrelas não saem; saem só os de inscrição encerrada. "
               "</p></main>")
    (saida / "index.html").write_text(pagina("Meus feeds", corpo, JS_INDEX + JS_BUSCA), encoding="utf-8")
