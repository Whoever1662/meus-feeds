"""Paginas do site (GitHub Pages): inicio com abas e uma ficha por edital.

Recebe os itens ja pontuados (estrelas) e os resumos guardados, e gera:
  docs/index.html      abas Concursos, Editais, Pos-docs, Artigos e Feeds
  docs/e/<guid>.html   ficha de cada item: datas, temas, links de inscricao...
Nao baixa nada: so formata o que o gerar_feeds.py ja juntou.
"""
import datetime
import html
import re
import time
from urllib.parse import quote, urlsplit

import resumir

FUSO = datetime.timezone(datetime.timedelta(hours=-3))
ABAS = [("concursos", "Concursos"), ("editais", "Editais"), ("posdocs", "Pós-docs"),
        ("artigos", "Artigos"), ("feeds", "Feeds")]
DATAS = ["Inscrições", "Isenção da taxa", "Data da prova", "Resultado final"]
INFO = ["Instituição", "Do que se trata", "Cargo e vagas", "Titulação exigida", "Remuneração",
        "Regime", "Taxa", "Etapas", "Local da prova", "Banca"]

CSS = """
:root{--bg:#f6f7fb;--card:#fff;--txt:#1d2433;--sub:#5d6678;--linha:#e3e6ee;--azul:#2f5bd3;
--azul2:#e8eefc;--estrela:#f2a900;--vermelho:#c92a2a;--verm2:#fdecec;--verde:#2b8a3e;--verde2:#e9f7ee;
--cinza2:#eef0f4;--sombra:0 1px 2px rgba(20,30,60,.06),0 4px 14px rgba(20,30,60,.05)}
@media (prefers-color-scheme:dark){:root{--bg:#11151c;--card:#1a1f29;--txt:#e6e9ef;--sub:#9aa3b5;
--linha:#2a3140;--azul:#7aa2ff;--azul2:#1f2a44;--verm2:#3a1f22;--vermelho:#ff8787;--verde2:#1d3324;
--verde:#69db7c;--cinza2:#252b37}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--txt);font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
a{color:var(--azul);text-decoration:none}a:hover{text-decoration:underline}
.topo{background:linear-gradient(135deg,#2f5bd3,#6a3fc8);color:#fff;padding:28px 16px 64px}
.topo h1{margin:0;font-size:1.7rem}.topo p{margin:.3rem 0 0;opacity:.9;font-size:.95rem}
.miolo{max-width:980px;margin:-44px auto 40px;padding:0 14px}
.abas{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:14px}
.abas button{border:0;border-radius:999px;padding:9px 16px;font:inherit;font-weight:600;cursor:pointer;
background:var(--card);color:var(--txt);box-shadow:var(--sombra)}
.abas button .n{font-weight:400;color:var(--sub);margin-left:4px}
.abas button.ativa{background:var(--azul);color:#fff}.abas button.ativa .n{color:#dfe6ff}
.painel{display:none}.painel.ativo{display:block}
.barra{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:4px 0 12px}
.chip{border:1px solid var(--linha);background:var(--card);color:var(--txt);border-radius:999px;
padding:4px 12px;font:inherit;font-size:.85rem;cursor:pointer}
.chip.ativo{background:var(--azul2);border-color:var(--azul);color:var(--azul);font-weight:600}
.barra input,.barra select{font:inherit;font-size:.9rem;padding:6px 10px;border-radius:10px;
border:1px solid var(--linha);background:var(--card);color:var(--txt)}
.barra input{flex:1;min-width:160px}
.card{background:var(--card);border-radius:14px;box-shadow:var(--sombra);padding:14px 16px;margin-bottom:10px;
display:grid;grid-template-columns:auto 1fr;gap:4px 16px;align-items:start}
.nota{text-align:center;min-width:86px;padding-top:2px}
.estrelas{color:var(--estrela);letter-spacing:1px;font-size:1rem;white-space:nowrap}
.pts{font-size:.78rem;color:var(--sub);margin-top:2px}
.card h3{margin:0;font-size:1rem;line-height:1.35}
.meta{display:flex;gap:6px;flex-wrap:wrap;margin-top:6px;font-size:.8rem}
.tag{background:var(--cinza2);color:var(--sub);border-radius:6px;padding:2px 8px}
.prazo{border-radius:6px;padding:2px 8px;font-weight:600}
.prazo.ok{background:var(--verde2);color:var(--verde)}
.prazo.urgente{background:var(--verm2);color:var(--vermelho)}
.prazo.nd{background:var(--cinza2);color:var(--sub);font-weight:400}
.motivos{font-size:.78rem;color:var(--sub);margin-top:6px}
.vazio{color:var(--sub);padding:20px;text-align:center}
.alerta{background:var(--card);border-left:4px solid var(--vermelho);border-radius:12px;padding:12px 16px;
box-shadow:var(--sombra);margin-bottom:16px}
.alerta summary{cursor:pointer}.alerta ul{margin:8px 0 0;padding-left:18px}.alerta li{margin:4px 0;font-size:.92rem}
.secao{background:var(--card);border-radius:14px;box-shadow:var(--sombra);padding:16px 18px;margin-bottom:14px}
.secao h2{font-size:1.05rem;margin:0 0 10px}
.secao ul{margin:0;padding-left:20px}
table.datas{width:100%;border-collapse:collapse}
table.datas td{padding:8px 6px;border-bottom:1px solid var(--linha);vertical-align:top}
table.datas td:first-child{color:var(--sub);width:34%}
dl{margin:0;display:grid;grid-template-columns:minmax(120px,30%) 1fr;gap:8px 14px}
dt{color:var(--sub)}dd{margin:0}
.botoes{display:flex;gap:8px;flex-wrap:wrap;margin-top:14px}
.botao{display:inline-block;background:var(--azul);color:#fff!important;border-radius:10px;padding:8px 14px;
font-weight:600;font-size:.9rem}
.botao.sec{background:var(--card);color:var(--azul)!important;border:1px solid var(--azul)}
.grande{font-size:1.15rem;font-weight:700}
.rodape{color:var(--sub);font-size:.8rem;text-align:center;margin-top:20px}
.temas li{margin:3px 0}
@media (max-width:560px){.card{grid-template-columns:1fr}.nota{text-align:left;display:flex;gap:10px;
align-items:baseline}dl{grid-template-columns:1fr}dt{font-weight:600;color:var(--txt)}}
"""

