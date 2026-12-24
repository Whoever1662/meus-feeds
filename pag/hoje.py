"""Pagina Hoje (inicio) e a navegacao dentro de cada area (Fisica, Farmacia).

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


def _painel_hoje(por_aba, artigos, eventos, contagem, previstos=None):
    """v140: o Hoje numa ordem fixa e previsivel, sem item repetido:
    1. Seguindo: o que voce segue, com a proxima data (montado no navegador);
    2. Fecham nos proximos 7 dias: so as inscricoes do que voce segue (filtradas no navegador);
    3. Fisica e depois Farmacia: um atalho por secao, com quantos itens tem e quantos sao novos, e logo
       abaixo as novidades daquela area (so as secoes com algo novo, sempre na mesma ordem);
    4. v144: os artigos do dia, por ultimo."""
    h = hoje()
    unicos = {e["guid"]: e for aba in por_aba for e in por_aba[aba]}.values()
    novos_total = sum(1 for e in unicos if e.get("novo"))
    partes = [f"<section class='painel' id='p-hoje'><div class='hoje-topo'>"
              f"<h1 class='serif'>{DIAS_SEMANA[h.weekday()].capitalize()}, {h.day} de {MESES[h.month - 1]}</h1>"
              + (f"<p>{novos_total} ite{'ns' if novos_total != 1 else 'm'} novo{'s' if novos_total != 1 else ''} "
                 "desde a última atualização.</p></div>" if novos_total else
                 "<p>Nada novo desde a última atualização.</p></div>")]   # v165: uma linha so

    # 1. Seguindo
    seg = ""
    docs = [e for e in por_aba.get("acompanhando") or [] if e.get("novo")]
    if docs:          # documentos novos dos concursos da lista fixa (se houver)
        seg = ("<div class='bloco bq bq-acompanhando'>"
               + _cab_bloco(_NOME_HOJE["acompanhando"], len(docs), "documentos novos desde a última atualização",
                            "<a href='seguindo/'>ver →</a>")
               + "<div class='lista-compacta'>" + "".join(_card_compacto(e) for e in docs) + "</div></div>")
    # v165: um titulo so ("Seguindo" + quantos + link); a area some enquanto voce nao segue nada
    partes.append(_area_hoje("acompanhando area-seguindo", "Seguindo",
                  "<div class='hoje-seguindo'><ul><li class='seg-vazio'>Você ainda não segue "
                  "nada.</li></ul></div>" + seg,
                  "<span class='seg-resumo'></span><a href='seguindo/'>abrir Seguindo →</a>"))

    partes.append("<div class='area area-buscas' id='hoje-buscas' hidden><h2 class='area-tit'><span></span>Minhas buscas</h2>"
                  "<ul class='minhas-buscas'></ul></div>")

    # Novidades de cada area (v144: ficam dentro da area, logo abaixo dos atalhos)
    def bloco_novos(aba, nome):
        itens = por_aba.get(aba) or []
        novos = sorted((e for e in itens if e.get("novo")), key=lambda e: (-e["pontos"], e.get("fim") or 9e12))
        if not novos:
            return ""
        fortes = sum(1 for e in novos if e["estrelas"] >= 4)
        explica = (f"novo{'s' if len(novos) != 1 else ''} desde a última atualização"
                   + (f", {fortes} com 4 ou 5 de afinidade" if fortes else ""))
        return (f"<div class='bloco bq bq-{aba}'>" + _cab_bloco(nome, len(novos), explica,
                                                                f"<a href='{rota(aba)}'>ver todos ({len(itens)}) →</a>")
                + "<div class='lista-compacta'>" + "".join(_card_compacto(e) for e in novos) + "</div></div>")
    art = ""
    if artigos and artigos[0].get("data"):
        lote = lotes_de_artigos(artigos)[0][1]         # v135: o ultimo lote publicado, nao o dia do calendario
        lote = [a for a in lote if not arxiv_antigo(a)] or lote   # v158: versao nova de arXiv antigo nao e "do dia"
        art = ("<div class='bloco bq bq-artigos'>"
               + _cab_bloco("Artigos do dia", len(lote), "os de maior afinidade entre os lidos das revistas "
                            "na última noite", "<a href='fisica/artigos/'>ver os dos últimos 30 dias →</a>")
               + "<div class='lista lista-grade'>" + "".join(_card_artigo(a, True) for a in lote) + "</div></div>")
    nov_fis = (bloco_novos("concursos", "Editais de Física") + _previstos_do_hoje(previstos, "concursos")
               + bloco_novos("posdocs", "Pós-docs") + bloco_novos("oportunidades", "Oportunidades"))
    nov_far = bloco_novos("farmacia", "Editais de Farmácia") + _previstos_do_hoje(previstos, "farmacia")

    # 2. Prazos da semana (v144: logo depois do Seguindo; as novidades foram para dentro de cada area)
    semana = sorted((e for e in unicos if e.get("fim") and 0 <= (dia_de(e["fim"]) - h).days <= 7),
                    key=lambda e: (e["fim"], -e["estrelas"]))
    # v144: so o que voce segue; todas as linhas vao no HTML com o id de seguir e o navegador esconde o resto
    linhas = "".join(
        f"<div class='linha' data-f='{esc(id_seguir(e) or '')}' hidden>{afinidade(e['estrelas'], mini=True)}"
        f"<a href='e/{e['guid']}/'>{esc(e['titulo'])}</a>{selo_prazo(e['fim'], 'até')}</div>"
        for e in semana if id_seguir(e))
    # v165: sem o cabecalho repetido; a area so aparece quando algo seguido fecha nesta semana
    partes.append(_area_hoje("semana", "Fecham em 7 dias",
        "<div class='bloco bq bq-prazo hoje-semana' id='hoje-semana'>"
        + "<div class='linhas' hidden>" + linhas + "</div>"
        "<div class='nada semana-vazia'>Nada do que você segue termina nos próximos 7 dias.</div></div>",
        "<a href='seguindo/agenda/'>agenda →</a>"))

    # 4. As areas, cada secao num atalho do mesmo formato
    def n_prev(aba):
        return sum(1 for x in previstos or [] if (x.get("aba") or "concursos") == aba and not x.get("saiu")
                   and not x.get("observacao"))

    def atalho(href, pag, nome, n, novos, legenda):
        # v165: atalho numa linha so ("Editais 28 · 3 novos"), todos lado a lado
        # v166: data-nv com os ids dos novos: o cedo.js tira o +N vermelho conforme eles sao lidos
        ids = [e["guid"] for e in por_aba.get(href) or [] if e.get("novo")] if novos and pag == 0 else []
        return (f"<a class='atalho' href='{rota(href, pag)}' title='{esc(legenda)}'"
                + (f" data-nv='{esc(' '.join(ids))}'" if ids else "") + f"><span>{esc(nome)}</span><b>{n}</b>"
                + (f"<i>+{novos}</i>" if novos else "")
                + "</a>")

    def conta(aba):
        itens = por_aba.get(aba) or []
        return len(itens), sum(1 for e in itens if e.get("novo"))
    n_art = len(lotes_de_artigos(artigos)[0][1]) if artigos and artigos[0].get("data") else 0
    fis = [atalho("concursos", 0, "Editais", *conta("concursos"), "abertos"),
           atalho("concursos", 1, "Previstos", n_prev("concursos"), 0, "no funil"),
           atalho("posdocs", 0, "Pós-docs", *conta("posdocs"), "abertos"),
           atalho("oportunidades", 0, "Oportunidades", *conta("oportunidades"), "abertas"),
           atalho("artigos", 0, "Artigos", n_art, 0, "no último dia")]
    far = [atalho("farmacia", 0, "Editais", *conta("farmacia"), "abertos"),
           atalho("farmacia", 1, "Previstos", n_prev("farmacia"), 0, "no funil")]
    # v144: cada area com seus atalhos e, logo abaixo, as suas novidades (o numero "novos" do topo
    # leva para a primeira area que tem novidade)
    alvo = "farmacia" if nov_far and not nov_fis else "fisica"

    def novidades(area, html_):
        ident = " id='hoje-novidades'" if area == alvo else ""
        return (f"<div class='hoje-nov'{ident}>"          # v165: sem o titulo "Novidades" (cada bloco ja diz)
                + (html_ or "<div class='nada'>Nada novo desde a última atualização.</div>") + "</div>")
    partes.append(_area_hoje("fisica", "Física", "<div class='atalhos'>" + "".join(fis) + "</div>"
                             + novidades("fisica", nov_fis)))
    partes.append(_area_hoje("farmacia", "Farmácia", "<div class='atalhos'>" + "".join(far) + "</div>"
                             + novidades("farmacia", nov_far)))
    if art:                     # v144: os artigos do dia sao a ultima coisa do Hoje
        partes.append(_area_hoje("artigos", "Artigos", art))
    partes.append("</section>")
    contagem["hoje"] = novos_total or None
    contagem["hoje_novos"] = 0
    return "".join(partes)


def _area_hoje(classe, nome, conteudo, link=""):
    return (f"<div class='area area-{classe}' id='hoje-{classe.split()[0]}'><h2 class='area-tit'><span></span>{nome}"
            + (f"<span class='area-links'>{link}</span>" if link else "") + f"</h2>{conteudo}</div>")


_NOME_HOJE = {"concursos": "Editais de Física", "posdocs": "Pós-docs", "oportunidades": "Oportunidades",
              "farmacia": "Editais de Farmácia", "acompanhando": "Documentos dos concursos seguidos"}
# v136: a aba Fisica junta varios paineis, cada um com subpaginas
# v139: uma secao por tipo, como antes: Editais (com Previstos), Pos-docs, Oportunidades e Artigos.
# Pos-docs, Oportunidades e Artigos tem cada um a sua subpagina de Temas. Farmacia: Editais e Previstos.
_AREA_FISICA = [("concursos", 0, "Editais"), ("concursos", 1, "Previstos"), ("posdocs", 0, "Pós-docs"),
                ("oportunidades", 0, "Oportunidades"), ("especializacoes", 0, "Especializações"), ("artigos", 0, "Artigos"),
                ("estudos", 0, "Estudos")]
_AREA_FARMACIA = [("farmacia", 0, "Editais"), ("farmacia", 1, "Previstos")]
PAINEIS_FISICA = ("concursos", "posdocs", "oportunidades", "especializacoes", "artigos", "estudos")


def _nav_area(painel):
    """Barra de secoes das abas Fisica e Farmacia (o JavaScript marca a secao aberta)."""
    secoes, rotulo = (_AREA_FARMACIA, "Farmácia") if painel == "farmacia" else (_AREA_FISICA, "Física")
    # v169: separador so visual entre vagas/oportunidades e leitura (Artigos e Estudos); nenhum clique a mais
    return (f"<nav class='area-nav' aria-label='Seções de {rotulo}'>" + "".join(
        ("<span class='area-sep' aria-hidden='true'></span>" if p == "artigos" else "")
        + f"<a href='{rota(p, i)}' data-sec='{p}:{i}'{_nv_sec(p, i)}{' class=ativa aria-current=page' if (p, i) == _sec_atual(painel) else ''}>{icone_sec(nome)}{nome}</a>"
        for p, i, nome in secoes) + "</nav>")


def _nv_sec(p, i):
    """v164: ids dos itens novos da secao, para o cedo.js acender o +N vermelho dela (some quando todos forem lidos)."""
    ids = (_GER.get("sec_nv") or {}).get(f"{p}:{i}") or []
    return f" data-nv='{esc(' '.join(ids))}'" if ids else ""


def _sec_atual(painel):
    """Secao marcada na barra da area: a subpagina aberta, ou o comeco do painel (Temas nao esta na barra)."""
    atual = (painel, _GER["pag"] or 0) if _GER["aba"] == painel else (painel, 0)
    secs = {(p, i) for p, i, _ in _AREA_FISICA + _AREA_FARMACIA}
    return atual if atual in secs else (painel, 0)


def _cab_bloco(nome, n, explica, link=""):
    """v165: cabecalho de bloco do Hoje numa linha: nome, quantos e o link (a explicacao fica no title).
    O cedo.js poe ao lado o botao "Marcar lidos" do bloco."""
    return (f"<div class='bloco-topo bq-topo' title='{esc(explica)}'><div><h2>{esc(nome)}"
            f"<span class='funil-passo{' zero' if str(n) == '0' else ''}'>{n}</span></h2></div>{link}</div>")
