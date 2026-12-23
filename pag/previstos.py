"""Previstos (concursos anunciados, em funil) e o Radar do Hoje.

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


_SITUACAO = {"edital": ("Edital publicado", "ed"), "banca": ("Banca definida", "ba"), "autorizado": ("Autorizado", "au"),
             "recursos": ("Cargos liberados", "re"), "anunciado": ("Anunciado", "an"),
             "encerrado": ("Encerrado", "en")}
_TIPO = {"escola": "Rede de ensino", "universidade": "Universidade", "instituto": "Instituto federal",
         "militar": "Forças Armadas", "nacional": "Nacional", "saude": "Saúde estadual",
         "federal": "Órgão federal", "pericia": "Perícia oficial"}


_LEGENDA_PREV = {
    "concursos": "Concursos de professor de Física que ainda não têm edital",
    "farmacia": "Concursos com vagas para farmacêutico, no Nordeste ou nacionais, que ainda não têm edital",
}

# v134: os previstos viram um funil de 3 etapas, da mais incerta a mais perto do edital.
# "recursos" (cargos liberados, so das linhas manuais antigas) fica junto de "autorizado".
_FUNIL = [("anunciado", "Anunciado", "uma fonte confiável diz que vai ter concurso"),
          ("autorizado", "Autorizado", "o governo ou o conselho autorizou as vagas"),
          ("banca", "Banca definida", "a banca foi escolhida: falta só o edital")]
_ETAPA_FUNIL = {"anunciado": 0, "recursos": 1, "autorizado": 1, "banca": 2, "edital": 2}
DIAS_PREV_NOVO = 7


HORAS_PREV_HOME = 20         # v142: previsto so aparece no Hoje se o cartao mudou nesta janela


def _prev_novo(x):
    return bool(x.get("nasceu")) and time.time() - x["nasceu"] < DIAS_PREV_NOVO * 86400


def id_previsto(x):
    """v168: id do previsto (o mesmo de antes: 'p' + 10 digitos do sha1 do nome normalizado)."""
    return "p" + hashlib.sha1(norm(x["nome"]).encode()).hexdigest()[:10]


def _cartao_previsto(x, rotulo_aba=""):
    etapa = _ETAPA_FUNIL.get(x["situacao"], 0)
    rot, cls = _SITUACAO.get(x["situacao"], ("Previsto", "an"))
    novo = _prev_novo(x)
    passos = "".join(f"<i class='{'ok' if i <= etapa else ''}' title='{esc(n)}'></i>"
                     for i, (_, n, _) in enumerate(_FUNIL)) + "<i title='Edital'></i>"
    desde = f" desde {data_br(x['mudou'])}" if x.get("mudou") else ""
    dn = x.get("data_noticia")
    if dn and x.get("mudou") and x["mudou"] - dn > 30 * 86400:
        desde = f" · notícia mais recente de {data_br(dn)}"   # v158: notícia velha nao parece fato de agora
    linhas = [f"<div class='prev-passos'>{passos}<span>{esc(rot.lower())}{desde}</span></div>"]
    selos = []                                    # v136: o que a maquina conferiu
    if x.get("area_ok"):
        selos.append(f"<span class='prev-selo ok' title='a notícia cita vaga de {esc(x['area_ok'])}'>"
                     f"✓ cita {esc(x['area_ok'])}</span>")
    if x.get("confianca"):
        selos.append(f"<span class='prev-selo conf-{esc(_sem_acento_classe(x['confianca']))}' "
                     f"title='pelo peso das fontes: oficial 3, portal de concurso 2, jornal 1'>"
                     f"confiança {esc(x['confianca'])}</span>")
    if x.get("verificado"):
        selos.append(f"<span class='prev-selo' title='busquei prova, gabarito ou edital mais novos e não achei'>"
                     f"conferido em {data_br(x['verificado'])}</span>")
    if x.get("observacao"):
        selos.append(f"<span class='prev-selo obs'>{esc(x.get('obs_motivo') or 'área não confirmada')}</span>")
    if selos:
        linhas.append("<div class='prev-selos'>" + "".join(selos) + "</div>")
    if x.get("resumo"):
        alvo = x.get("link") or ""
        linhas.append("<p class='prev-resumo'>" + (f"<a href='{esc(url_segura(alvo))}' target='_blank' rel='noopener'>"
                                                     f"{esc(x['resumo'])}</a>" if url_segura(alvo) else esc(x["resumo"]))
                      + "</p>")
    info = [(k, x.get(c)) for k, c in (("Exigência", "exigencia"), ("Quando", "quando")) if x.get(c)]
    if x.get("noticia_fim"):
        info.append(("Na notícia", f"data mais recente citada: {data_br(x['noticia_fim'])}"))
    if info:
        linhas.append("<dl class='prev-info'>" + "".join(f"<dt>{k}</dt><dd>{esc(v)}</dd>" for k, v in info) + "</dl>")
    # fonte visivel sempre: os sites das noticias mais recentes (uma por site), cada um com link
    fontes = [f for f in x.get("fontes") or [] if url_segura(f.get("l") or "")]
    if not fontes and url_segura(x.get("link") or ""):
        host = urlsplit(x["link"]).netloc.removeprefix("www.").removeprefix("site.")
        fontes = [{"f": x.get("fonte") or host, "l": x["link"], "t": x.get("resumo") or "", "d": None}]
    if fontes:
        n = x.get("n_noticias") or len(fontes)
        links = ", ".join(f"<a href='{esc(url_segura(f['l']))}' target='_blank' rel='noopener' title='{esc(f.get('t') or '')}'>"
                          f"{esc(f.get('f') or 'fonte')}</a>" for f in fontes)
        linhas.append(f"<div class='prev-rodape'>{n} notícia{'s' if n != 1 else ''} · Fontes: {links}</div>")
    return (f"<article class='prev prev-{cls}{' prev-novo' if novo else ''}' data-s='{esc(x['situacao'])}' "
            f"data-id='{id_previsto(x)}' id='{id_previsto(x)}'"
            + attrs_busca(x["nome"], _TIPO.get(x.get("tipo"), x.get("tipo") or ""), "",
                          " ".join(str(x.get(k) or "") for k in ("resumo", "exigencia", "quando", "area_ok")), "", "-")
            + ">"
            f"<div class='prev-topo'><span class='prev-tipo'>{esc((rotulo_aba + ' · ') if rotulo_aba else '')}"
            f"{esc(_TIPO.get(x.get('tipo'), x.get('tipo') or ''))}</span>"
            + ("<span class='selo-novo'>NOVO</span>" if novo else "") + "</div>"
            f"<h3>{esc(x['nome'])}</h3>" + "".join(linhas)
            # v158: Ocultar tambem nos previstos (o mesmo do cartao de edital)
            # v168: Seguir tambem nos previstos (entra em Seguindo; quando o edital sai, ele aparece em Editais)
            + f"<div class='card-acoes prev-acoes'><button class='seguir' data-f='{id_previsto(x)}' data-t='p' aria-pressed='false' "
              "title='Seguir: o previsto aparece em Seguindo'>☆ Seguir</button>"
              "<button class='ocultar' aria-label='Ocultar este item neste navegador' "
              "title='Tirar este item do site (neste navegador)'>✕ Ocultar</button></div></article>")


def _sem_acento_classe(txt):
    return {"média": "media"}.get(txt, re.sub(r"[^a-z]", "", str(txt).lower()))


def _rotulo_previstos(previstos):
    novos = sum(1 for x in previstos if _prev_novo(x))
    return (f"Previstos <span class='n'>{len(previstos)}</span>"
            + (f"<span class='n novos' title='novos nos últimos {DIAS_PREV_NOVO} dias'>+{novos}</span>" if novos else ""))


def _previstos_adiados(previstos, aba):
    """v144 (L10): a subpagina Previstos (funil) vai para docs/partes/ e so baixa quando abre ou quando a busca
    precisa dela; o rotulo com o numero continua na barra."""
    q = _quadro_previstos(previstos, aba)
    if not q:
        return ""
    return (q[0], _adiado(f"previstos-{aba}", q[1], busca=True))


def _quadro_previstos(previstos, aba="concursos"):
    """Subpagina "Previstos" de uma aba (Fisica, Farmacia): funil anunciado -> autorizado -> banca definida."""
    todos = [x for x in previstos or [] if (x.get("aba") or "concursos") == aba]
    previstos = [x for x in todos if not x.get("saiu") and not x.get("observacao")]
    observa = _observacao_previstos([x for x in todos if x.get("observacao") and not x.get("saiu")], aba)
    saidas = _saidas_previstos([x for x in todos if x.get("saiu")])
    como = ("<p class='legenda prev-legenda'>" + _LEGENDA_PREV.get(aba, "Concursos previstos")
            + ". Cada concurso aparece uma vez só, juntando todas as notícias sobre ele (Gran e Google Notícias, "
              "com peso pela confiabilidade do site). Ele anda da esquerda para a direita; quando o edital sai, "
              "deixa esta página e passa a aparecer em <b>Editais abertos</b>. Notícia de concurso de ano "
              "anterior, de prova ou de resultado não cria cartão; previsão com mais de 2 meses só entra depois "
              "de eu conferir que nada mais novo saiu. Em universidade e instituto federal o cartão só entra "
              "se alguma notícia citar vaga da sua área. As mudanças chegam também no feed "
              "<i>Previstos</i> desta aba (botão Feed RSS, no topo).</p>")
    if not previstos:                   # a subpagina aparece mesmo vazia, para nao sumir do site
        return (_rotulo_previstos([]), como + "<p class='vazio'>Nenhum concurso previsto no momento. Os cartões "
                "aparecem sozinhos quando sai notícia de um concurso previsto do Nordeste ou nacional (se for só "
                "anunciado, precisa ser confirmado por mais de uma fonte).</p>" + observa + saidas)
    colunas = []
    for i, (sit, nome, explica) in enumerate(_FUNIL):
        daqui = sorted((x for x in previstos if _ETAPA_FUNIL.get(x["situacao"], 0) == i),
                       key=lambda x: (not _prev_novo(x), -(x.get("mudou") or 0)))
        cls = _SITUACAO.get(sit, ("", "an"))[1]
        cards = "".join(_cartao_previsto(x) for x in daqui) or "<p class='funil-vazio'>Nenhum agora.</p>"
        colunas.append(f"<section class='funil-col prev-{cls}'><header class='funil-topo'>"
                       f"<span class='funil-passo'>{i + 1}</span><div><b>{nome}</b> <span class='n'>{len(daqui)}</span>"
                       f"<small>{explica}</small></div></header>{cards}</section>")
    fim = ("<div class='funil-fim'><span class='funil-passo'>4</span><div><b>Edital publicado</b>"
           "<small>sai daqui e vai para Editais abertos (com prazo e estrelas)</small></div></div>")
    html_ = como + f"<div class='funil'>{''.join(colunas)}</div>{fim}" + observa + saidas
    return (_rotulo_previstos(previstos), html_)


def _previstos_do_hoje(previstos, aba=None):
    """v136: bloco do Hoje com os previstos novos ou que avancaram, com o mesmo cartao do funil.
    v140: um bloco por area (aba). v142: so entra o cartao que nasceu ou mudou nas ultimas
    HORAS_PREV_HOME horas (a mesma janela de "novo" dos editais). Sem nada novo, nao aparece."""
    agora = time.time()
    def mexeu(x):
        return any(agora - (x.get(k) or 0) < HORAS_PREV_HOME * 3600 for k in ("nasceu", "mudou"))
    lista = [x for x in previstos or [] if not x.get("saiu") and not x.get("observacao")
             and (aba is None or (x.get("aba") or "concursos") == aba) and mexeu(x)]
    if not lista:
        return ""
    nomes = dict(ABAS)
    lista.sort(key=lambda x: (not _prev_novo(x), -_ETAPA_FUNIL.get(x["situacao"], 0), -(x.get("mudou") or 0)))
    novos = sum(1 for x in lista if _prev_novo(x))
    explica = (f"{novos} novo{'s' if novos != 1 else ''}" if novos else "") + \
              (" e " if novos and len(lista) > novos else "") + \
              (f"{len(lista) - novos} com atualização" if len(lista) > novos else "") + " desde ontem"
    abas = sorted({x.get("aba") or "concursos" for x in lista}, key=lambda a: [k for k, _ in ABAS].index(a)
                  if a in nomes else 99)
    links = " · ".join(f"<a href='{rota(a, 1)}'>{'ver o funil' if aba else 'funil de ' + nomes.get(a, a)} →</a>"
                       for a in abas)
    cards = "".join(_cartao_previsto(x, rotulo_aba="" if aba else nomes.get(x.get("aba") or "concursos"))
                    for x in lista[:6])
    mais = (f"<p class='legenda'>e mais {len(lista) - 6} na subpágina Previstos.</p>" if len(lista) > 6 else "")
    titulo = {"concursos": "Previstos de Física", "farmacia": "Previstos de Farmácia"}.get(aba, "Concursos previstos")
    return ("<div class='bloco bq bq-previstos'>" + _cab_bloco(titulo, len(lista), explica,
                                                                 f"<span class='bq-links'>{links}</span>")
            + f"<div class='prev-hoje'>{cards}</div>{mais}</div>")


def _radar_previstos(previstos, aba, so_link=False):
    """Linha "Radar" do Hoje: previstos novos ou que mudaram de etapa nos ultimos 7 dias (link para o funil)."""
    lista = [x for x in previstos or [] if (x.get("aba") or "concursos") == aba and not x.get("saiu")
             and not x.get("observacao")]
    if not lista:
        return ""
    agora = time.time()
    mexeu = sorted((x for x in lista if _prev_novo(x) or agora - (x.get("mudou") or 0) < DIAS_PREV_NOVO * 86400),
                   key=lambda x: -(x.get("mudou") or 0))
    ver = (f"<a class='radar-ver' href='{rota(aba, 1)}'>ver os {len(lista)} previsto"
           f"{'s' if len(lista) != 1 else ''} →</a>")
    if so_link and mexeu:            # v136: os novos ja estao em destaque no topo do Hoje
        return (f"<div class='radar'><span class='radar-rot'>Radar</span><span>{len(mexeu)} previsto"
                f"{'s' if len(mexeu) != 1 else ''} com novidade, mais abaixo em Concursos previstos</span>{ver}</div>")
    if not mexeu:
        return f"<div class='radar'><span class='radar-rot'>Radar</span><span>nenhum previsto novo nesta semana</span>{ver}</div>"
    itens = "".join(f"<li><a href='{rota(aba, 1)}'>{esc(x['nome'])}</a>"
                    f"<span class='radar-sit'>{'novo · ' if _prev_novo(x) else 'agora '}"
                    f"{esc(_SITUACAO.get(x['situacao'], ('previsto', ''))[0].lower())}</span></li>" for x in mexeu[:5])
    return (f"<div class='radar'><span class='radar-rot'>Radar</span><ul>{itens}</ul>{ver}</div>")


def _observacao_previstos(lista, aba):
    """v136: universidade/IF com noticia de previsao, mas sem confirmacao de vaga na area (fora do funil)."""
    if not lista:
        return ""
    area = {"concursos": "Física", "farmacia": "Farmácia"}.get(aba, "sua área")
    itens = "".join(
        f"<li><b>{esc(x['nome'])}</b> <span class='pts'>{esc(_SITUACAO.get(x['situacao'], ('previsto', ''))[0].lower())}</span><br>"
        + (f"<a href='{esc(url_segura(x['link']))}' target='_blank' rel='noopener'>{esc(x.get('resumo') or 'notícia')}</a>"
           if url_segura(x.get("link") or "") else esc(x.get("resumo") or ""))
        + (f" <span class='legenda'>({esc(x.get('fonte') or '')})</span>" if x.get("fonte") else "") + "</li>"
        for x in sorted(lista, key=lambda x: -(x.get("mudou") or 0)))
    return (f"<details class='prev-saidas prev-obs'><summary>Em observação ({len(lista)})</summary>"
            f"<ul>{itens}</ul><p class='legenda'>Universidades e institutos com concurso previsto, mas nenhuma "
            f"notícia lida até agora cita vaga de {area}. Se uma notícia citar, o cartão entra no funil sozinho; "
            "se uma notícia detalhar as vagas sem a sua área, ele sai.</p></details>")


def _saidas_previstos(saidas):
    """Lista recolhida dos cartoes que sairam nos ultimos 30 dias, com o motivo (para conferir a maquina)."""
    if not saidas:
        return ""
    itens = "".join(
        f"<li><b>{esc(s['nome'])}</b> <span class='pts'>{data_br(s['quando'])}</span><br>"
        f"<span class='legenda'>{esc(s['motivo'])}</span>"
        + (f" · <a href='{esc(s['link'])}' target='_blank' rel='noopener'>fonte</a>" if url_segura(s.get("link") or "") else "")
        + "</li>" for s in saidas)
    return (f"<details class='prev-saidas'><summary>Saíram recentemente ({len(saidas)})</summary>"
            f"<ul>{itens}</ul><p class='legenda'>Cartões que saíram nos últimos 30 dias e o motivo. "
            "Se algum saiu por engano, ele volta sozinho quando aparecer notícia nova.</p></details>")
