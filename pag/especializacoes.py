"""v161: Fisica > Especializacoes. Lista curada (especializacoes.yml, na raiz do repositorio) com marcadores
de preco, carga horaria, duracao, EAD, TCC, instituicao e inscricao, separada sozinha em grupos pelo filtro do
Diego (100% EAD, 360 h, cerca de 6 meses), mais os editais novos achados nas paginas oficiais monitoradas
(feed "Especializacoes - editais oficiais", aba especializacoes).

Cores dos marcadores (as mesmas variaveis da paleta, cada uma com um so sentido):
  esp-m ok      cor principal: bate com o seu filtro (100% EAD, 360 h, ate 6 meses, gratuito, inscricao aberta)
  esp-m fora    cinza neutro (nao o cinza de lido): fica fora do filtro ou e so informacao
  esp-m aviso   vermelho de aviso: falta confirmar no edital ou prazo curto
Os nomes de uma parte ficam visiveis nas outras: o paginas.py os compartilha ao importar."""
import datetime
import re
from pathlib import Path

import yaml

ARQ_ESPECIALIZACOES = Path(__file__).resolve().parent.parent / "especializacoes.yml"

GRUPOS_ESP = [
    ("filtro", "No seu filtro: 100% EAD, 360 h e até 6 meses",
     "EAD confirmado na página oficial, carga de 360 h (o mínimo de uma especialização) e dá para terminar em até 6 meses."),
    ("quase", "Quase: falta confirmar o EAD ou a carga horária",
     "360 h e 6 meses, mas a página oficial deixa dúvida sobre atividade presencial ou não diz a carga horária."),
    ("publicas", "Gratuitas, em instituições públicas",
     "Entram por edital, com turma de tempos em tempos. Nenhuma tem inscrição aberta agora; a próxima é acompanhada."),
    ("longas", "Particulares mais longas ou acima de 360 h",
     "100% EAD, mas com mais de 360 h ou mais de 6 meses."),
]
_AREA_ESP = {"fisica": "Física", "ciencias": "Ciências", "matematica": "Matemática", "astronomia": "Astronomia"}


