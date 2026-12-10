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
ABAS = [("hoje", "Hoje"), ("concursos", "Física"), ("farmacia", "Farmácia"), ("editais", "Editais"),
        ("posdocs", "Pós-docs"), ("artigos", "Artigos"), ("feeds", "Feeds")]
DATAS = ["Inscrições", "Isenção da taxa", "Data da prova", "Resultado final"]
EVENTOS = {"Inscrições": ("Fim das inscrições", "insc"), "Isenção da taxa": ("Fim do pedido de isenção", "isen"),
           "Data da prova": ("Prova", "prova"), "Resultado final": ("Resultado final", "res")}
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
         "outubro", "novembro", "dezembro"]

CSS = """
:root{--bg:#f6f5f1;--sup:#fff;--tinta:#1b1e27;--sub:#6a6f7d;--borda:#e6e3dc;--acento:#3451c6;
--acento2:#edf0fc;--ouro:#e3a008;--verm:#c62828;--verm2:#fdeeee;--verde:#1f7a44;--verde2:#e8f6ee;
--novo:#0b8f73;--novo2:#e5f7f2;--cinza2:#f0efeb;--azul2:#e9f1fd;--azul:#1f5fbf}
@media (prefers-color-scheme:dark){:root{--bg:#121419;--sup:#1b1e26;--tinta:#e8e9ee;--sub:#9aa0ae;
--borda:#2b2f3a;--acento:#8ea4ff;--acento2:#23293d;--verm:#ff8a80;--verm2:#3a2224;--verde:#7bd89c;
--verde2:#1d3226;--novo:#5fd6b8;--novo2:#173229;--cinza2:#242833;--azul2:#1e2a40;--azul:#8fb6ff}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--tinta);
font:15.5px/1.55 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;-webkit-font-smoothing:antialiased}
a{color:var(--acento);text-decoration:none}a:hover{text-decoration:underline}
.serif{font-family:"Iowan Old Style","Palatino Linotype",Palatino,Georgia,serif}
header.barra-topo{background:var(--sup);border-bottom:1px solid var(--borda);position:sticky;top:0;z-index:5}
.topo-in{max-width:1040px;margin:auto;padding:14px 18px 0;display:flex;flex-wrap:wrap;align-items:baseline;gap:6px 16px}
.marca{font-size:1.45rem;font-weight:700;letter-spacing:-.01em;color:var(--tinta)}
.marca:hover{text-decoration:none}
.quando{color:var(--sub);font-size:.85rem;margin-left:auto}
nav.abas{max-width:1040px;margin:auto;padding:0 10px;display:flex;gap:2px;overflow-x:auto;scrollbar-width:none}
nav.abas a{padding:12px 10px 11px;color:var(--sub);font-weight:600;font-size:.93rem;white-space:nowrap;
border-bottom:2.5px solid transparent}
nav.abas a:hover{color:var(--tinta);text-decoration:none}
nav.abas a.ativa{color:var(--tinta);border-bottom-color:var(--acento)}
nav.abas .n{font-weight:500;color:var(--sub);font-size:.8rem;margin-left:3px}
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
.chip.ativo{background:var(--tinta);border-color:var(--tinta);color:var(--sup)}.chip.ativo .n{color:var(--sup);opacity:.7}
.ferramentas input,.ferramentas select{font:inherit;font-size:.88rem;padding:7px 11px;border-radius:10px;
border:1px solid var(--borda);background:var(--sup);color:var(--tinta)}
.ferramentas input{flex:1;min-width:180px}
.card{background:var(--sup);border:1px solid var(--borda);border-radius:14px;padding:14px 18px;margin-bottom:10px;
transition:border-color .15s,box-shadow .15s;position:relative}
.card:hover{border-color:#c9cfe8;box-shadow:0 4px 18px rgba(30,40,80,.07)}
.card.novo{border-left:4px solid var(--novo);background:linear-gradient(90deg,var(--novo2),var(--sup) 38%)}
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
.card.lido{opacity:.55;background:var(--sup)}.card.lido:hover{opacity:.9}.card.lido h3{font-weight:500}.card.lido.novo{border-left-color:var(--borda)}.marca-lido{position:absolute;top:10px;right:12px;border:1px solid var(--borda);background:var(--sup);color:var(--sub);border-radius:8px;font:inherit;font-size:.75rem;padding:2px 8px;cursor:pointer}.marca-lido:hover{color:var(--tinta);border-color:var(--sub)}.selo-lido{color:var(--sub);font-size:.72rem}.acao{border:0;background:none;color:var(--acento);font:inherit;font-size:.84rem;cursor:pointer;padding:5px 6px}.hoje-topo h1{font-size:1.7rem;margin:4px 0 2px;letter-spacing:-.01em}.hoje-topo p{color:var(--sub);margin:0 0 16px}.bloco{margin:22px 0 8px}.bloco-topo{display:flex;align-items:baseline;gap:10px;margin-bottom:8px}.bloco-topo h2{font-size:1.05rem;margin:0}.bloco-topo .qtd{color:var(--novo);font-weight:700;font-size:.85rem}.bloco-topo a{margin-left:auto;font-size:.85rem}.linhas{background:var(--sup);border:1px solid var(--borda);border-radius:14px;padding:4px 16px}.linha{display:flex;gap:10px;align-items:baseline;padding:9px 0;border-bottom:1px solid var(--borda);font-size:.92rem}.linha:last-child{border-bottom:0}.linha .quando2{color:var(--sub);font-size:.8rem;min-width:84px}.linha a{color:var(--tinta);flex:1}.linha .prazo,.linha .tag{font-size:.75rem;white-space:nowrap}.nada{color:var(--sub);background:var(--sup);border:1px dashed var(--borda);border-radius:14px;padding:14px 16px;font-size:.9rem}.lista-compacta{background:var(--sup);border:1px solid var(--borda);border-radius:14px;overflow:hidden}.card.compacto{display:flex;align-items:center;gap:12px;border:0;border-bottom:1px solid var(--borda);border-radius:0;margin:0;padding:10px 14px}.card.compacto:last-child{border-bottom:0}.card.compacto:hover{box-shadow:none;background:var(--bg)}.card.compacto.novo{border-left:3px solid var(--novo);background:var(--sup)}.card.compacto .estrelas{font-size:.8rem;letter-spacing:0;white-space:nowrap}.card.compacto h3{margin:0;flex:1;font-size:.93rem;font-weight:600;min-width:0}.card.compacto .meta{flex-wrap:nowrap}.card.compacto .marca-lido{position:static;white-space:nowrap}@media (max-width:760px){.card.compacto{flex-wrap:wrap;gap:4px 10px}.card.compacto h3{flex-basis:100%;order:2}.card.compacto .meta{order:3;flex-wrap:wrap}.card.compacto .marca-lido{order:1;margin-left:auto}}.motivos{font-size:.78rem;color:var(--sub);margin-top:7px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.vazio{color:var(--sub);padding:30px;text-align:center;background:var(--sup);border:1px dashed var(--borda);border-radius:14px}
.legenda{color:var(--sub);font-size:.8rem;margin-top:24px;text-align:center}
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
.grade{display:grid;grid-template-columns:1fr 300px;gap:14px;align-items:start}
.lateral{position:sticky;top:110px}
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
.ev:hover{text-decoration:none;filter:brightness(.96)}
.ev.insc{background:var(--verm2)}.ev.prova{background:var(--azul2)}.ev.res{background:var(--verde2)}.ev.isen{background:var(--cinza2)}
.chave{display:inline-block;width:12px;height:12px;border-radius:3px;margin:0 5px 0 12px;vertical-align:-2px;border:1px solid var(--borda)}
.lista-cal{display:none}
.lista-cal h3{font-size:.9rem;margin:16px 0 6px;color:var(--sub)}
.lista-cal .ev{white-space:normal;padding:6px 8px;font-size:.88rem;margin-top:5px}
@media (max-width:760px){.stats{grid-template-columns:repeat(4,1fr);gap:6px}.stat{padding:8px}.stat b{font-size:1.15rem}.stat span{font-size:.7rem;line-height:1.2;display:block}.grade{grid-template-columns:1fr}.lateral{position:static}
.cal-grade{display:none}.lista-cal{display:block}dl{grid-template-columns:1fr;gap:2px}
dt{font-weight:600;color:var(--tinta);margin-top:8px}.quando{margin-left:0;width:100%}}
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
 a=document.querySelector('nav.abas a[data-aba="'+aba+'"] .n'),ch=p.querySelector('.chip[data-et="naolido"] .n');
 if(a)a.textContent=n||'';if(ch)ch.textContent=n})}
function repintar(id){document.querySelectorAll('.card[data-id]').forEach(function(x){if(x.dataset.id==id)pintar(x)})}
document.querySelectorAll('.card[data-id]').forEach(function(c){pintar(c);
 var b=c.querySelector('.marca-lido');if(b)b.onclick=function(ev){ev.preventDefault();marcar(c.dataset.id,!LIDOS[c.dataset.id]);repintar(c.dataset.id);contar()};
 c.querySelectorAll('h3 a').forEach(function(a){a.addEventListener('click',function(){marcar(c.dataset.id,true);repintar(c.dataset.id);contar()})})});
contar();
function abrir(id){if(!document.getElementById('p-'+id))id='hoje';window.scrollTo(0,0);
document.querySelectorAll('.painel').forEach(function(p){p.classList.toggle('ativo',p.id=='p-'+id)});
document.querySelectorAll('nav.abas a[data-aba]').forEach(function(b){b.classList.toggle('ativa',b.dataset.aba==id)})}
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
  lista.querySelectorAll('.card').forEach(function(c){if(c.style.display!='none'){marcar(c.dataset.id,true);repintar(c.dataset.id)}});contar()};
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


def estrelas(n):
    return "★" * n + "☆" * (5 - n)


def cabecalho(raiz, ativa, contagem, atualizado):
    links = []
    for aba, nome in ABAS:
        n = contagem.get(aba)
        links.append(f"<a href='{raiz}index.html#{aba}' data-aba='{aba}'"
                     f"{' class=ativa' if aba == ativa else ''}>{nome}"
                     + (f"<span class='n'>{n}</span>" if n else "") + "</a>")
    links.insert(6, f"<a href='{raiz}calendario.html'{' class=ativa' if ativa == 'calendario' else ''}>Calendário</a>")
    return (f"<header class='barra-topo'><div class='topo-in'><a class='marca serif' href='{raiz}index.html'>Meus feeds</a>"
            f"<span class='quando'>Atualizado em {esc(atualizado)}</span></div>"
            f"<nav class='abas'>{''.join(links)}</nav></header>")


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
            + ("<span class='selo-novo'>NOVO</span>" if e.get("novo") else "") + "</div></div>")

    # coluna lateral: prazo, botoes, estrelas, documentos
    lado = ["<div class='secao'><h2>Prazo</h2><div class='grande'>"
            + (selo_prazo(fim) if fim else "<span class='prazo nd'>não identificado</span>") + "</div>"]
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
        resumo = re.sub(r"^<p><b>[^<]*</b> \(-?\d+ pontos\).*?</p>", "", resumo, flags=re.S)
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
    fim = e.get("fim") or 0
    return (f"<div class='card compacto{' novo' if e.get('novo') else ''}' data-id='{e['guid']}'>"
            f"<span class='estrelas' title='{e['pontos']} pontos'>{estrelas(e['estrelas'])}</span>"
            f"<h3><a href='e/{e['guid']}.html'>{esc(e['titulo'])}</a></h3>"
            f"<div class='meta'><span class='tag'>{esc(e['etiqueta'])}</span>"
            + (selo_prazo(fim) if fim else "") + "</div>"
            "<button class='marca-lido'>marcar como lido</button></div>")


def _card(e):
    fim = e.get("fim") or 0
    return (f"<div class='card{' novo' if e.get('novo') else ''}' data-id='{e['guid']}' data-et='{esc(e['etiqueta'])}' "
            f"data-pts='{e['pontos']}' data-ord='{int(fim)}' data-visto='{int(e.get('visto') or 0)}'>"
            f"<div class='linha1'><span class='estrelas' title='{esc(e['ranking_nome'])} {esc(e['nivel'])}'>"
            f"{estrelas(e['estrelas'])}</span><span>{e['pontos']} pts</span>"
            + ("<span class='selo-novo'>NOVO</span>" if e.get("novo") else "") + "</div>"
            "<button class='marca-lido'>marcar como lido</button>"
            f"<h3><a href='e/{e['guid']}.html'>{esc(e['titulo'])}</a></h3>"
            f"<div class='meta'><span class='tag'>{esc(e['etiqueta'])}</span>{selo_prazo(fim or None)}</div>"
            + (f"<div class='motivos' title='{esc('; '.join(e['motivos']))}'>{esc(' · '.join(e['motivos']))}</div>"
               if e.get("motivos") else "")
            + "</div>")


def _painel_itens(aba, itens):
    if not itens:
        return f"<section class='painel' id='p-{aba}'><p class='vazio'>Nada aberto agora.</p></section>"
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
    return (f"<section class='painel' id='p-{aba}'><div class='ferramentas'>{''.join(chips)}</div>"
            "<div class='ferramentas'><input type='search' placeholder='Buscar instituição, área, cidade…'>"
            "<select><option value='novos'>Novos do dia, depois estrelas</option>"
            "<option value='pts'>Só por estrelas</option><option value='prazo'>Prazo mais próximo</option></select>"
            "<button class='acao todos-lidos'>marcar todos como lidos</button></div>"
            "<div class='lista'>" + "".join(_card(e) for e in ordem) + "</div></section>")


DIAS_SEMANA = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]


def _painel_hoje(por_aba, artigos, eventos, contagem):
    """Resumo do dia: o que e novo em cada aba, artigos da noite, prazos e eventos da semana."""
    h = hoje()
    nomes = dict(ABAS)
    unicos = {e["guid"]: e for aba in ("concursos", "farmacia", "editais", "posdocs") for e in por_aba[aba]}.values()
    novos_total = sum(1 for e in unicos if e.get("novo"))
    partes = [f"<section class='painel' id='p-hoje'><div class='hoje-topo'>"
              f"<h1 class='serif'>{DIAS_SEMANA[h.weekday()].capitalize()}, {h.day} de {MESES[h.month - 1]}</h1>"
              f"<p>{novos_total} edita{'is' if novos_total != 1 else 'l'} novo{'s' if novos_total != 1 else ''} "
              "desde a última atualização, por seção, do mais ao menos afim</p></div>"]
    for aba in ("concursos", "farmacia", "editais", "posdocs"):
        itens = por_aba[aba]
        novos = sorted((e for e in itens if e.get("novo")), key=lambda e: (-e["pontos"], e.get("fim") or 9e12))
        ver = f"<a href='#{aba}'>ver todos ({len(itens)}) →</a>"
        if novos:
            partes.append(f"<div class='bloco'><div class='bloco-topo'><h2>{nomes[aba]}</h2>"
                          f"<span class='qtd'>{len(novos)} novo{'s' if len(novos) > 1 else ''}</span>{ver}</div>"
                          "<div class='lista-compacta'>" + "".join(_card_compacto(e) for e in novos) + "</div></div>")
        else:
            partes.append(f"<div class='bloco'><div class='bloco-topo'><h2>{nomes[aba]}</h2>{ver}</div>"
                          "<div class='nada'>Nada novo hoje.</div></div>")
    # artigos da ultima noite
    if artigos and artigos[0].get("data"):
        dia = dia_de(artigos[0]["data"])
        lote = [a for a in artigos if a.get("data") and dia_de(a["data"]) == dia]
        partes.append(f"<div class='bloco'><div class='bloco-topo'><h2>Artigos do dia</h2>"
                      f"<span class='qtd'>{len(lote)}</span><a href='#artigos'>ver anteriores →</a></div>"
                      + "".join(_card_artigo(a, True) for a in lote) + "</div>")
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
    return (f"<div class='card{' novo' if novo else ''}' data-id='{esc(chave)}'><div class='linha1'>"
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
    blocos = []
    for grupo, feeds in grupos.items():
        blocos.append(f"<div class='secao'><h2>{esc(grupo)}</h2><ul>" + "".join(
            f"<li><a href='{slug}.xml{sufixo}'>{esc(nome)}</a></li>" for nome, slug, _ in feeds) + "</ul></div>")
    return ("<section class='painel' id='p-feeds'><div class='secao'><h2>Leitor de RSS</h2>"
            "<p>Importe todos os feeds de uma vez no CommaFeed (ou outro leitor).</p>"
            "<a class='botao' style='display:inline-block' href='feeds.opml' download='meus-feeds.opml'>"
            "Baixar todos os feeds (OPML)</a>"
            "<p class='legenda' style='text-align:left'>Atualiza a cada 6 horas: 0h, 6h, 12h e 18h (horário de Brasília). Os artigos do dia saem à 0h.</p></div>"
            + "".join(blocos) + "</section>")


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


def _calendario(eventos, contagem, atualizado, base):
    h = hoje()
    inicio = h.replace(day=1)
    meses = []
    for i in range(4):
        ano, mes = inicio.year + (inicio.month - 1 + i) // 12, (inicio.month - 1 + i) % 12 + 1
        meses.append(datetime.date(ano, mes, 1))
    por_dia = {}
    for d, nome, classe, e in eventos:
        por_dia.setdefault(d, []).append((nome, classe, e))

    def ev_html(nome, classe, e, completo=False):
        texto = f"{nome}: {e['titulo']}" if completo else e["titulo"]
        return (f"<a class='ev {classe}' href='e/{e['guid']}.html' title='{esc(nome)} · {esc(e['titulo'])}'>"
                f"<span class='estrelas' style='font-size:.7rem;letter-spacing:0'>{'★' * e['estrelas']}</span> "
                f"{esc(texto)}</a>")
    grades = []
    for m in meses:
        prox = (m.replace(day=28) + datetime.timedelta(days=4)).replace(day=1)
        primeiro = m - datetime.timedelta(days=(m.weekday() + 1) % 7)       # semana comeca no domingo
        celulas = ["<div class='sem'>" + s + "</div>" for s in ("dom", "seg", "ter", "qua", "qui", "sex", "sáb")]
        d = primeiro
        while d < prox or (d - primeiro).days % 7:
            classes = ["dia"] + (["fora"] if d.month != m.month else []) + (["hoje"] if d == h else []) \
                + (["passou"] if d < h else [])
            evs = "".join(ev_html(*x) for x in por_dia.get(d, [])[:4])
            mais = len(por_dia.get(d, [])) - 4
            celulas.append(f"<div class='{' '.join(classes)}'><div class='num'>{d.day}</div>{evs}"
                           + (f"<div class='num'>+{mais}</div>" if mais > 0 else "") + "</div>")
            d += datetime.timedelta(days=1)
        grades.append(f"<div class='mes cal-grade'><h2 class='serif'>{MESES[m.month - 1].capitalize()} de {m.year}</h2>"
                      f"<div class='cal'>{''.join(celulas)}</div></div>")
    # lista (celular): so de hoje em diante
    lista = []
    for d in sorted(k for k in por_dia if h <= k < meses[-1].replace(day=28) + datetime.timedelta(days=4)):
        lista.append(f"<h3>{d:%d/%m} · {('dom', 'seg', 'ter', 'qua', 'qui', 'sex', 'sáb')[(d.weekday() + 1) % 7]}</h3>"
                     + "".join(ev_html(*x, completo=True) for x in por_dia[d]))
    ics = f"{base}calendario.ics" if base else "calendario.ics"
    webcal = re.sub(r"^https?://", "webcal://", ics)
    legenda = ("<p class='legenda' style='text-align:left'>"
               "<span class='chave' style='background:var(--verm2)'></span>fim das inscrições"
               "<span class='chave' style='background:var(--cinza2)'></span>fim da isenção"
               "<span class='chave' style='background:var(--azul2)'></span>prova"
               "<span class='chave' style='background:var(--verde2)'></span>resultado final</p>")
    corpo = (cabecalho("", "calendario", contagem, atualizado)
             + "<main><div class='secao'><h2>Calendário</h2>"
             "<p>Prazos, provas e resultados dos editais abertos. Clique num evento para ver a ficha.</p>"
             f"<a class='botao' style='display:inline-block' href='{esc(webcal)}'>Assinar no Google Agenda / iPhone</a> "
             f"<a class='botao sec' style='display:inline-block' href='calendario.ics' download>Baixar .ics</a>"
             f"{legenda}</div>" + "".join(grades)
             + "<div class='mes lista-cal'>" + ("".join(lista) or "<p class='vazio'>Nenhum evento.</p>") + "</div></main>")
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
    paineis = hoje_html + "".join(_painel_itens(aba, por_aba[aba]) for aba in ("concursos", "farmacia", "editais", "posdocs"))
    corpo = (cabecalho("", "hoje", contagem, atualizado) + "<main>" + paineis
             + _painel_artigos(artigos) + _painel_feeds(grupos, sufixo)
             + "<p class='legenda'>★★★★★ alta · ★★★★☆ boa · ★★★☆☆ média · ★★☆☆☆ baixa · ★☆☆☆☆ muito baixa. "
               "Itens com poucas estrelas não saem; saem só os de inscrição encerrada. "
               "Em verde, os que apareceram na última atualização; esmaecidos, os que você já abriu "
               "(fica guardado neste navegador).</p></main>")
    (saida / "index.html").write_text(pagina("Meus feeds", corpo, JS_INDEX), encoding="utf-8")
