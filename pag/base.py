"""Base do gerador: constantes, datas, selos, rotas (enderecos das paginas), cabecalho, rodape,
esqueleto de pagina (pagina()), copia de site/ para docs/ e icones.

Os nomes de uma parte ficam visiveis nas outras: o paginas.py os compartilha ao importar."""
import datetime
import hashlib
import html
import re
import time
import unicodedata as _ud
from pathlib import Path
from urllib.parse import quote, urlsplit

import recorrentes as rec_mod
import resumir


FUSO = datetime.timezone(datetime.timedelta(hours=-3))
ABAS = [("hoje", "Hoje"), ("acompanhando", "Seguindo"), ("concursos", "Física"), ("farmacia", "Farmácia"),
        ("oportunidades", "Oportunidades"), ("especializacoes", "Especializações"), ("artigos", "Artigos"), ("feeds", "Feeds")]
SECOES = ("acompanhando", "concursos", "farmacia", "oportunidades")     # abas com itens (e secoes do Hoje)
INTRO = {
    "acompanhando": "O que você segue. Toque em ☆ Seguir num edital, numa oportunidade ou num pós-doc: ele aparece "
                    "aqui e na Agenda. Os concursos vêm com o calendário lido do edital, os documentos da página "
                    "oficial, o programa e as provas anteriores, tudo já reunido pelo site.",
    "concursos": "Editais de concursos para professor de Física abertos agora. Os filtros separam por instituição.",
    "posdocs": "Vagas de pós-doutorado no Brasil e no exterior.",
    "farmacia": "Concursos e vagas para Farmácia, mais as seleções da FADE na área de saúde.",
    "oportunidades": "Bolsas, editais e chamadas (CAPES, CNPq, FAPs do Nordeste, Oportunidades Docentes), FADE e ICTi "
                     "Itaú, e trabalhos extras pagos. Notícias de resultado e chamadas de outras áreas saem pelo filtro "
                     "(veja em O que o filtro tirou). Os pós-docs ficam na seção própria.",
    "especializacoes": "Especializações a distância em ensino de Física, Ciências, Matemática, Química e Astronomia "
                       "e em áreas próximas, que aceitam graduado em Física, conferidas na página oficial de cada "
                       "instituição. Particulares com IGC 4 ou 5 (ou 3, se de atuação nacional); públicas e gratuitas "
                       "sem corte de IGC. Primeiro o que é novo e os editais que a vigia achou; depois os cursos da lista conferida, da maior afinidade para a menor.",
}
DATAS = ["Inscrições", "Isenção da taxa", "Data da prova", "Resultado final"]
EVENTOS = {"Inscrições": ("Fim das inscrições", "insc"), "Isenção da taxa": ("Fim do pedido de isenção", "isen"),
           "Data da prova": ("Prova", "prova"), "Resultado final": ("Resultado final", "res")}
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
         "outubro", "novembro", "dezembro"]

# v142: o CSS e o JavaScript ficam em arquivos proprios, na pasta site/ (estilo.css, comum.js,
# index.js, busca.js, arquivo.js e limpar.js). O site os copia para docs/ e as paginas os carregam
# com ?v=<hash>, para o navegador pegar a versao nova quando eles mudam.
PASTA_SITE = Path(__file__).resolve().parent.parent / "site"
ARQ_CSS = "estilo.css"


def _bytes_site(nome):
    """v148: o estilo.css e montado juntando site/css/*.css em ordem (00-, 10-, 20-...).
    Cada parte e pequena: para mudar o visual, edite so a parte do assunto (veja ESTRUTURA.md)."""
    pasta_css = PASTA_SITE / "css"
    if nome == ARQ_CSS and pasta_css.is_dir():
        return "".join(f"/* ---- css/{f.name} ---- */\n" + f.read_text(encoding="utf-8")
                       for f in sorted(pasta_css.glob("*.css"))).encode("utf-8")
    return (PASTA_SITE / nome).read_bytes()


def _ler_site(nome):
    return _bytes_site(nome).decode("utf-8")