JS_DIAS = """
function dias(ts){var a=new Date(ts*1000),h=new Date();a.setHours(0,0,0,0);h.setHours(0,0,0,0);return Math.round((a-h)/864e5)}
document.querySelectorAll('.prazo[data-fim]').forEach(function(el){
 var d=dias(+el.dataset.fim),txt=el.dataset.txt;
 if(d<0){el.textContent=txt+' · '+(el.dataset.passou||'encerrado');el.className='prazo nd'}
 else{el.textContent=txt+(d==0?' · termina hoje':d==1?' · falta 1 dia':' · faltam '+d+' dias');
 el.className='prazo '+(d<=7?'urgente':'ok')}});
"""

JS_INDEX = """
function abrir(id){document.querySelectorAll('.painel').forEach(function(p){p.classList.toggle('ativo',p.id=='p-'+id)});
document.querySelectorAll('.abas button').forEach(function(b){b.classList.toggle('ativa',b.dataset.aba==id)});
history.replaceState(null,'','#'+id)}
document.querySelectorAll('.abas button').forEach(function(b){b.onclick=function(){abrir(b.dataset.aba)}});
var h=(location.hash||'#concursos').slice(1);abrir(document.getElementById('p-'+h)?h:'concursos');
document.querySelectorAll('.painel').forEach(function(p){
 var chips=p.querySelectorAll('.chip'),busca=p.querySelector('input'),ordem=p.querySelector('select'),
 lista=p.querySelector('.lista');if(!lista)return;var filtro='';
 function aplicar(){var q=(busca&&busca.value||'').toLowerCase();
  lista.querySelectorAll('.card').forEach(function(c){
   var ok=(!filtro||c.dataset.et==filtro)&&(!q||c.textContent.toLowerCase().indexOf(q)>=0);
   c.style.display=ok?'':'none'});}
 chips.forEach(function(ch){ch.onclick=function(){chips.forEach(function(x){x.classList.remove('ativo')});
  ch.classList.add('ativo');filtro=ch.dataset.et;aplicar()}});
 if(busca)busca.oninput=aplicar;
 if(ordem)ordem.onchange=function(){var cs=[].slice.call(lista.children);
  cs.sort(function(a,b){if(ordem.value=='prazo'){return (+a.dataset.ord||9e12)-(+b.dataset.ord||9e12)}
   return (+b.dataset.pts)-(+a.dataset.pts)||(+a.dataset.ord||9e12)-(+b.dataset.ord||9e12)});
  cs.forEach(function(c){lista.appendChild(c)})};
});
"""


def esc(texto):
    return html.escape(str(texto or ""), quote=True)


def url_segura(url):
    return url if urlsplit(url or "").scheme in ("http", "https") else ""


def data_br(ts):
    return datetime.datetime.fromtimestamp(ts, FUSO).strftime("%d/%m/%Y")


