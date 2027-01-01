"""Pagina Saude das fontes (saude/) e Arquivo (arquivo/); v157: sem .html no endereco.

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


def _erro_curto(txt):
    """v148: o erro tecnico em poucas palavras (o texto inteiro fica em 'detalhes')."""
    t = str(txt or "")
    host = ""
    m = re.match(r"\s*(https?://[^\s/:]+)[^\s:]*:\s*(.*)", t, re.S)
    if m:
        host, t = m.group(1).split("//", 1)[1], m.group(2)
    regras = [(r"429|Too Many Requests", "o site pediu para esperar (muitas leituras seguidas)"),
              (r"ConnectTimeout|Read timed out|ReadTimeout|timed out|tempo esgotado", "o site não respondeu a tempo"),
              (r"NewConnectionError|Name or service not known|getaddrinfo|Failed to resolve|NameResolution",
               "não foi possível conectar ao site"),
              (r"SSLError|CERTIFICATE|certificate", "problema no certificado de segurança do site"),
              (r"\b404\b|Not Found", "página não encontrada (404)"),
              (r"\b403\b|Forbidden", "o site recusou o acesso (403)"),
              (r"\b50[0-9]\b|Server Error|Bad Gateway|Service Unavailable", "o site está com erro no servidor"),
              (r"ConnectionError|Connection aborted|RemoteDisconnected|Max retries", "a conexão com o site caiu"),
              # v157: erro do leitor de XML em ingles cru ("not well-formed (invalid token)")
              (r"not well-formed|mismatched tag|undefined entity|ParseError|no element found|syntax error",
               "o feed veio com defeito de formato (o site pode ter mandado uma página no lugar do feed)")]
    curto = next((r for pad, r in regras if re.search(pad, t)), "")
    if not curto:
        curto = t.strip().split("\n")[0][:120] or "erro sem descrição"
    return (f"{host}: " if host else "") + curto


def _pagina_saude(det, contagem, atualizado, oficiais=None, rodada=None, cortados=None):
    """saude.html: cada fonte, a ultima leitura boa, quantos itens trouxe e o ultimo erro.
    v137: tambem as paginas oficiais dos concursos (fichas) que falham revisao apos revisao, e uma
    linha sobre a rodada (paginas que responderam 304, PDFs lidos por OCR).
    v148: resumo no topo, problemas primeiro, cada fonte num cartao com selo, erro em texto curto."""
    agora = time.time()

    def quando(ts):
        if not ts:
            return "nunca"
        h = (agora - ts) / 3600
        return "agora há pouco" if h < 1 else (f"há {h:.0f} h" if h < 48 else f"há {h / 24:.0f} dias")

    ordem = {"erro": 0, "aviso": 1, "ok": 2}
    fontes = []
    for slug, d in det.items():
        com_erro = d.get("erro_q", 0) > d.get("ok", 0)
        parciais = d.get("parciais") or []
        estado_ = ("erro" if com_erro else "aviso" if parciais or d.get("n") == 0 else "ok")
        fontes.append((ordem[estado_], d.get("grupo", ""), d.get("nome", slug), slug, d, estado_, parciais))
    fontes.sort(key=lambda x: x[:3])
    rotulos = {"erro": "com problema", "aviso": "atenção", "ok": "funcionando"}
    cont = {k: sum(1 for f in fontes if f[5] == k) for k in rotulos}
    cartoes = []
    for _, grupo, nome_, slug, d, estado_, parciais in fontes:
        brutos = []
        if estado_ == "erro":
            brutos = [d.get("erro", "")]
        elif parciais:
            brutos = list(parciais)
        curtos = list(dict.fromkeys(_erro_curto(x) for x in brutos if x))   # v158: sem erro repetido (SBF)
        if estado_ == "aviso" and not parciais and d.get("n") == 0:
            curtos = ["a página abriu, mas não trouxe nenhum item"]
        nome = (f"<a href='{esc(d['url'])}'>{esc(nome_)}</a>" if url_segura(d.get("url")) else esc(nome_))
        if (d.get("n_paginas") or 0) > 1:
            nome += f" <span class='pts'>({d['n_paginas']} páginas)</span>"
        detalhe = ""
        if curtos:
            detalhe = "<ul class='sd-erros'>" + "".join(f"<li>{esc(c)}</li>" for c in curtos[:4]) + "</ul>"
            if len(curtos) > 4:
                detalhe += f"<p class='sd-mais'>e mais {len(curtos) - 4}</p>"
        if brutos:
            detalhe += ("<details class='sd-tec'><summary>Erro técnico</summary><pre>"
                        + esc("\n".join(str(x) for x in brutos)) + "</pre></details>")
        cartoes.append(f"<div class='sd-card {estado_}'><div class='sd-topo'><b class='sd-nome'>{nome}</b>"
                       f"<span class='sd-selo {estado_}'><span class='bola'></span>{rotulos[estado_]}</span></div>"
                       f"<div class='sd-meta'><span>{esc(grupo)}</span><span>última leitura boa {quando(d.get('ok'))}</span>"
                       f"<span>{d.get('n', '–')} {'item' if d.get('n') == 1 else 'itens'}</span></div>{detalhe}</div>")
    resumo = ("<div class='sd-resumo'>"
              + "".join(f"<span class='sd-cont {k}'><b>{cont[k]}</b> {rotulos[k]}</span>" for k in ("erro", "aviso", "ok"))
              + "</div><p class='intro'>" + (f"Tudo funcionando nas {len(fontes)} fontes. " if not (cont['erro'] or cont['aviso'])
                 else f"{cont['erro'] + cont['aviso']} de {len(fontes)} fontes pedem atenção; estão no topo. ")
              + "Uma fonte com problema costuma ser um site que mudou de layout ou ficou fora do ar; "
              "o resto do site continua funcionando. Itens são os elementos que a página trouxe antes dos filtros.</p>")
    corpo = (cabecalho("", "", contagem, atualizado) + "<main id='conteudo'><div class='ficha-topo'>"
             "<a class='voltar' href='./'>← Início</a><h1>Saúde das fontes</h1>"
             f"{resumo}</div><div class='sd-lista'>" + "".join(cartoes) + "</div>"
             + _saude_oficiais(oficiais or [], quando)
             + _link_cortados(cortados)
             + "".join(f"<p class='legenda'>{esc(x)}</p>" for x in (rodada or []) if x) + "</main>")
    return pagina("Saúde das fontes · Meus feeds", corpo, aqui="saude/")


def _saude_oficiais(oficiais, quando):
    """Paginas oficiais de concursos (as das fichas) que falharam varias revisoes seguidas, em cartoes."""
    if not oficiais:
        return ("<h2 class='sd-tit'>Páginas oficiais dos concursos</h2><p class='legenda'>"
                "Nenhuma página oficial de concurso falhando seguidamente.</p>")
    cartoes = []
    for o in oficiais[:60]:
        nome = (f"<a href='{esc(o['url'])}'>{esc(o['nome'][:110])}</a>" if url_segura(o.get("url"))
                else esc(o["nome"][:110]))
        erro = o.get("erro", "")
        cartoes.append(f"<div class='sd-card erro'><div class='sd-topo'><b class='sd-nome'>{nome}</b>"
                       f"<span class='sd-selo erro'><span class='bola'></span>{o['falhas']} falhas seguidas</span></div>"
                       f"<div class='sd-meta'><span>última conferência boa {quando(o.get('ok'))}</span></div>"
                       + (f"<ul class='sd-erros'><li>{esc(_erro_curto(erro))}</li></ul><details class='sd-tec'>"
                          f"<summary>Erro técnico</summary><pre>{esc(erro)}</pre></details>" if erro else "")
                       + "</div>")
    return ("<h2 class='sd-tit'>Páginas oficiais dos concursos <span class='qtd'>" + str(len(oficiais))
            + " com problema</span></h2><p class='legenda'>Páginas dos editais que o sistema abre para montar as "
            "fichas da aba Seguindo. Uma página que falha várias vezes seguidas deixa a ficha sem documentos novos; "
            "vale abrir o link e ver se o concurso mudou de endereço.</p><div class='sd-lista'>"
            + "".join(cartoes) + "</div>")


def _link_cortados(cortados):
    n = sum(len(v) for v in (cortados or {}).values())
    return (f"<p class='legenda'><a href='cortados/'>O que o filtro de afinidade tirou</a>: "
            f"{n} {'item' if n == 1 else 'itens'} nos últimos {DIAS_CORTADOS_SITE} dias, para conferir se não sumiu nada bom.</p>")


DIAS_CORTADOS_SITE = 14


def _pagina_cortados(cortados, contagem, atualizado):
    """v149: cortados.html, o que o filtro de afinidade (estrelas_minimas e link_mais_antigo_dias em
    criterios.yml) tirou de cada feed, dia a dia. Serve para conferir se o filtro nao esta comendo coisa boa."""
    blocos = []
    for dia in sorted(cortados, reverse=True):
        itens = cortados[dia]
        if not itens:
            continue
        cartoes = "".join(
            f"<div class='sd-card'><div class='sd-topo'><b class='sd-nome'>"
            + (f"<a href='{esc(c['link'])}'>{esc(c['titulo'])}</a>" if url_segura(c.get("link")) else esc(c["titulo"]))
            + f"</b><span class='sd-selo aviso'><span class='bola'></span>{esc(c.get('motivo', ''))}</span></div>"
            f"<div class='sd-meta'><span>{esc(c.get('feed', ''))}</span></div></div>"
            for c in itens)
        d = datetime.date.fromisoformat(dia)
        blocos.append(f"<h2 class='sd-tit'>{d:%d/%m} <span class='qtd'>{len(itens)}</span></h2>"
                      f"<div class='sd-lista'>{cartoes}</div>")
    corpo = (cabecalho("", "", contagem, atualizado) + "<main id='conteudo'><div class='ficha-topo'>"
             "<a class='voltar' href='saude/'>← Saúde das fontes</a><h1>O que o filtro tirou</h1>"
             "<p class='intro'>Itens que as fontes trouxeram mas não entraram no site nem nos feeds: "
             "\"sem tema seu\" quando nenhum dos seus temas apareceu (afinidade 1), \"post antigo\" quando o endereço "
             "mostra um mês velho. Em Oportunidades (v161), \"notícia, não é chamada aberta\" (resultado, conquista, "
             "evento) e \"assunto fora do seu perfil\" (outra área). Se algo bom aparecer aqui, vale ajustar os termos "
             "daquela fonte em criterios.yml, ou o bloco filtro_oportunidades do feeds.yml.</p></div>"
             + ("".join(blocos) or "<p class='legenda'>Nada foi tirado nos últimos dias.</p>") + "</main>")
    return pagina("O que o filtro tirou · Meus feeds", corpo, aqui="cortados/")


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
    barras = "".join(f"<div class='mes-barra' title='{n} {'item' if n == 1 else 'itens'}'><span style='height:{100 * n / maior:.0f}%'></span>"
                     f"<small>{meses_pt[int(m[5:]) - 1]}/{m[2:4]}</small></div>"
                     for m, n in sorted(grafico.items())[-24:])
    blocos = []
    for mes in sorted(por_mes, reverse=True):
        nome_mes = f"{meses_pt[int(mes[5:]) - 1]}/{mes[:4]}"
        itens_ = []
        for v in por_mes[mes]:
            # v159: titulo sem o prefixo do RSS ("[PREVISTO] UFRPE (novo): ...")
            v = dict(v, t=re.sub(r"^\[[^\]]{1,20}\]\s*(?:[^:]{1,60}\((?:novo|atualizado)\):\s*)?", "", v.get("t") or ""))
            datas = []
            if v.get("f"):
                datas.append(f"prazo {data_br(v['f'])}")
            if v.get("p"):
                datas.append(f"apareceu {data_br(v['p'])}")
            # v157: orgao lido do titulo ("CNPq – envio de projetos até") fica de fora; secao e etiqueta iguais aparecem uma vez
            org = v.get("i") or ""
            org = "" if re.search(r"\s(?:at[eé]|de|do|da|para|e)$|[–-]\s", org) else _org_curto(org)
            extra = " · ".join(x for x in (org, v.get("loc")) if x)
            sec_, et_ = NOMES_ABA.get(v.get("a"), v.get("a") or ""), v.get("et") or ""
            rotulo_ = " · ".join(dict.fromkeys(x for x in (sec_, et_) if x))
            itens_.append(f"<li data-a='{esc(v.get('a') or '')}'"
                          + attrs_busca(v.get("t") or "", v.get("i") or "", v.get("loc") or "", v.get("et") or "") + f">{afinidade(v.get('s') or 0, mini=True)} "
                          + (f"<a href='{esc(v['l'])}'>{esc(v.get('t'))}</a>" if url_segura(v.get("l")) else esc(v.get("t")))
                          + f"<div class='pts'>{esc(rotulo_)}" + (f" · {esc(extra)}" if extra else "")
                          + (f" · {' · '.join(datas)}" if datas else "") + "</div></li>")
        blocos.append(f"<div class='secao arq-mes'><h2>{nome_mes} <span class='qtd'>{len(por_mes[mes])}</span></h2>"
                      f"<ul class='arq'>{''.join(itens_)}</ul></div>")
    vazio = ("<p class='vazio'>Ainda vazio: os itens de 4 e 5 estrelas entram aqui quando saem do site "
             "(prazo vencido, encerrado ou uma semana sem prazo).</p>") if not lista else ""
    corpo = (cabecalho("", "", contagem, atualizado) + "<main id='conteudo'><div class='ficha-topo'>"
             "<a class='voltar' href='./'>← Início</a><h1 class='serif'>Arquivo</h1>"
             "<p class='intro'>Concursos, pós-docs e oportunidades de 4 e 5 estrelas que já saíram do site, "
             "guardados por 2 anos. Mostra com que frequência e em que época a sua área abre vagas.</p></div>"
             + (f"<div class='secao'><h2>Itens arquivados por mês</h2><div class='grafico-meses'>{barras}</div></div>"
                if barras else "")
             + f"<div class='ferramentas'>{chips}</div><div class='ferramentas fixa'><input type='search' class='busca-arq' "
               "placeholder='Buscar no arquivo…' aria-label='Buscar no arquivo' autocomplete='off'></div>"
               "<p class='conta-itens' aria-live='polite'></p>" + vazio + "".join(blocos) + "</main>")
    return pagina("Arquivo · Meus feeds", corpo, ["arquivo.js"], aqui="arquivo/")