def esc(texto):
    # v157: "ơ"/"Ɵ" sao a ligadura "ti" mal lida de PDF (Cienơfico)
    return html.escape(str(texto or "").replace("ơ", "ti").replace("Ɵ", "ti"), quote=True)


def url_segura(url):
    return url if urlsplit(url or "").scheme in ("http", "https") else ""


def data_br(ts):
    return datetime.datetime.fromtimestamp(ts, FUSO).strftime("%d/%m/%Y")


def dia_de(ts):
    return datetime.datetime.fromtimestamp(ts, FUSO).date()


def hoje():
    return datetime.datetime.now(FUSO).date()


def dia_do_lote(ts):
    """Dia de um lote de artigos do dia. A selecao sai na rodada da noite (22h as 6h, ver
    gerar_feeds.artigos_do_dia): a das 22h-23h59 conta para a manha seguinte, como a da 0h."""
    return (datetime.datetime.fromtimestamp(ts, FUSO) + datetime.timedelta(hours=2)).date()


def lotes_de_artigos(artigos):
    """[(dia, [artigos])], um bloco por lote publicado (os mais novos primeiro).
    v135: antes agrupava pela data do calendario, e duas noites seguidas (uma publicada depois da 0h,
    a outra antes) caiam no mesmo dia: dois lotes de 5 sob um titulo so. Agora cada lote e um bloco:
    os 5 de um lote saem com segundos de diferenca, entao uma pausa de mais de 1 h comeca outro lote."""
    lotes, ant = [], None
    for a in artigos:
        ts = a.get("data")
        d = dia_do_lote(ts) if ts else None
        if not lotes or lotes[-1][0] != d or (ts and ant and abs(ant - ts) > 3600):
            lotes.append((d, []))
        lotes[-1][1].append(dict(a, _dia=d))
        ant = ts or ant
    return lotes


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
    if e.get("andamento"):          # v138: inscricoes encerradas, concurso ainda em andamento
        prox = (e["andamento"] or {}).get("prox")
        if prox:
            dias = (dia_de(prox[0]) - hoje()).days
            quando = "hoje" if dias == 0 else "amanhã" if dias == 1 else data_br(prox[0])[:5]
            return (f"<span class='prazo andamento' title='Inscrições encerradas. Próxima etapa: {esc(prox[1])}, "
                    f"{data_br(prox[0])}'>em andamento · {esc(prox[1][:40])} {quando}</span>")
        return "<span class='prazo andamento'>em andamento · aguardando resultado</span>"
    if e.get("continua"):           # v163: especializacao de matricula continua (Unyleya, FAVENI...): nunca sai
        conf = ((e.get("_esp") or {}).get("conferido") or "")
        conf = f" · conferida {conf[8:10]}/{conf[5:7]}" if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(conf)) else ""
        return (f"<span class='prazo abre' title='Matrícula aberta o ano todo. Se a página do curso sair do ar, o cartão "
                f"ganha o selo link fora do ar.'>matrícula contínua{conf}</span>")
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
                f'prazo não identificado · sai {"hoje" if dias == 0 else "amanhã" if dias == 1 else f"em {dias} dias"}</span>')
    return ""


def selo_publicado(e, longo=False):
    """v170 (Diego, 24/12/2026): data em que a fonte publicou a noticia ou o edital, quando a fonte informa."""
    ts = e.get("publicado")
    if not ts or e.get("_esp") or ts > time.time() + 86400:
        return ""
    d = data_br(ts)
    curto = d if longo or dia_de(ts).year != hoje().year else d[:5]
    return (f"<span class='tag pub' title='Data em que a fonte publicou ({esc(d)})'>"
            f"{'Publicado em ' if longo else 'publicado '}{curto}</span>")


def estrelas(n):
    return "★" * n + "☆" * (5 - n)