def selo_prazo(ts, rotulo="inscrições até", passou="encerrado"):
    """Selo com o prazo; o JavaScript atualiza o "faltam N dias" ao abrir a pagina."""
    if not ts:
        return '<span class="prazo nd">prazo não identificado</span>'
    txt = f"{rotulo} {data_br(ts)}"
    dias = (datetime.datetime.fromtimestamp(ts, FUSO).date() - datetime.datetime.now(FUSO).date()).days
    classe = "nd" if dias < 0 else "urgente" if dias <= 7 else "ok"
    fixo = (f"{txt} · {passou}" if dias < 0 else f"{txt} · termina hoje" if dias == 0
            else f"{txt} · falta 1 dia" if dias == 1 else f"{txt} · faltam {dias} dias")
    return (f'<span class="prazo {classe}" data-fim="{int(ts)}" data-txt="{esc(txt)}" '
            f'data-passou="{esc(passou)}">{esc(fixo)}</span>')


def estrelas(n):
    return "★" * n + "☆" * (5 - n)


def pagina(titulo, corpo, scripts="", raiz=""):
    return ("<!DOCTYPE html><html lang='pt-BR'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{esc(titulo)}</title><style>{CSS}</style></head><body>{corpo}"
            f"<script>{JS_DIAS}{scripts}</script></body></html>\n")


# ---------------------------------------------------------------- ficha

def _agenda(titulo, ts):
    """Link do Google Agenda com um evento de dia inteiro."""
    dia = datetime.datetime.fromtimestamp(ts, FUSO).date()
    datas = f"{dia:%Y%m%d}/{dia + datetime.timedelta(days=1):%Y%m%d}"
    return ("https://calendar.google.com/calendar/render?action=TEMPLATE"
            f"&text={quote(titulo[:120])}&dates={datas}")


def _nome_pdf(url):
    nome = url.rstrip("/").split("/")[-1].split("?")[0]
    nome = re.sub(r"\.pdf$", "", nome, flags=re.I).replace("_", " ").replace("-", " ")
    return (nome[:70] or "documento") + " (PDF)"


def ficha(e):
    """HTML da ficha de um item."""
    reg = e.get("registro") or {}
    campos = dict(resumir.campos_do_registro(reg))
    titulo = e["titulo"]
    partes = [f"<div class='topo'><p><a href='../index.html#{e['aba']}' style='color:#fff'>← Voltar</a></p>"
              f"<h1>{esc(titulo)}</h1><p><span class='estrelas' style='color:#ffd43b'>{estrelas(e['estrelas'])}</span> "
              f"{esc(e['ranking_nome'])} {esc(e['nivel'])} · {e['pontos']} pontos · {esc(e['etiqueta'])}</p></div>",
              "<div class='miolo'>"]

    # prazo em destaque + botoes
    fim = e.get("fim")
    caixa = [f"<div class='grande'>{selo_prazo(fim) if fim else 'Prazo de inscrição não identificado'}</div>"]
    botoes = []
    if url_segura(e["link"]):
        botoes.append(f"<a class='botao' href='{esc(e['link'])}'>Página do edital</a>")
    for texto, url in reg.get("inscricao") or []:
        if url_segura(url):
            botoes.append(f"<a class='botao' href='{esc(url)}'>Inscrição: {esc(texto)}</a>")
    if fim:
        botoes.append(f"<a class='botao sec' href='{esc(_agenda('Prazo: ' + titulo, fim))}'>"
                      "Pôr o prazo no Google Agenda</a>")
    caixa.append("<div class='botoes'>" + "".join(botoes) + "</div>")
    partes.append("<div class='secao'>" + "".join(caixa) + "</div>")

    if not campos:
        resumo = e.get("descricao_html") or ""
        resumo = re.sub(r"^<p><b>[^<]*(?:Afinidade|Importância)[^<]*</b>.*?</p>", "", resumo, flags=re.S)
        partes.append("<div class='secao'><h2>Resumo</h2>"
                      + (resumo or "<p>Este item ainda não foi lido. O sistema lê aos poucos os que "
                         "ficaram sem resumo; volte depois de algumas atualizações.</p>") + "</div>")
    else:
        # datas importantes
        linhas = []
        for rotulo in DATAS:
            if campos.get(rotulo):
                d = resumir.data_do_campo(reg, rotulo)
                prova = rotulo == "Data da prova"
                extra = selo_prazo(d[0], "em" if prova else "até", "já passou" if prova else "encerrado") if d else ""
                linhas.append(f"<tr><td>{esc(rotulo)}</td><td>{esc(campos[rotulo])}<br>{extra}</td></tr>")
        if linhas:
            partes.append("<div class='secao'><h2>Datas importantes</h2><table class='datas'>"
                          + "".join(linhas) + "</table></div>")
        # a vaga
        info = []
        for rotulo, valor in campos.items():
            if rotulo in DATAS or rotulo == "Temas da prova" or rotulo == "Isenção da taxa":
                continue
            if isinstance(valor, list):
                valor_html = "<ul>" + "".join(f"<li>{esc(v)}</li>" for v in valor) + "</ul>"
            else:
                valor_html = esc(valor)
            info.append(f"<dt>{esc(rotulo)}</dt><dd>{valor_html}</dd>")
        if info:
            partes.append("<div class='secao'><h2>Sobre a vaga</h2><dl>" + "".join(info) + "</dl></div>")
        temas = campos.get("Temas da prova")
        if temas:
            lista = temas if isinstance(temas, list) else [t.strip(" .") for t in re.split(r";|\n", temas) if t.strip(" .")]
            partes.append("<div class='secao'><h2>Temas da prova</h2><ul class='temas'>"
                          + "".join(f"<li>{esc(t)}</li>" for t in lista) + "</ul></div>")

    if e.get("motivos"):
        partes.append(f"<div class='secao'><h2>Por que {e['estrelas']} estrela{'s' if e['estrelas'] > 1 else ''}</h2>"
                      "<div class='meta'>" + "".join(f"<span class='tag'>{esc(m)}</span>" for m in e["motivos"])
                      + "</div></div>")
    pdfs = [u for u in (reg.get("pdfs") or re.findall(r'href="([^"]+\.pdf[^"]*)"', reg.get("html") or "", re.I))
            if url_segura(html.unescape(u))]
    if pdfs:
        partes.append("<div class='secao'><h2>Documentos</h2><ul>"
                      + "".join(f"<li><a href='{esc(html.unescape(u))}'>{esc(_nome_pdf(html.unescape(u)))}</a></li>"
                                for u in pdfs) + "</ul></div>")
    partes.append("<p class='rodape'>Extraído automaticamente da página e dos PDFs do edital. "
                  "Confira sempre no edital oficial.</p></div>")
    return pagina(titulo, "".join(partes))


