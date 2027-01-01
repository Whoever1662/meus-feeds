"""Paginas do site (GitHub Pages).

Recebe os itens ja pontuados (estrelas) e os resumos guardados, e gera:
  docs/index.html        abas Fisica, Farmacia, Editais, Pos-docs, Artigos e Feeds
  docs/calendario.html   prazos, provas e resultados em calendario mensal
  docs/cal/<id>.ics      v140: um calendario por item (concurso, oportunidade, pos-doc), para o Google Agenda
  docs/e/<guid>/         ficha de cada item (v157; e/<guid>.html antigo redireciona): datas, temas, links de inscricao...
Nao baixa nada: so formata o que o gerar_feeds.py ja juntou.


v148: o codigo foi dividido em partes na pasta pag/ (base, cartoes, hoje, artigos, previstos,
feeds_calendario, saude_arquivo). Este arquivo junta as partes e tem o escrever_site(), que monta tudo.
Para achar onde fica cada coisa, veja ESTRUTURA.md.
"""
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

import importlib as _imp

_PARTES = tuple(_imp.import_module("pag." + _n) for _n in
                ("base", "cartoes", "hoje", "artigos", "previstos", "feeds_calendario", "saude_arquivo", "amostra",
                 "especializacoes", "estudos"))


def _compartilhar(*extras):
    """Cada parte enxerga os nomes das outras (como quando era um arquivo so)."""
    nomes = {}
    for m in _PARTES:
        nomes.update({k: v for k, v in vars(m).items() if not k.startswith("__")})
    for d in extras:
        nomes.update(d)
    for m in _PARTES:
        proprios = vars(m)
        proprios.update({k: v for k, v in nomes.items() if k not in proprios})
    return nomes


globals().update({k: v for k, v in _compartilhar().items() if k not in globals()})


def _abas_seguindo(atual):
    """v150: abas Lista | Agenda no topo de Seguindo (no mesmo desenho de Artigos | Temas)."""
    return ("<nav class='paginas-abas' aria-label='Subpáginas de Seguindo'>" + "".join(
        f"<a class='pag{' ativa' if i == atual else ''}' href='{rota('acompanhando', i)}'"
        f"{' aria-current=page' if i == atual else ''}>{icone_sec(nome)}{nome}</a>"
        for i, nome in enumerate(("Lista", "Agenda"))) + "</nav>")