def afinidade(n, pts=None, dica="", mini=False):
    """v136: afinidade em 5 barrinhas (o mesmo desenho dos passos do funil dos previstos).
    As estrelas continuam no texto (leitores de tela, busca e copiar/colar)."""
    n = max(0, min(5, int(n or 0)))
    barras = "".join(f"<i class='{'ok' if i < n else ''}'></i>" for i in range(5))
    rot = "" if mini else (f"<span>afinidade {n}/5" + (f" · {pts} pt{'' if abs(int(pts)) == 1 else 's'}" if pts is not None else "") + "</span>")
    return (f"<span class='afin a{n}{' mini' if mini else ''}' title='{esc(dica or f'afinidade {n} de 5')}'>"
            f"<span class='estrelas' aria-label='{n} de 5 estrelas'>{estrelas(n)}</span>{barras}{rot}</span>")


HORAS_ATUALIZA = (0, 7, 11, 14, 17, 20)   # horarios da atualizacao automatica (Brasilia), aos 17 min


def proxima_atualizacao():
    agora = datetime.datetime.now(FUSO)
    hora = next((h for h in HORAS_ATUALIZA if h > agora.hour), None)
    return f"{hora}h17" if hora is not None else "0h17"


def _novos_menu(contagem, aba):
    if aba in (contagem.get("_ids") or {}):      # v154: conta pelos mesmos itens do numero da aba
        return len(contagem["_ids"][aba][1])
    n = contagem.get(aba + "_novos") or 0
    return n + (contagem.get("oportunidades_novos") or 0) if aba == "concursos" else n


def _hora_atualizado(atualizado):
    """v143 (L8): a data aparece uma vez so (o Hoje ja diz o dia); no topo fica so a hora, ou dia e hora."""
    m = re.match(r"(\d\d/\d\d)/(\d{4}) às (\S+)$", str(atualizado or ""))
    if not m:
        return str(atualizado or "")
    return f"às {m.group(3)}" if m.group(1) == f"{hoje():%d/%m}" else f"em {m.group(1)} às {m.group(3)}"


# v146: cada secao e uma pagina de verdade, com endereco limpo e sem # (fisica/, fisica/previstos/, seguindo/...).
# Os ids internos dos paineis nao mudam. Enderecos antigos com # (#concursos, #fisica/artigos, #acompanhando...)
# sao levados ao novo pelo comum.js.
ROTAS = {("hoje", 0): "", ("acompanhando", 0): "seguindo/",
         ("concursos", 0): "fisica/", ("concursos", 1): "fisica/previstos/",
         ("posdocs", 0): "fisica/posdocs/", ("posdocs", 1): "fisica/posdocs/temas/",
         ("oportunidades", 0): "fisica/oportunidades/", ("oportunidades", 1): "fisica/oportunidades/temas/",
         ("especializacoes", 0): "fisica/especializacoes/", ("estudos", 0): "fisica/estudos/",
         ("artigos", 0): "fisica/artigos/", ("artigos", 1): "fisica/artigos/temas/",
         ("farmacia", 0): "farmacia/", ("farmacia", 1): "farmacia/previstos/",
         ("acompanhando", 1): "seguindo/agenda/", ("feeds", 0): "feeds/", ("busca", 0): "busca/"}
_GRUPO_ABA = {"oportunidades": "concursos", "posdocs": "concursos", "artigos": "concursos", "especializacoes": "concursos", "estudos": "concursos"}
# pagina sendo gravada agora (escrever_site muda): a subpagina aberta e a secao marcada saem prontas no HTML
_GER = {"aba": None, "pag": None}


def rota(aba, pag=0):
    """Endereco (relativo a raiz do site) de um painel e subpagina. O Hoje e a propria raiz ("./")."""
    r = ROTAS.get((aba, pag))
    if r is None:
        r = ROTAS.get((aba, 0), aba + "/")
    return r or "./"


def rota_area(aba):
    """Endereco do comeco da area de uma aba (fisica/, farmacia/, seguindo/...)."""
    return rota(aba)