# ---------------------------------------------------------------- inicio

def _card(e):
    fim = e.get("fim") or 0
    alvo = f"e/{e['guid']}.html"
    return (f"<div class='card' data-et='{esc(e['etiqueta'])}' data-pts='{e['pontos']}' data-ord='{int(fim)}'>"
            f"<div class='nota'><div class='estrelas' title='{esc(e['ranking_nome'])} {esc(e['nivel'])}'>"
            f"{estrelas(e['estrelas'])}</div><div class='pts'>{e['pontos']} pts</div></div>"
            f"<div><h3><a href='{alvo}'>{esc(e['titulo'])}</a></h3>"
            f"<div class='meta'><span class='tag'>{esc(e['etiqueta'])}</span>{selo_prazo(fim) if fim else selo_prazo(None)}</div>"
            + (f"<div class='motivos'>{esc('; '.join(e['motivos']))}</div>" if e.get("motivos") else "")
            + "</div></div>")


def _painel_itens(aba, itens):
    if not itens:
        return f"<section class='painel' id='p-{aba}'><p class='vazio'>Nada aberto agora.</p></section>"
    etiquetas = []
    for e in itens:
        if e["etiqueta"] not in etiquetas:
            etiquetas.append(e["etiqueta"])
    chips = "<button class='chip ativo' data-et=''>Todos</button>" + "".join(
        f"<button class='chip' data-et='{esc(t)}'>{esc(t)} "
        f"<span class='n'>{sum(1 for e in itens if e['etiqueta'] == t)}</span></button>" for t in etiquetas)
    ordem = sorted(itens, key=lambda e: (-e["pontos"], e.get("fim") or 9e12))
    return (f"<section class='painel' id='p-{aba}'><div class='barra'>{chips}</div>"
            "<div class='barra'><input type='search' placeholder='Buscar (instituição, área, cidade...)'>"
            "<select><option value='pts'>Mais estrelas primeiro</option>"
            "<option value='prazo'>Prazo mais próximo primeiro</option></select></div>"
            "<div class='lista'>" + "".join(_card(e) for e in ordem) + "</div></section>")