def escrever_site(saida, entradas, artigos, grupos, sufixo, atualizado, base="", recorrentes=None, preparo=None,
                  saude=None, arquivo=None, previstos=None, fichas=None, saude_oficiais=None, rodada=None, cortados=None):
    """Grava index.html, calendario.html/.ics e as fichas; apaga fichas de itens que sairam."""
    por_aba = {aba: [e for e in entradas if e["aba"] == aba] for aba, _ in ABAS}
    contagem = {aba: len(v) for aba, v in por_aba.items() if v}
    # v139: pos-docs (que chegam na aba oportunidades) ganham a secao propria de novo
    por_aba["posdocs"] = [e for e in por_aba["oportunidades"] if rec_mod.e_posdoc(e)]
    por_aba["oportunidades"] = [e for e in por_aba["oportunidades"] if not rec_mod.e_posdoc(e)]
    contagem.update({aba + "_novos": sum(1 for e in v if e.get("novo")) for aba, v in por_aba.items()})
    # Acompanhando: quantos concursos (nao documentos); Artigos: os do dia mais recente (5 por dia)
    contagem["acompanhando"] = len({e["etiqueta"] for e in por_aba["acompanhando"]} | set(preparo or {})) or None
    contagem["artigos"] = None        # a aba Artigos fica sem numero
    # v154: os itens de cada numero do menu (Fisica = editais + oportunidades + pos-docs; Farmacia), para o
    # navegador descontar os que ja foram lidos. Os novos sao os do selo +N.
    def _ids(lst):
        vistos, ids, novos = set(), [], []
        for e in lst:
            g = str(e.get("guid") or "")
            if g and re.fullmatch(r"[\w-]+", g) and g not in vistos:
                vistos.add(g); ids.append(g)
                if e.get("novo"):
                    novos.append(g)
        return ids, novos
    # v163: Especializacoes entram no numero de Fisica so com edital novo (vigia, Google Noticias ou edital novo de um
    # curso da lista); os cursos de matricula continua da lista nao, para o numero nao pular de uma vez
    _esp_conta = [e for e in por_aba.get("especializacoes") or [] if not e.get("_esp") or e.get("edital_novo")]
    contagem["_ids"] = {"concursos": _ids(por_aba["concursos"] + por_aba["oportunidades"] + por_aba["posdocs"] + _esp_conta),
                        "farmacia": _ids(por_aba.get("farmacia") or [])}
    # v164: +N vermelho em cada secao da barra de Fisica e Farmacia (Editais, Previstos, Pos-docs...): os ids dos itens
    # novos de cada uma; o cedo.js conta so os que nao foram lidos e apaga o +N quando todos forem
    def _nv(ids):
        return [i for i in dict.fromkeys(str(x) for x in ids) if i and len(i) < 400 and not re.search(r"[\s'\"\\<>]", i)]
    def _prev_nv(aba):
        return _nv("p" + hashlib.sha1(norm(x["nome"]).encode()).hexdigest()[:10] for x in previstos or []
                   if (x.get("aba") or "concursos") == aba and not x.get("saiu") and not x.get("observacao")
                   and _prev_novo(x))
    _art_nv = []
    try:
        _lotes = [(d, [a for a in l if not arxiv_antigo(a)]) for d, l in lotes_de_artigos(artigos or [])]
        _lotes = [(d, l) for d, l in _lotes if l]
        if _lotes and _lotes[0][0] and _lotes[0][0] >= hoje():
            _art_nv = _nv("a:" + (a.get("link") or "")[-80:] for a in _lotes[0][1])
    except Exception:            # o +N de Artigos nunca derruba o site
        _art_nv = []
    def _fica(e):
        # v171: o navegador tira da pagina o cartao de prazo vencido (comum.js); ele nao pode contar no +N vermelho
        return e.get("novo") and (e.get("sem_filtro") or not e.get("fim") or dia_de(e["fim"]) >= hoje())
    _GER["sec_nv"] = {
        "concursos:0": _nv(e["guid"] for e in por_aba["concursos"] if _fica(e)),
        "concursos:1": _prev_nv("concursos"),
        "posdocs:0": _nv(e["guid"] for e in por_aba["posdocs"] if _fica(e)),
        "oportunidades:0": _nv(e["guid"] for e in por_aba["oportunidades"] if _fica(e)),
        "especializacoes:0": _nv(e["guid"] for e in por_aba.get("especializacoes") or [] if _fica(e)),
        "artigos:0": _art_nv,
        "farmacia:0": _nv(e["guid"] for e in por_aba.get("farmacia") or [] if _fica(e)),
        "farmacia:1": _prev_nv("farmacia")}
    # v156: o numero da aba Hoje (itens novos) tambem desconta os ja lidos
    # v161: os editais de especializacao nao aparecem no Hoje, entao nao entram no numero dele
    _nov = [e for aba in por_aba if aba != "especializacoes" for e in por_aba[aba] if _fica(e)]
    contagem["_ids"]["hoje"] = (_ids(_nov)[0], [])
    # v156: novidades dos concursos (avisos e documentos novos), por ficha; o navegador soma so as dos que voce segue
    contagem["_seg"] = {k: f.get("novidades") or [] for k, f in (fichas or {}).items()
                        if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", str(k))}
    contagem["_segfixos"] = [k for k, f in (fichas or {}).items() if f.get("fixo")]

    PARTES.clear()
    escrever_icones(saida)
    escrever_arquivos_site(saida)
    (saida / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")
    pasta = saida / "e"
    pasta.mkdir(exist_ok=True)
    feitas = set()
    for e in entradas:
        if e["guid"] not in feitas:
            feitas.add(e["guid"])
            # v157: ficha em e/<id>/ (sem .html); e/<id>.html antigo leva ate ela
            (pasta / e["guid"]).mkdir(exist_ok=True)
            (pasta / e["guid"] / "index.html").write_text(ficha(e, contagem, atualizado), encoding="utf-8")
            (pasta / f"{e['guid']}.html").write_text(redireciona(f"{e['guid']}/", e["titulo"][:80].replace("<", "")), encoding="utf-8")
    for velho in pasta.glob("*.html"):
        if velho.stem not in feitas:
            velho.unlink()
    for velho in pasta.iterdir():
        if velho.is_dir() and velho.name not in feitas:
            for f in velho.iterdir():
                f.unlink()
            velho.rmdir()

    if (saida / "temas.html").exists():   # pagina "Temas que mais caem" foi removida
        (saida / "temas.html").unlink()
    eventos = eventos_calendario(entradas, fichas)
    (saida / "calendario.html").write_text(_redireciona_calendario(), encoding="utf-8")
    (saida / "calendario").mkdir(exist_ok=True)       # v150: o Calendario virou Seguindo > Agenda
    (saida / "calendario" / "index.html").write_text(_redireciona_calendario("../seguindo/agenda/"), encoding="utf-8")
    # v157: Saude das fontes, O que o filtro tirou e Arquivo em pastas (sem .html); os enderecos antigos levam ate elas
    for nome, html_ in (("saude", _pagina_saude(saude or {}, contagem, atualizado, saude_oficiais, rodada, cortados)),
                        ("cortados", _pagina_cortados(cortados or {}, contagem, atualizado)),
                        ("arquivo", _pagina_arquivo(arquivo or [], contagem, atualizado))):
        (saida / nome).mkdir(exist_ok=True)
        (saida / nome / "index.html").write_text(html_, encoding="utf-8")
        (saida / f"{nome}.html").write_text(redireciona(f"{nome}/"), encoding="utf-8")
    escrever_calendarios(saida, entradas, fichas, eventos, base)

    unicos = {e["guid"]: e for e in entradas}.values()
    novos = sum(1 for e in unicos if e.get("novo"))
    fortes = sum(1 for e in unicos if e["estrelas"] >= 4)
    # v143 (L8): tres numeros que levam ao bloco certo; o terceiro e contado no navegador (o que voce segue)
    stats = (f"<nav class='stats stats3' aria-label='Resumo do dia'>"
             f"<a class='stat novo' href='#hoje-novidades'><b>{novos}</b><span>novos</span></a>"
             f"<a class='stat urg' href='#hoje-semana'><b class='n-semana zero'>0</b><span>seguidos fecham em 7 dias</span></a>"
             f"<a class='stat seg' href='seguindo/agenda/'><b class='n-seg'>0</b><span>datas do que você segue</span></a></nav>")
    rec = recorrentes or {}
    # v139: Pos-docs e Oportunidades voltam a ser secoes proprias, cada uma com a sua subpagina de Temas
    def temas(chave, titulo, legenda):
        n = len({x[0] for x in (rec.get(chave) or [[]])[0]})
        return (f"Temas <span class='n'>{n}</span>", "<div class='temas-pag'>"
                + _bloco_temas(titulo, rec.get(chave), legenda) + "</div>")

    def painel(aba):
        """HTML de um painel, para a subpagina em _GER (todas, quando _GER['pag'] e None)."""
        if aba == "hoje":
            return _painel_hoje(por_aba, artigos, eventos, contagem, previstos)   # v165: sem a fileira de 3 numeros
        if aba == "acompanhando":
            # v150: Seguindo tem duas subpaginas: a lista e a Agenda (o antigo Calendario)
            if _GER["pag"] == 1:
                return ("<section class='painel' id='p-calendario'>" + _abas_seguindo(1)
                        + _calendario(eventos) + "</section>")
            return _painel_acompanhando(por_aba[aba], preparo, fichas).replace(
                "id='p-acompanhando'>", "id='p-acompanhando'>" + _abas_seguindo(0), 1)
        if aba == "posdocs":
            return _painel_itens("posdocs", por_aba["posdocs"], temas(
                "posdoc", "Temas dos pós-docs", "Assuntos das vagas de pós-doutorado (Brasil e exterior) que passaram "
                "pela seção."))
        if aba == "oportunidades":
            return _painel_itens(aba, por_aba[aba], temas(
                "oportunidades", "Temas das oportunidades", "Assuntos das bolsas, editais, chamadas, FADE/ICTi e "
                "trabalhos extras (pós-docs e concursos não entram)."))
        if aba in ("concursos", "farmacia"):
            return _painel_itens(aba, por_aba[aba], _previstos_adiados(previstos, aba))
        if aba == "estudos":                  # v169: aulas e notas de aula (estudos.yml)
            return _painel_estudos()
        if aba == "especializacoes":          # v161: lista curada + editais novos das paginas oficiais
            return _painel_especializacoes(por_aba.get("especializacoes"))
        if aba == "artigos":
            return _painel_artigos(artigos, recorrentes)
        if aba == "feeds":
            return _painel_feeds(grupos, sufixo)
        return ""

    # v157: legenda em itens que quebram de linha inteiros (no celular nada fica cortado)
    legenda = ("<div class='legenda-afin' role='note'><b>Afinidade</b>"
               + "".join(f"<span class='la'>{afinidade(n, mini=True)}{rot}</span>"
                         for n, rot in ((5, "alta"), (4, "boa"), (3, "média"), (2, "baixa"), (1, "muito baixa")))
               + "<span class='la la-novo'><i class='ponto-novo'></i>novo hoje</span></div>"
               "<p class='legenda legenda-nota'>Itens de afinidade baixa não saem; saem só os de inscrição encerrada.</p>")
    fixos = [k for k, f in (fichas or {}).items() if f.get("fixo")]
    # v146: o que o navegador precisa para montar Seguindo, Esta semana e a contagem de datas em qualquer pagina
    # (oportunidades e pos-docs seguidos e as datas dos proximos dias), sem baixar as outras paginas
    h0 = hoje()
    t_itens = "".join(f"<i data-f='{esc(id_seguir(e))}' data-nome='{esc(e['titulo'])}' data-tipo='{aba}' "
                      f"data-fim='{int(e.get('fim') or 0)}' data-s='{int(e.get('estrelas') or 0)}'"
                      f"{' data-c=1' if e.get('continua') else ''}></i>"
                      for aba in ("posdocs", "oportunidades", "especializacoes") for e in por_aba.get(aba, [])
                      if id_seguir(e) and not e.get("ficha"))
    # v168: previstos seguidos (sem ficha: o link leva ao cartao na pagina de Previstos)
    t_itens += "".join(f"<i data-f='{id_previsto(x)}' data-nome='{esc(x['nome'])}' data-tipo='previstos' data-fim='0' "
                       f"data-s='0' data-sit='{esc(x.get('situacao') or '')}' "
                       f"data-href='{rota(x.get('aba') or 'concursos', 1)}#{id_previsto(x)}'></i>"
                       for x in previstos or [] if x.get("nome") and not x.get("saiu"))
    t_ev = "".join(f"<i data-f='{esc(id_seguir(e))}' data-d='{(d - h0).days}'></i>"
                   for d, _, _, e in eventos if id_seguir(e) and 0 <= (d - h0).days < DIAS_NO_CALENDARIO)
    dados = (f"<template id='t-itens'>{t_itens}</template><template id='t-ev'>{t_ev}</template>")
    t_fichas = f"<template id='t-fichas' data-src='fichas.html' data-fixos='{esc(','.join(fixos))}'></template>"
    titulos = {"hoje": "Meus feeds", "acompanhando": "Seguindo", "concursos": "Física", "posdocs": "Pós-docs · Física",
               "oportunidades": "Oportunidades · Física", "especializacoes": "Especializações · Física", "estudos": "Estudos · Física",
               "artigos": "Artigos · Física", "farmacia": "Farmácia", "feeds": "Feeds RSS"}
    sub = {("acompanhando", 1): "Agenda", ("concursos", 1): "Previstos", ("farmacia", 1): "Previstos", ("posdocs", 1): "Temas",
           ("oportunidades", 1): "Temas", ("artigos", 1): "Temas"}
    gravadas = set()
    for (aba, pag), caminho in ROTAS.items():
        if aba == "busca":
            continue
        _GER.update(aba=aba, pag=pag)
        corpo = painel(aba).replace("<section class='painel", "<section class='painel ativo", 1)
        extra = dados + (t_fichas if aba == "hoje" else "")
        # v157: Previstos tem a explicacao propria; a frase de Editais abertos e a legenda de afinidade nao cabem la
        previstos_pag = (aba, pag) in (("concursos", 1), ("farmacia", 1))
        if previstos_pag and aba in INTRO:
            corpo = corpo.replace(f"<p class='intro'>{INTRO[aba]}</p>", "", 1)
        if aba == "acompanhando":
            corpo = corpo.replace("<p class='vazio seguidos-vazio'>", "<noscript><p class='vazio'>Seguir guarda a sua lista neste "
                                  "navegador e precisa de JavaScript ligado. Sem ele, as seções Física e Farmácia "
                                  "funcionam normalmente.</p></noscript><p class='vazio seguidos-vazio so-js'>", 1)
        html_ = (cabecalho("", _GRUPO_ABA.get(aba, aba), contagem, atualizado) + "<main id='conteudo'>" + corpo
                 + (legenda if aba not in ("feeds", "especializacoes", "estudos") and (aba, pag) != ("acompanhando", 1) and not previstos_pag else "") + extra + "</main>")
        titulo = " · ".join(x for x in (sub.get((aba, pag)), titulos.get(aba)) if x)
        titulo = titulo if aba == "hoje" else titulo + " · Meus feeds"
        destino = saida / caminho if caminho else saida
        destino.mkdir(parents=True, exist_ok=True)
        (destino / "index.html").write_text(pagina(titulo, html_, ["index.js", "busca.js"], aqui=caminho), encoding="utf-8")
        gravadas.add(caminho)
    # pagina de busca: os resultados e, escondido, todo o conteudo do site (que a busca procura)
    _GER.update(aba=None, pag=None)
    todos = ""
    for a in ("acompanhando", "concursos", "posdocs", "oportunidades", "especializacoes", "farmacia", "artigos"):
        _GER.update(aba=a, pag=None)
        todos += painel(a)
    _GER.update(aba=None, pag=None)
    busca_html = (cabecalho("", "", contagem, atualizado) + "<main id='conteudo'>"
                  "<section class='painel ativo' id='p-busca'><div class='busca-topo'><h2>Resultados</h2>"
                  "<span class='qtd'></span><button class='acao salvar-busca' disabled>Salvar esta busca</button>"
                  "<button class='acao limpar-busca'>Limpar busca ✕</button></div>"
                  "<p class='legenda busca-dica'>Dica: \"frase exata\", -palavra para excluir, uf:pe, prazo:15 "
                  "(fecha em até 15 dias), af:4 (afinidade 4 ou 5). Enter abre o primeiro resultado.</p>"
                  "<noscript><p class='vazio'>A busca precisa de JavaScript. Sem ele, use as seções do menu.</p></noscript>"
                  "<div class='busca-info' aria-live='polite'></div><div class='busca-res'></div></section>"
                  + todos + "</main>")
    (saida / "busca").mkdir(exist_ok=True)
    (saida / "busca" / "index.html").write_text(pagina("Busca · Meus feeds", busca_html, ["index.js", "busca.js"],
                                                      aqui="busca/"), encoding="utf-8")
    _GER.update(aba=None, pag=None)
    # v146: as partes adiadas acabaram (cada secao e uma pagina); a pasta antiga sai
    pasta_p = saida / "partes"
    if pasta_p.exists():
        for velho in pasta_p.glob("*.html"):
            velho.unlink()
        try:
            pasta_p.rmdir()
        except OSError:
            pass
    # v136: fichas dos concursos (Acompanhando), num arquivo a parte
    (saida / "fichas.html").write_text("".join(_ficha(k, f) for k, f in (fichas or {}).items()), encoding="utf-8")
    # v154: amostra de todos os componentes (fora do menu), para conferir o visual
    escrever_amostra(saida, entradas, artigos, previstos or [], contagem, atualizado)


_compartilhar({"escrever_site": escrever_site})