# v146: um icone por aba (no celular a barra fica no pe da tela, com o icone e o nome pequeno embaixo)
_IC = {"hoje": "<circle cx='12' cy='12' r='4'/><path d='M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4'/>",
       "acompanhando": "<path d='M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z'/>",
       "concursos": "<circle cx='12' cy='12' r='1.6'/><ellipse cx='12' cy='12' rx='9.5' ry='3.8'/><ellipse cx='12' cy='12' rx='9.5' ry='3.8' transform='rotate(60 12 12)'/><ellipse cx='12' cy='12' rx='9.5' ry='3.8' transform='rotate(120 12 12)'/>",
       "farmacia": "<rect x='3' y='8.5' width='18' height='7' rx='3.5' transform='rotate(-45 12 12)'/><path d='M9.5 9.5l5 5'/>",
       "calendario": "<rect x='3.5' y='5' width='17' height='15.5' rx='2.5'/><path d='M3.5 10h17M8 3v4M16 3v4'/>",
       "feeds": "<path d='M5 11a8 8 0 0 1 8 8M5 5a14 14 0 0 1 14 14'/><circle cx='6' cy='18' r='1.6'/>"}


# v163: icones das sub-abas (barra de secoes de Fisica e Farmacia, Lista | Agenda, Artigos | Temas), no mesmo
# traco dos icones das abas; SVG embutido (a politica de seguranca do site so aceita 'self')
_IC_SEC = {"Editais": "<path d='M7 3h7l4 4v14H7z'/><path d='M14 3v4h4M9.5 12h6M9.5 15.5h6'/>",
           "Previstos": "<circle cx='12' cy='12' r='8.5'/><path d='M12 7.5V12l3 2'/>",
           "Pós-docs": "<path d='M2.5 9.5L12 5l9.5 4.5L12 14z'/><path d='M6.5 11.5V16c1.8 1.6 3.6 2.3 5.5 2.3s3.7-.7 5.5-2.3v-4.5M21.5 9.5v5'/>",
           "Oportunidades": "<circle cx='12' cy='12' r='8.5'/><circle cx='12' cy='12' r='4.5'/><circle cx='12' cy='12' r='.8'/>",
           "Especializações": "<path d='M4 5.5C6.5 4.5 9.5 4.5 12 6c2.5-1.5 5.5-1.5 8-.5V19c-2.5-1-5.5-1-8 .5-2.5-1.5-5.5-1.5-8-.5z'/><path d='M12 6v13.5'/>",
           "Estudos": "<path d='M3 7l9-4 9 4-9 4z'/><path d='M7 9.5V15c1.6 1.4 3.3 2 5 2s3.4-.6 5-2V9.5'/>",
           "Artigos": "<rect x='4.5' y='3.5' width='15' height='17' rx='2'/><path d='M8 8h8M8 11.5h8M8 15h5'/>",
           "Temas": "<path d='M3.5 12.2V4.5a1 1 0 0 1 1-1h7.7l8.3 8.3-8.7 8.7z'/><circle cx='8' cy='8' r='1.3'/>",
           "Lista": "<path d='M9 6.5h11M9 12h11M9 17.5h11'/><circle cx='4.8' cy='6.5' r='.9'/><circle cx='4.8' cy='12' r='.9'/><circle cx='4.8' cy='17.5' r='.9'/>",
           "Agenda": _IC["calendario"]}


def icone_sec(nome):
    """Icone pequeno de uma sub-aba, pelo nome (Editais, Previstos, Pos-docs...); nome sem icone: nada."""
    d = _IC_SEC.get(re.sub(r"<[^>]+>|\s*\d+\s*$", "", nome or "").strip())
    return (f"<svg class='ic-sec' viewBox='0 0 24 24' aria-hidden='true' fill='none' stroke='currentColor' stroke-width='1.8' "
            f"stroke-linecap='round' stroke-linejoin='round'>{d}</svg>") if d else ""


def _icone(aba):
    return (f"<svg class='ic' viewBox='0 0 24 24' aria-hidden='true' fill='none' stroke='currentColor' stroke-width='1.8' "
            f"stroke-linecap='round' stroke-linejoin='round'>{_IC.get(aba, '')}</svg>")