def _painel_artigos(artigos):
    if not artigos:
        return "<section class='painel' id='p-artigos'><p class='vazio'>Nenhum artigo publicado ainda.</p></section>"
    cards = []
    for a in artigos:
        m = re.match(r"^([★☆]{5})?\s*(.*)$", a.get("titulo", ""))
        titulo = m.group(2)
        nota = estrelas(a["_estrelas"]) if a.get("_estrelas") else (m.group(1) or "")
        quando = data_br(a["data"]) if a.get("data") else ""
        cards.append(f"<div class='card'><div class='nota'><div class='estrelas'>{nota or '—'}</div>"
                     f"<div class='pts'>{quando}</div></div><div><h3><a href='{esc(url_segura(a.get('link')))}'>"
                     f"{esc(titulo)}</a></h3><div class='motivos'>{esc((a.get('descricao') or '')[:260])}</div>"
                     "</div></div>")
    return ("<section class='painel' id='p-artigos'><p class='pts'>Os 5 mais próximos do seu trabalho a cada "
            "noite (os mais recentes primeiro).</p><div class='lista'>" + "".join(cards) + "</div></section>")


def _painel_feeds(grupos, sufixo):
    blocos = []
    for grupo, feeds in grupos.items():
        blocos.append(f"<div class='secao'><h2>{esc(grupo)}</h2><ul>" + "".join(
            f"<li><a href='{slug}.xml{sufixo}'>{esc(nome)}</a></li>" for nome, slug, _ in feeds) + "</ul></div>")
    return ("<section class='painel' id='p-feeds'><div class='secao'><p>Para o leitor de RSS: "
            "<a class='botao' href='feeds.opml' download='meus-feeds.opml'>Baixar todos os feeds (OPML)</a></p>"
            "<p class='pts'>Atualiza todo dia às 8h47, 12h47, 17h47 e 22h47 (horário de Brasília).</p></div>"
            + "".join(blocos) + "</section>")


def escrever_site(saida, entradas, artigos, grupos, sufixo, atualizado):
    """Grava index.html e as fichas; apaga fichas de itens que sairam."""
    pasta = saida / "e"
    pasta.mkdir(exist_ok=True)
    feitas = set()
    for e in entradas:
        if e["guid"] in feitas:
            continue
        feitas.add(e["guid"])
        (pasta / f"{e['guid']}.html").write_text(ficha(e), encoding="utf-8")
    for velho in pasta.glob("*.html"):
        if velho.stem not in feitas:
            velho.unlink()

    por_aba = {aba: [e for e in entradas if e["aba"] == aba] for aba, _ in ABAS}
    agora = time.time()
    perto = sorted((e for e in entradas if e.get("fim") and e["estrelas"] >= 3
                    and agora - 86400 < e["fim"] < agora + 10 * 86400),
                   key=lambda e: e["fim"])
    vistos, urgentes = set(), []
    for e in perto:
        if e["guid"] not in vistos:
            vistos.add(e["guid"])
            urgentes.append(e)
    alerta = ""
    if urgentes:
        alerta = (f"<details class='alerta' open><summary><b>Fecham nos próximos 10 dias "
                  f"({len(urgentes)})</b> <span class='pts'>só 3 estrelas ou mais</span></summary><ul>" + "".join(
            f"<li><span class='estrelas'>{estrelas(e['estrelas'])}</span> "
            f"<a href='e/{e['guid']}.html'>{esc(e['titulo'])}</a> {selo_prazo(e['fim'], 'até')}</li>"
            for e in urgentes[:8]) + "</ul></details>")
    contagem = {aba: len(por_aba[aba]) for aba, _ in ABAS}
    contagem["artigos"] = len(artigos)
    botoes = "".join(
        f"<button data-aba='{aba}'>{nome}" + (f"<span class='n'>{contagem[aba]}</span>" if aba != "feeds" else "")
        + "</button>" for aba, nome in ABAS)
    paineis = (_painel_itens("concursos", por_aba["concursos"]) + _painel_itens("editais", por_aba["editais"])
               + _painel_itens("posdocs", por_aba["posdocs"]) + _painel_artigos(artigos)
               + _painel_feeds(grupos, sufixo))
    corpo = (f"<div class='topo'><h1>Meus feeds</h1><p>Atualizado em {esc(atualizado)} (horário de Brasília) · "
             "concursos, editais e pós-docs em ordem de afinidade</p></div>"
             f"<div class='miolo'>{alerta}<nav class='abas'>{botoes}</nav>{paineis}"
             "<p class='rodape'>Estrelas: ★★★★★ alta · ★★★★☆ boa · ★★★☆☆ média · ★★☆☆☆ baixa · ★☆☆☆☆ muito baixa. "
             "Nada sai da lista por ter poucas estrelas; saem só os editais com inscrições encerradas.</p></div>")
    (saida / "index.html").write_text(pagina("Meus feeds", corpo, JS_INDEX), encoding="utf-8")
