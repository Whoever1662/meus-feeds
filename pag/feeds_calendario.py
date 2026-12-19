"""Pagina Feeds RSS, eventos e pagina Calendario, e os calendarios .ics de cada item.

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


_DESC_FEED = {"vagas-fisica": "Editais, previstos, pós-docs e bolsas de Física",
              "vagas-farmacia": "Editais e previstos de Farmácia",
              "especializacoes": "Especializações a distância: a lista conferida e os editais novos",
              "artigos-do-dia": "Os 5 artigos de cada dia e os avisos do sistema"}


def _painel_feeds(grupos, sufixo):
    """v142: os 3 feeds (Fisica, Farmacia, Artigos com os avisos) numa lista: abrir ou copiar o endereco."""
    def lista(feeds, classe="feeds-lista"):
        if not feeds:
            return "<p class='vazio'>Nenhum feed gerado ainda.</p>"
        return (f"<ul class='{classe}'>" + "".join(
            f"<li><span class='fl-ico' aria-hidden='true'></span><span class='fl-txt'><a href='{slug}.xml{sufixo}'>{esc(nome)}</a>"
            + (f"<small class='fl-desc'>{_DESC_FEED[slug]}</small>" if slug in _DESC_FEED else "")
            + f"</span><button class='acao copiar' data-href='{slug}.xml{sufixo}'>Copiar link</button></li>"
            for nome, slug, _, _ in feeds) + "</ul>")
    return ("<section class='painel' id='p-feeds'>"
            "<div class='pg-topo'><div><h2>Feeds RSS</h2>"
            "<p>Assine estes no seu leitor de RSS. Os de vagas trazem o tipo no começo de cada título: "
            "[EDITAL], [PÓS-DOC], [BOLSA], e os previstos trazem a etapa: [ANUNCIADO], [AUTORIZADO], "
            "[BANCA DEFINIDA]... O de artigos também traz os avisos do sistema, com [AVISO], quando "
            "alguma fonte para ou volta. O arquivo OPML traz todos de uma vez.</p></div>"
            "<a class='botao' href='feeds.opml' download='meus-feeds.opml'>Baixar todos (OPML)</a></div>"
            + lista(grupos["principais"])
            + "<div class='pg-bloco'><h3>Um item só</h3><p>Cada concurso tem um feed próprio, com os documentos "
            "novos da página oficial, os avisos de edital trocado e as próximas etapas. E cada concurso, "
            "oportunidade ou pós-doc tem um calendário próprio, para assinar no Google Agenda. Toque em "
            "<b>☆ Seguir</b> no item: aparecem o link do feed, o do calendário e o botão <b>Google Agenda</b>; "
            "eles também ficam na aba Seguindo. Não precisa de login.</p></div>"
            "<p class='legenda pg-nota'>Atualiza 6 vezes por dia: 0h17, 7h17, 11h17, 14h17, 17h17 e 20h17 "
            "(horário de Brasília). Os artigos do dia saem à 0h17.</p></section>")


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
        if e.get("andamento"):       # v138: etapas do concurso em andamento (lidas na pagina oficial)
            for t, n in e.get("etapas") or []:
                nn = resumir.sem_acento(n).lower()
                classe = "prova" if re.search(r"\bprova", nn) else "res"
                if (e["guid"], round(t), classe) not in vistos:
                    vistos.add((e["guid"], round(t), classe))
                    eventos.append((dia_de(t), n, classe, e))
    return sorted(eventos, key=lambda x: (x[0], -x[3]["estrelas"]))




DIAS_NO_CALENDARIO = 60
TIPO_CAL = {"insc": "fim inscrições", "abre": "início inscrições", "isen": "fim isenção", "prova": "prova",
            "res": "resultado", "etapa": "etapa"}


def _classe_etapa(n):
    nn = resumir.sem_acento(n).lower()
    return ("res" if re.search(r"resultado|gabarito|homolog|classifica", nn) else "prova" if re.search(r"\bprova", nn)
            else "isen" if "isen" in nn else "insc" if "inscri" in nn else "etapa")


def eventos_calendario(entradas, fichas):
    """v140: os eventos dos itens mais as etapas lidas na pagina oficial de cada concurso (fichas), para
    que um concurso seguido mostre o cronograma todo; no mesmo dia, o evento do item vale."""
    eventos = eventos_de(entradas)
    vistos = {(id_seguir(e), d) for d, _, _, e in eventos}
    por_ficha = {e.get("ficha"): e for e in entradas if e.get("ficha")}
    for k, f in (fichas or {}).items():
        if not _ID_OK.fullmatch(str(k)):
            continue
        base_e = por_ficha.get(k)
        for t, n in f.get("etapas") or []:
            d = dia_de(t)
            if (k, d) in vistos:
                continue
            vistos.add((k, d))
            pseudo = {"guid": k, "ficha": k, "titulo": f.get("nome") or k, "andamento": True,
                      "estrelas": base_e["estrelas"] if base_e else 3,
                      "etiqueta": base_e["etiqueta"] if base_e else "Concurso",
                      "href": f"e/{base_e['guid']}/" if base_e else "./#seguindo"}
            eventos.append((d, n, _classe_etapa(n), pseudo))
    return sorted(eventos, key=lambda x: (x[0], -x[3]["estrelas"]))
SEM_CURTO = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")


def _calendario(eventos):
    """v138: agenda dos proximos DIAS_NO_CALENDARIO dias, so com os dias que tem algo (e o de hoje),
    agrupada por mes; cada evento numa linha, com o tipo, a afinidade e o titulo."""
    h = hoje()
    ate = h + datetime.timedelta(days=DIAS_NO_CALENDARIO)
    por_dia = {}
    for d, nome, classe, e in eventos:
        if h <= d < ate:
            por_dia.setdefault(d, []).append((nome, classe, e))
    # v140: o calendario mostra so o que voce segue (o navegador esconde o resto e conta os eventos)
    topo = ("<div class='pg-topo'><div><h2>Agenda</h2>"
            f"<p class='cal-resumo'>Prazos, provas e resultados dos próximos {DIAS_NO_CALENDARIO} dias, só do que "
            "você segue.</p></div></div>"
            "<div class='cal-vazio' hidden><b>Sua agenda está vazia por enquanto.</b> Toque em <b>☆ Seguir</b> "
            "num <a href='fisica/'>edital</a>, numa <a href='fisica/oportunidades/'>oportunidade</a> ou num "
            "<a href='fisica/posdocs/'>pós-doc</a>: os prazos, provas e resultados dele aparecem aqui. Cada item seguido "
            "também tem um calendário próprio para assinar no Google Agenda.</div>")
    linhas, mes_atual = [], None
    for d in sorted(set(por_dia) | {h}):
        if d.month != mes_atual:
            mes_atual = d.month
            linhas.append(f"<h3 class='ag-mes'>{MESES[d.month - 1].capitalize()} de {d.year}</h3>")
        evs = por_dia.get(d, [])
        dias = (d - h).days
        quando = "hoje" if dias == 0 else "amanhã" if dias == 1 else f"em {dias} dias"
        itens = "".join(
            f"<a class='ag-ev' data-f='{esc(id_seguir(e))}' href='{esc(e.get('href') or 'e/' + e['guid'] + '/')}'>"
            f"<span class='ag-tipo t-{classe}'>{TIPO_CAL[classe]}</span>"
            + afinidade(e["estrelas"], mini=True) +
            f"<span class='ag-tit'>{esc(e['titulo'])}"
            + (f" <span class='ag-etapa'>· {esc(nome)}</span>" if e.get("andamento") else "") + "</span>"
            "</a>"
            for nome, classe, e in evs if id_seguir(e)) + "<span class='ag-nada'>nada marcado para hoje</span>"
        linhas.append(f"<div class='ag-dia{' hoje' if dias == 0 else ''}{' perto' if 0 < dias <= 7 else ''}'>"
                      f"<div class='ag-data'><b>{d.day}</b><span>{SEM_CURTO[d.weekday()]}</span></div>"
                      f"<div class='ag-evs'><div class='ag-quando'>{quando}</div>{itens}</div></div>")
    # v144 (L10): a agenda (todos os eventos, filtrados no navegador) so baixa quando ha algo seguido
    # v148: a agenda so aparece depois que o JavaScript separa o que voce segue; sem ele, um aviso curto
    return (topo + "<noscript><p class='cal-sem-js'>A agenda mostra só o que você segue, e Seguir precisa de "
            "JavaScript ligado. Cada edital, pós-doc e oportunidade tem também o seu calendário próprio na página "
            "dele.</p></noscript>" + _adiado("calendario", "<div class='agenda' hidden>" + "".join(linhas) + "</div>"))


def _redireciona_calendario(destino="seguindo/agenda/"):
    """v150: o Calendario virou a subaba Agenda de Seguindo; os enderecos antigos levam ate ela.
    destino e relativo a pagina (calendario.html na raiz, calendario/index.html uma pasta abaixo)."""
    return ("<!DOCTYPE html><html lang='pt-BR'><head><meta charset='utf-8'>"
            "<meta name='robots' content='noindex,nofollow'>"
            f"<meta http-equiv='refresh' content='0;url={destino}'>"
            f"<script>location.replace('{destino}')</script><title>Agenda</title></head>"
            f"<body><a href='{destino}'>Agenda</a></body></html>\n")


def _ics_item(k, nome, eventos, base):
    """v140: calendario de um item so (concurso, oportunidade ou pos-doc), para assinar no Google Agenda.
    Um arquivo por item, mesmo sem eventos ainda: a assinatura recebe as datas quando elas aparecerem."""
    def txt(s):
        return re.sub(r"([,;\\])", r"\\\1", str(s)).replace("\r", " ").replace("\n", " ")
    agora = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    linhas = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//meus-feeds//calendario//PT", "CALSCALE:GREGORIAN",
              "METHOD:PUBLISH", f"X-WR-CALNAME:{txt(nome)[:70]}", "X-WR-TIMEZONE:America/Sao_Paulo",
              "REFRESH-INTERVAL;VALUE=DURATION:PT6H", "X-PUBLISHED-TTL:PT6H"]
    usados = set()
    for d, rotulo, classe, e in eventos:
        if d < hoje() - datetime.timedelta(days=60):
            continue
        uid = f"{k}-{d:%Y%m%d}-{classe}"
        if uid in usados:
            continue
        usados.add(uid)
        ficha_url = base + (e.get("href") or f"e/{e['guid']}/")
        linhas += ["BEGIN:VEVENT", f"UID:{uid}@meus-feeds", f"DTSTAMP:{agora}",
                   f"DTSTART;VALUE=DATE:{d:%Y%m%d}", f"DTEND;VALUE=DATE:{d + datetime.timedelta(days=1):%Y%m%d}",
                   f"SUMMARY:{txt(rotulo + ' · ' + e['titulo'])[:240]}",
                   f"DESCRIPTION:{txt(e.get('etiqueta') or '')} · {txt(ficha_url)}", f"URL:{ficha_url}", "END:VEVENT"]
    linhas.append("END:VCALENDAR")
    return "\r\n".join(_dobrar(x) for x in linhas) + "\r\n"


def _dobrar(linha):
    """Linhas do .ics com no maximo 75 bytes (RFC 5545): o resto continua na linha seguinte, com um espaco."""
    b = linha.encode("utf-8")
    if len(b) <= 75:
        return linha
    partes, atual = [], b""
    for ch in linha:
        c = ch.encode("utf-8")
        if len(atual) + len(c) > (75 if not partes else 74):
            partes.append(atual.decode("utf-8"))
            atual = b""
        atual += c
    partes.append(atual.decode("utf-8"))
    return "\r\n ".join(partes)


def escrever_calendarios(saida, entradas, fichas, eventos, base):
    """v140: docs/cal/<id>.ics para cada concurso com ficha e cada oportunidade ou pos-doc listado. O
    calendario geral (calendario.ics) saiu. Arquivo de item que saiu da lista fica enquanto tiver evento
    dos ultimos 30 dias (quem assinou ainda ve o resultado) e depois e apagado."""
    pasta = saida / "cal"
    pasta.mkdir(exist_ok=True)
    nomes = {k: f.get("nome") or k for k, f in (fichas or {}).items() if _ID_OK.fullmatch(str(k))}
    for e in entradas:
        k = id_seguir(e)
        if k and k not in nomes:
            nomes[k] = e["titulo"]
    por_id = {}
    for ev in eventos:
        por_id.setdefault(id_seguir(ev[3]), []).append(ev)
    for k, nome in nomes.items():
        novo = _ics_item(k, nome, por_id.get(k, []), base)
        arq = pasta / f"{k}.ics"
        velho = arq.read_text(encoding="utf-8") if arq.exists() else ""
        if re.sub(r"DTSTAMP:\S+", "", velho) != re.sub(r"DTSTAMP:\S+", "", novo):   # sem commit a toa
            arq.write_text(novo, encoding="utf-8")
    limite = (hoje() - datetime.timedelta(days=30)).strftime("%Y%m%d")
    for arq in pasta.glob("*.ics"):
        if arq.stem in nomes:
            continue
        datas = re.findall(r"DTSTART;VALUE=DATE:(\d{8})", arq.read_text(encoding="utf-8", errors="replace"))
        if not datas or max(datas) < limite:
            arq.unlink()
    velho = saida / "calendario.ics"
    if velho.exists():
        velho.unlink()


# ---------------------------------------------------------------- tudo