def cabecalho(raiz, ativa, contagem, atualizado):
    # v158: ficha de oportunidade, pos-doc, artigo ou previsto acende a aba Fisica
    ativa = "concursos" if ativa in ("oportunidades", "artigos", "posdocs", "previstos", "especializacoes", "estudos") else ativa
    inicio = raiz or "./"        # v144: a pagina inicial e a pasta (sem /index.html no endereco)
    links = []
    for aba, nome in ABAS:
        if aba in ("oportunidades", "especializacoes", "artigos", "feeds"):   # v161: Especializacoes tambem e secao de Fisica; v136: secoes da aba Fisica; v151: Feeds vira o botao Feed RSS do topo
            continue
        n = contagem.get(aba)
        if aba == "concursos":
            n = (n or 0) + (contagem.get("oportunidades") or 0) or None
        # v154: ids dos itens contados (e dos novos), para o cedo.js descontar os ja lidos
        ids, novos = (contagem.get("_ids") or {}).get(aba, (None, None))
        if ids is not None:
            n = len(ids) or None
        dados = (f" data-ids='{' '.join(ids)}' data-novos='{' '.join(novos)}'" if ids is not None else "")
        if aba == "acompanhando" and contagem.get("_seg") is not None:
            # v156: novidades de cada concurso (id:ids), para o cedo.js acender o +N com o que voce segue
            seg = ";".join(f"{k}:{','.join(v)}" for k, v in contagem["_seg"].items() if v)
            dados += f" data-seg='{esc(seg)}' data-segfixos='{esc(','.join(contagem.get('_segfixos') or []))}'"
        links.append(f"<a href='{raiz}{rota_area(aba)}' data-aba='{aba}'{dados}"
                     f"{' class=ativa aria-current=page' if aba == ativa else ''}>{_icone(aba)}<span class='rot'>{nome}</span>"
                     + (f"<span class='n'>{n or ''}</span>" if n or aba != 'acompanhando' else "<span class='n vazia'>·</span>")
                     + (f"<span class='n nv'>+{_novos_menu(contagem, aba)}</span>" if _novos_menu(contagem, aba) else "")
                     + "</a>")
    return (f"<a class='pular' href='#conteudo'>Pular para o conteúdo</a><header class='topo'><div class='topo-in'>"
            f"<a class='marca' href='{inicio}'><img class='logo' src='{raiz}favicon.svg' alt='' width='34' height='34'>"
            "<span><b class='serif'>Meus feeds</b><small>Concursos, editais, pós-docs e artigos, "
            "em ordem de afinidade</small>"
            f"<small class='q-cel'><span class='pulso'></span>atualizado {esc(_hora_atualizado(atualizado))}</small></span></a>"
            "<button type='button' class='abrir-busca' aria-label='Abrir a busca' aria-expanded='false'>"
            "<svg class='ic-lupa' viewBox='0 0 24 24' aria-hidden='true' fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round'><circle cx='11' cy='11' r='6.5'/><path d='M16 16l4.5 4.5'/></svg>"
            "<svg class='ic-fechar' viewBox='0 0 24 24' aria-hidden='true' fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round'><path d='M6 6l12 12M18 6L6 18'/></svg></button>"
            f"<form class='busca' action='{raiz}busca/' role='search'>"
            "<input type='search' name='q' id='busca' placeholder='Buscar em tudo' "
            "autocomplete='off' enterkeyhint='search' aria-label='Buscar em todas as abas'></form>"
            f"<div class='quando' title='Atualizado em {esc(atualizado)}'><span class='pulso'></span>"
            f"<b><span class='q-pal'>atualizado </span>{esc(_hora_atualizado(atualizado))}</b></div>"
            # v151: os feeds saem das abas e viram um botao em destaque no topo (computador e celular)
            f"<a class='bt-rss{' ativa' if ativa == 'feeds' else ''}' href='{raiz}feeds/'"
            f"{' aria-current=page' if ativa == 'feeds' else ''} title='Assinar os feeds RSS do site'>"
            f"{_icone('feeds')}<span>Feed RSS</span></a></div></header>"
            f"<nav class='abas-faixa' aria-label='Abas do site'><div class='abas'>{''.join(links)}</div></nav>")