def ler_especializacoes(arq=None):
    """Le o especializacoes.yml; arquivo ausente ou quebrado vira lista vazia (o site nao cai por isso)."""
    try:
        dados = yaml.safe_load(Path(arq or ARQ_ESPECIALIZACOES).read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        print(f"[ESPECIALIZACOES] não consegui ler o especializacoes.yml: {exc}")
        return {"cursos": [], "fora": [], "links": []}
    cursos = [c for c in dados.get("cursos") or [] if isinstance(c, dict) and c.get("curso") and url_segura(c.get("url"))
              and igc_ok(c)]
    return {"cursos": cursos, "fora": [f for f in dados.get("fora") or [] if isinstance(f, dict)],
            "links": [l for l in dados.get("links") or [] if isinstance(l, dict) and url_segura(l.get("url"))]}


def igc_ok(c):
    """Regra do Diego (19/12/2026): so instituicoes com IGC 4 ou 5; IGC 3 so se for conhecida no pais inteiro."""
    igc = c.get("igc") if isinstance(c.get("igc"), dict) else {}
    try:
        nota = int(igc.get("nota"))
    except (TypeError, ValueError):
        return False
    return nota >= 4 or (nota == 3 and bool(igc.get("nacional")))


def _data_esp(txt):
    try:
        return datetime.date.fromisoformat(str(txt))
    except (TypeError, ValueError):
        return None


def _meses(c):
    m = c.get("meses")
    if isinstance(m, (list, tuple)) and m and all(isinstance(x, (int, float)) for x in m):
        return int(min(m)), int(max(m))
    return None


def grupo_esp(c):
    """Grupo do curso pelo filtro: 100% EAD, 360 h, ate 6 meses."""
    carga, meses = c.get("carga_horaria"), _meses(c)
    cabe = (carga in (None, 360)) and (meses is None or meses[0] <= 6)
    if c.get("tipo") == "publica":
        return "publicas"
    if cabe and c.get("ead") == "sim" and carga == 360 and meses:
        return "filtro"
    if cabe:
        return "quase"
    return "longas"


def _inscricao_esp(c, hoje_=None):
    """(texto, classe) da inscricao: continua, aberta ate, abre em, encerrada em, sem edital."""
    h = hoje_ or hoje()
    ins = c.get("inscricao")
    if ins == "continua":
        return "Matrícula contínua", "ok"
    if isinstance(ins, dict):
        ini, fim = _data_esp(ins.get("inicio")), _data_esp(ins.get("fim"))
        if ini and h < ini:
            return f"Inscrições abrem em {ini:%d/%m/%Y}", "ok"
        if fim and h <= fim:
            dias = (fim - h).days
            falta = "termina hoje" if dias == 0 else "falta 1 dia" if dias == 1 else f"faltam {dias} dias"
            return f"Inscrições abertas até {fim:%d/%m/%Y} · {falta}", "aviso" if dias <= 7 else "ok"
        if fim:
            return f"Inscrições encerradas em {fim:%d/%m/%Y}", "fora"
    return "Sem edital aberto", "fora"


def _marcas_esp(c):
    """Lista de (texto, classe, dica) dos marcadores do cartao."""
    marcas = []
    igc = c.get("igc") or {}
    if igc.get("nota") is not None:
        ano = f" ({igc['ano']})" if igc.get("ano") else ""
        dica = f"Índice Geral de Cursos do MEC. Fonte: {igc.get('fonte') or 'não informada'}"
        if int(igc["nota"]) >= 4:
            marcas.append((f"IGC {igc['nota']}{ano}", "ok", dica))
        else:
            marcas.append((f"IGC {igc['nota']}{ano} · conhecida no país", "fora", dica))
    custo = c.get("custo")
    if custo == 0:
        marcas.append(("Gratuito", "ok", c.get("custo_texto") or ""))
    elif isinstance(custo, (int, float)):
        valor = f"{custo:,.0f}".replace(",", ".")
        marcas.append((c.get("custo_marca") or f"R$ {valor} no total", "fora", c.get("custo_texto") or ""))
    else:
        marcas.append(("Preço não informado", "fora", c.get("custo_texto") or ""))
    carga = c.get("carga_horaria")
    if carga == 360:
        marcas.append(("360 h", "ok", "o mínimo de uma especialização lato sensu"))
    elif isinstance(carga, (int, float)) and carga > 360:
        marcas.append((f"{int(carga)} h · acima de 360", "fora", ""))
    elif isinstance(carga, (int, float)):
        marcas.append((f"{int(carga)} h · não vale como especialização", "aviso", "especialização exige 360 h ou mais"))
    else:
        marcas.append(("Carga horária não informada", "aviso", ""))
    meses = _meses(c)
    if meses:
        txt = f"{meses[0]} meses" if meses[0] == meses[1] else f"{meses[0]} a {meses[1]} meses"
        marcas.append((txt if meses[0] <= 6 else f"Longo · {txt}", "ok" if meses[0] <= 6 else "fora",
                       "tempo mínimo e máximo para concluir" if meses[0] != meses[1] else ""))
    else:
        marcas.append(("Duração não informada", "fora", ""))
    if c.get("ead") == "sim":
        marcas.append(("100% EAD", "ok", c.get("ead_nota") or ""))
    else:
        marcas.append(("EAD a confirmar", "aviso", c.get("ead_nota") or ""))
    tcc = {"sim": "Com TCC", "nao": "Sem TCC", "opcional": "TCC opcional"}.get(c.get("tcc"), "TCC não informado")
    marcas.append((tcc, "fora", "alguns editais só pontuam especialização com TCC"))
    marcas.append(_inscricao_esp(c) + ("",))
    return marcas


def _card_esp(c):
    marcas = _marcas_esp(c)
    tipo = "Pública" if c.get("tipo") == "publica" else "Particular"
    org = " · ".join(x for x in (tipo, c.get("sigla") or "", c.get("uf") or "") if x)
    url = url_segura(c.get("url"))
    conf = _data_esp(c.get("conferido"))
    area = _AREA_ESP.get(c.get("area"), "")
    resto = " ".join(str(c.get(k) or "") for k in ("instituicao", "publico", "obs", "edital", "custo_texto"))
    detalhes = []
    if c.get("publico"):
        detalhes.append(f"<dt>Quem pode</dt><dd>{esc(c['publico'])}</dd>")
    if c.get("ead_nota"):
        detalhes.append(f"<dt>Presença</dt><dd>{esc(c['ead_nota'])}</dd>")
    if c.get("custo_texto"):
        detalhes.append(f"<dt>Preço</dt><dd>{esc(c['custo_texto'])}</dd>")
    if c.get("credenciamento"):
        detalhes.append(f"<dt>MEC</dt><dd>{esc(c['credenciamento'])}</dd>")
    if (c.get("igc") or {}).get("fonte"):
        detalhes.append(f"<dt>IGC</dt><dd>{esc(c['igc']['fonte'])}</dd>")
    if c.get("edital"):
        detalhes.append(f"<dt>Edital</dt><dd>{esc(c['edital'])}</dd>")
    if c.get("previsao"):
        detalhes.append(f"<dt>Próxima turma</dt><dd>{esc(c['previsao'])}</dd>")
    return (f"<article class='card v143 esp-card' data-s='0'"
            + attrs_busca(c["curso"], c.get("sigla") or c.get("instituicao") or "", c.get("uf") or "",
                          f"especializacao pos-graduacao lato sensu {area} {resto}")
            + f"><h3><a href='{esc(url)}' target='_blank' rel='noopener'>{esc(c['curso'])}</a></h3>"
            f"<div class='card-linha'><span class='card-org'>{esc(c.get('instituicao') or '')}</span></div>"
            "<ul class='esp-marcas'>"
            + "".join(f"<li class='esp-m {cl}'" + (f" title='{esc(d)}'" if d else "") + f">{esc(t)}</li>"
                      for t, cl, d in marcas)
            + "</ul>"
            + (f"<p class='esp-obs'>{esc(c['obs'])}</p>" if c.get("obs") else "")
            + ("<dl class='esp-det'>" + "".join(detalhes) + "</dl>" if detalhes else "")
            + f"<div class='card-acoes'><a class='acao abrir esp-abrir' href='{esc(url)}' target='_blank' rel='noopener'>"
            f"{'Ver o edital' if c.get('tipo') == 'publica' else 'Página do curso'}</a>"
            f"<span class='esp-conf'>{esc(org)}" + (f" · conferido em {conf:%d/%m/%Y}" if conf else "") + "</span></div>"
            "</article>")


def _cards_auto_esp(auto, novos):
    """Editais achados nas paginas oficiais: cartao sem afinidade (nao ha temas para pontuar), novos primeiro."""
    ordem = sorted(auto, key=lambda e: (not e.get("novo"), e.get("fim") or 9e12))
    if not novos:
        return "".join(_card(e, sem_estrelas=True) for e in ordem)
    return (f"<div class='divisor novo-div'>Novos hoje · {novos}</div>"
            + "".join(_card(e, sem_estrelas=True) for e in ordem if e.get("novo"))
            + ("<div class='divisor ant-div'>Anteriores</div>" + "".join(_card(e, sem_estrelas=True) for e in ordem if not e.get("novo"))
               if len(ordem) > novos else ""))


def _ordem_esp(c):
    """100% EAD primeiro; depois o mais barato, a menor carga, Fisica antes das outras areas e o mais curto."""
    custo, carga = c.get("custo"), c.get("carga_horaria")
    return (c.get("ead") != "sim", custo if isinstance(custo, (int, float)) else 9e9,
            carga if isinstance(carga, (int, float)) else 9e9, c.get("area") != "fisica",
            (_meses(c) or (99, 99))[0], c.get("curso") or "")


def _painel_especializacoes(itens_auto=None, dados=None):
    """Pagina Fisica > Especializacoes: grupos da lista curada, editais novos das paginas oficiais,
    checklist antes de se matricular e o que ficou de fora."""
    dados = dados if dados is not None else ler_especializacoes()
    por_grupo = {g: [] for g, _, _ in GRUPOS_ESP}
    for c in dados["cursos"]:
        por_grupo[grupo_esp(c)].append(c)
    blocos = []
    for g, nome, explica in GRUPOS_ESP:
        lst = sorted(por_grupo[g], key=_ordem_esp)
        if not lst:
            continue
        if g == "publicas" and any(_inscricao_esp(c)[0].startswith("Inscrições abertas") for c in lst):
            explica = "Entram por edital, com turma de tempos em tempos. Há inscrição aberta agora: veja o marcador de cada uma."
        blocos.append(f"<div class='esp-grupo esp-{g}' id='esp-{g}'><div class='esp-topo'><h2>{esc(nome)}</h2>"
                      f"<span class='qtd'>{len(lst)}</span></div><p class='legenda'>{esc(explica)}</p>"
                      "<div class='lista lista-grade esp-lista'>" + "".join(_card_esp(c) for c in lst) + "</div></div>")
    auto = list(itens_auto or [])
    novos = sum(1 for e in auto if e.get("novo"))
    blocos.append("<div class='esp-grupo esp-auto' id='esp-editais'><div class='esp-topo'><h2>Editais novos nas páginas oficiais</h2>"
                  f"<span class='qtd'>{len(auto)}</span></div>"
                  "<p class='legenda'>A cada atualização o site lê as páginas de editais do IFMG (EAD), do IFSC, da "
                  "DEaD/UERN e da UFRPE EAD e traz só seleção de alunos para especialização em ensino de Física, Ciências ou Matemática. "
                  "Resultado, homologação, convocação e seleção de tutores ficam de fora. Confira no edital se é 100% EAD.</p>"
                  + ("<div class='lista lista-grade'>" + _cards_auto_esp(auto, novos) + "</div>" if auto
                     else "<p class='vazio'>Nenhum edital novo agora.</p>") + "</div>")
    checklist = ("<div class='esp-check'><h2>Antes de se matricular</h2><ul>"
                 "<li><b>Credenciamento e IGC:</b> a instituição precisa estar credenciada no MEC para EAD; confira o "
                 "credenciamento e o IGC no <a href='https://emec.mec.gov.br' target='_blank' rel='noopener'>e-MEC</a>.</li>"
                 "<li><b>Carga horária:</b> 360 h ou mais escritas no certificado e no histórico.</li>"
                 "<li><b>TCC:</b> prefira com TCC; alguns editais só pontuam especialização com TCC.</li>"
                 "<li><b>Nome do curso:</b> ligado a Ensino de Física, Ciências ou Educação.</li>"
                 "<li><b>Presença:</b> leia no edital ou no contrato se há prova, encontro ou defesa presencial.</li></ul></div>")
    links = ""
    if dados["links"]:
        links = ("<p class='legenda esp-links'>Onde mais procurar: " + " · ".join(
            f"<a href='{esc(url_segura(l['url']))}' target='_blank' rel='noopener'>{esc(l.get('nome') or l['url'])}</a>"
            for l in dados["links"]) + ".</p>")
    fora = ""
    if dados["fora"]:
        fora = ("<details class='esp-fora'><summary>Conferidos e deixados de fora "
                f"<span class='qtd'>{len(dados['fora'])}</span></summary><ul>"
                + "".join(f"<li><b>{esc(f.get('nome') or '')}:</b> {esc(f.get('motivo') or '')}</li>" for f in dados["fora"])
                + "</ul></details>")
    legenda = ("<p class='esp-legenda'>Só instituições com IGC 4 ou 5 no MEC (IGC 3 só se conhecida no país). "
               "<span class='esp-m ok'>azul</span> bate com o seu filtro · "
               "<span class='esp-m fora'>cinza</span> fica fora dele ou é só informação · "
               "<span class='esp-m aviso'>vermelho</span> falta confirmar ou prazo curto</p>")
    return ("<section class='painel area-fisica' id='p-especializacoes'>" + _nav_area("especializacoes")
            + f"<p class='intro'>{INTRO['especializacoes']}</p>" + legenda
            + "".join(blocos) + checklist + links + fora + "</section>")