def redireciona(destino, titulo="Meus feeds"):
    """v157: endereco antigo terminado em .html leva ao novo (pasta), mantendo ?busca e #ancora."""
    return ("<!DOCTYPE html><html lang='pt-BR'><head><meta charset='utf-8'>"
            "<meta name='robots' content='noindex,nofollow'>"
            f"<meta http-equiv='refresh' content='0;url={destino}'><link rel='canonical' href='{destino}'>"
            f"<script>location.replace('{destino}'+location.search+location.hash)</script><title>{titulo}</title></head>"
            f"<body><a href='{destino}'>{titulo}</a></body></html>\n")


RODAPE = ("<footer class='rodape-site'><div class='rs-marca'><img src='{raiz}favicon.svg' alt='' width='28' height='28'>"
          "<div><b>Meus feeds</b><small>Gerado automaticamente a partir de páginas públicas. "
          "Confira sempre o edital oficial.</small></div></div>"
          "<nav class='rs-links' aria-label='Rodapé'><a href='{inicio}'>Hoje</a>"
          "<a href='{raiz}arquivo/'>Arquivo</a><a href='{raiz}saude/'>Saúde das fontes</a>"
          "<a href='{raiz}feeds/'>Feed RSS</a><a href='#' class='ao-topo'>Voltar ao topo ↑</a></nav></footer>")


# arquivos de site/ copiados para docs/ (o ?v= muda quando o conteudo muda)
ARQUIVOS_SITE = ("estilo.css", "cedo.js", "comum.js", "index.js", "busca.js", "arquivo.js", "limpar.js", "sw.js", "icone-512.png")


def _versao(nome):
    return hashlib.sha1(_bytes_site(nome)).hexdigest()[:8]


def escrever_arquivos_site(saida):
    """v142: copia o CSS e os scripts de site/ para docs/ (so regrava o que mudou)."""
    for nome in ARQUIVOS_SITE:
        dados = _bytes_site(nome)
        destino = saida / nome
        if not destino.exists() or destino.read_bytes() != dados:
            destino.write_bytes(dados)


def pagina(titulo, corpo, scripts=(), raiz="", aqui=""):
    """scripts: nomes de arquivos de site/ (alem de comum.js e limpar.js, que vao em todas as paginas)."""
    scripts = list(scripts)
    if "id='busca'" in corpo and "busca.js" not in scripts and "p-busca" not in corpo:
        scripts.append("busca.js")          # outras paginas: a busca do topo leva ao indice com ?q=
    tags = "".join(f"<script src='{raiz}{n}?v={_versao(n)}'></script>"
                   for n in ["comum.js"] + scripts + ["limpar.js"])
    # v146: pagina numa pasta (fisica/previstos/...): <base> faz todo link relativo partir da raiz do site;
    # os links de rolagem (#conteudo, topo) continuam na propria pagina.
    base = f"<base href='{'../' * aqui.count('/')}'>" if aqui else ""
    # v154: cedo.js logo depois da barra de abas: conta so o que nao foi lido e acerta lista/ocultos antes de pintar
    cedo = (f"<script src='{raiz}cedo.js?v={_versao('cedo.js')}" + ("&amp;o=1" if "index.js" in scripts else "") + "'></script>")
    if "</nav>" in corpo:
        corpo = corpo.replace("</nav>", "</nav>" + cedo, 1)
    html_ = ("<!DOCTYPE html><html lang='pt-BR'><head><meta charset='utf-8'>" + base +
            # pintado antes de tudo: no Firefox o instante entre uma pagina e outra fica com as cores do site
            "<style>html{background:#f4f5f8}@media (prefers-color-scheme:dark){html{background:#14161c}}</style>"
            # v146: sem JavaScript, some o que depende dele (Seguir, Ocultar, filtros, busca, copiar), em vez de botao morto
            "<noscript><style>.seguir,.ocultar,.ferramentas,form.busca,.abrir-busca,button.copiar,button.levar,.area-seguindo,"
            ".area-buscas,.stats .urg,.stats .seg,.seguidos-barra,.salvar-busca,.limpar-busca,.mostrar-ocultos,.so-js,.chips-rapidos,.filtros,.limpar-filtros"
            "{display:none}nav.abas-faixa .n:not(.vazia){visibility:visible!important}</style></noscript>"
            "<meta name='viewport' content='width=device-width,initial-scale=1,viewport-fit=cover,interactive-widget=resizes-content'>"
            "<meta name='color-scheme' content='light dark'><meta name='robots' content='noindex,nofollow,noarchive'><meta name='theme-color' content='#eceef6' media='(prefers-color-scheme: light)'><meta name='theme-color' content='#1d2029' media='(prefers-color-scheme: dark)'>"
            "<meta name='referrer' content='strict-origin-when-cross-origin'><meta http-equiv='Content-Security-Policy' content=\"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; worker-src 'self'; manifest-src 'self'; object-src 'none'; frame-src 'none'; base-uri 'self'; form-action 'self'\">"
            "<meta name='apple-mobile-web-app-title' content='Meus feeds'><meta name='application-name' content='Meus feeds'>"
            "<meta name='description' content='Concursos, editais, pós-docs e artigos em ordem de afinidade.'>"
            f"<link rel='icon' href='{raiz}favicon.svg' type='image/svg+xml'>"
            f"<link rel='icon' href='{raiz}icone-32.png' sizes='32x32' type='image/png'>"
            f"<link rel='apple-touch-icon' href='{raiz}icone-180.png'>"
            f"<link rel='manifest' href='{raiz}manifest.webmanifest'>"
            f"<title>{esc(titulo)}</title><link rel='stylesheet' href='{raiz}{ARQ_CSS}?v={_versao(ARQ_CSS)}'>"
            +
            f"</head><body>{corpo}{RODAPE.format(raiz=raiz, inicio=raiz or './')}{tags}</body></html>\n")
    return html_.replace("href='#", f"href='{aqui}#") if aqui else html_


# ---------------------------------------------------------------- icones
# v138: simbolo de feed (RSS) branco num quadrado indigo, a mesma cor de acento do site
# (favicon da aba do navegador, logo do topo e icone da tela inicial do celular).
# v153: marcador (o que voce segue) com estrela (afinidade), no lugar do icone generico de RSS
FAVICON_SVG = """<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'><defs><linearGradient id='g' x1='0' y1='0'
x2='1' y2='1'><stop offset='0' stop-color='#4f46e5'/><stop offset='1' stop-color='#312e81'/></linearGradient></defs>
<rect width='64' height='64' rx='15' fill='url(#g)'/><path d='M19 11h26a3 3 0 0 1 3 3v40l-16-10-16 10V14a3 3 0 0 1 3-3z' fill='#fff'/>
<path d='M32.00 18.50L34.70 25.28L41.99 25.76L36.37 30.42L38.17 37.49L32.00 33.60L25.83 37.49L27.63 30.42L22.01 25.76L29.30 25.28Z' fill='#e3a63b'/></svg>"""
ICONES_PNG = {
    32: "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",
    180: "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",
    192: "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",
}


def escrever_icones(saida):
    import base64
    (saida / "favicon.svg").write_text(FAVICON_SVG, encoding="utf-8")
    for n, dados in ICONES_PNG.items():
        (saida / f"icone-{n}.png").write_bytes(base64.b64decode(dados))
    (saida / "manifest.webmanifest").write_text(
        '{"name":"Meus feeds","short_name":"Meus feeds","start_url":"./","display":"standalone",'
        '"id":"./","scope":"./","lang":"pt-BR","background_color":"#f4f5f8","theme_color":"#eceef6",'
        '"description":"Concursos, editais, pós-docs e artigos em ordem de afinidade",'
        '"icons":[{"src":"icone-192.png","sizes":"192x192","type":"image/png","purpose":"any"},'
        '{"src":"icone-512.png","sizes":"512x512","type":"image/png","purpose":"any"},'
        '{"src":"icone-180.png","sizes":"180x180","type":"image/png"}]}', encoding="utf-8")


# ---------------------------------------------------------------- ficha
