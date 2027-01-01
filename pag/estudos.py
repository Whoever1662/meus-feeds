"""v169: Fisica > Estudos. Aulas em video e notas de aula gratuitas para concurso de professor de Fisica, de
Mecanica Classica, Quantica, Estatistica e Eletromagnetismo. A lista fica no estudos.yml (raiz do repositorio):
para incluir, tirar ou mudar um item, edite so aquele arquivo. Pagina estatica, sem itens novos nem lidos."""
import html
from pathlib import Path

import yaml

ARQ_ESTUDOS = Path(__file__).resolve().parent.parent / "estudos.yml"
ARQ_AULAS = Path(__file__).resolve().parent.parent / "estudos_aulas.yml"     # v172: aula por aula
_NIVEIS = {1: "Graduação básica", 2: "Graduação avançada", 3: "Pós-graduação"}
_NIVEL_CURTO = {1: "básico", 2: "avançado", 3: "pós"}
_TIPO = {"video": "Vídeo", "notas": "Notas", "exercicios": "Exercícios"}      # v171: listas e provas resolvidas
_ORDEM_TIPO = {"video": 0, "notas": 1, "exercicios": 2}
_LETRA = {"classica": "M", "quantica": "Q", "estatistica": "E", "eletro": "EM"}


def _e(t):
    return html.escape(str(t or ""), quote=True)


def ler_estudos(arq=None):
    """Le o estudos.yml; arquivo ausente ou quebrado vira lista vazia (o site nao cai por isso)."""
    try:
        dados = yaml.safe_load(Path(arq or ARQ_ESTUDOS).read_text(encoding="utf-8")) or {}
    except Exception as exc:
        print(f"[ESTUDOS] não consegui ler o estudos.yml: {exc}")
        return []
    try:                                     # v172: aulas de cada material (arquivo a parte; sem ele, so os materiais)
        aulas = (yaml.safe_load(ARQ_AULAS.read_text(encoding="utf-8")) or {}).get("materias") or {} if arq is None else {}
    except Exception as exc:
        print(f"[ESTUDOS] não consegui ler o estudos_aulas.yml: {exc}")
        aulas = {}
    saida = []
    for m in dados.get("materias") or []:
        por_url = aulas.get(m.get("id")) or {}
        for i in m.get("itens") or []:
            if isinstance(i, dict):
                i["aulas"] = [a for a in por_url.get(i.get("url")) or []
                              if isinstance(a, dict) and str(a.get("url") or "").startswith(("https://", "http://"))]
        itens = [i for i in m.get("itens") or [] if isinstance(i, dict) and str(i.get("url") or "").startswith("https://")]
        itens.sort(key=lambda i: (int(i.get("nivel") or 2), _ORDEM_TIPO.get(i.get("tipo"), 1)))
        if itens:
            saida.append({"id": m.get("id") or "", "nome": m.get("nome") or "", "itens": itens})
    return saida


def _aulas(i):
    """v172: a lista das aulas (tema e link de cada uma), fechada; abre ao tocar."""
    al = i.get("aulas") or []
    if not al:
        return ""
    nome = "aula" if i.get("tipo") == "video" else "parte"
    linhas = "".join(f"<li><span class='est-an'>{_e(a.get('n'))}</span><a href='{_e(a['url'])}' target='_blank' rel='noopener'>"
                     f"{_e(a.get('tema'))}</a></li>" for a in al)
    return (f"<details class='est-aulas'><summary>Ver as {len(al)} {nome}s com tema e link</summary>"
            f"<ol>{linhas}</ol></details>")


def _item(i):
    """v172: o mesmo cartao das outras abas (titulo, linha de autor, etiquetas, nota) e as aulas embaixo."""
    n = int(i.get("nivel") or 2)
    tipo = _TIPO.get(i.get("tipo"), "Notas")
    lingua = "Português" if i.get("idioma") == "pt" else "Inglês"
    return (f"<div class='card v143 doc est-card est-n{n}'>"
            f"<h3><a href='{_e(i['url'])}' target='_blank' rel='noopener'>{_e(i.get('titulo'))}</a></h3>"
            f"<div class='card-linha'><span class='card-org'>{_e(i.get('autor'))}</span></div>"
            f"<div class='card-sub'><span class='tag'>{_NIVEL_CURTO.get(n, '')}</span><span class='tag'>{tipo}</span>"
            f"<span class='tag'>{lingua}</span>" + (f"<span class='tag'>{len(i['aulas'])} {'aulas' if i.get('tipo') == 'video' else 'partes'}</span>" if i.get("aulas") else "")
            + "</div>" + (f"<p class='est-nota'>{_e(i.get('nota'))}</p>" if i.get("nota") else "") + _aulas(i) + "</div>")


def _painel_estudos(dados=None):
    materias = dados if dados is not None else ler_estudos()
    total_aulas = sum(len(i.get("aulas") or []) for m in materias for i in m["itens"])
    indice = "".join(f"<a class='pag' href='#est-{_e(m['id'])}'>{_e(m['nome'])} <span class='n'>{len(m['itens'])}</span></a>"
                     for m in materias)
    blocos = []
    for m in materias:
        por_nivel = []
        for n in (1, 2, 3):
            itens = [i for i in m["itens"] if int(i.get("nivel") or 2) == n]
            if itens:
                por_nivel.append(f"<div class='divisor'>{_NIVEIS[n]}</div><div class='est-cards'>"
                                 + "".join(_item(i) for i in itens) + "</div>")
        conta = {t: sum(1 for i in m["itens"] if (i.get("tipo") or "notas") == t) for t in _TIPO}
        resumo = " · ".join(f"{q} {r.lower() if q == 1 else {'Vídeo': 'vídeos', 'Notas': 'notas', 'Exercícios': 'listas e provas'}[r]}"
                            for t, r in _TIPO.items() if (q := conta[t]))
        n_aulas = sum(len(i.get("aulas") or []) for i in m["itens"])
        # v172 (Diego, 24/12/2026): o mesmo visual das outras abas; cada materia num bloco com titulo proprio
        blocos.append(f"<section class='est-materia' id='est-{_e(m['id'])}'>"
                      f"<div class='concurso-topo est-topo'><h2>{_e(m['nome'])}</h2>"
                      f"<span class='qtd'>{_e(resumo)}" + (f" · {n_aulas} aulas destrinchadas" if n_aulas else "") + "</span></div>"
                      + "".join(por_nivel) + "</section>")
    corpo = ("".join(blocos) if blocos else "<p class='vazio'>A lista de estudos está vazia.</p>")
    return ("<section class='painel area-fisica' id='p-estudos'>" + _nav_area("estudos")
            + "<p class='intro'>Aulas em vídeo, notas de aula e listas e provas resolvidas, gratuitas, em português e em "
              f"inglês, para o concurso de professor de Física. Em cada material, o botão abre as aulas uma a uma, com o tema e "
              f"o link de cada aula ({total_aulas} no total). Todos os links abrem em outra aba.</p>"
            + (f"<nav class='paginas-abas est-indice' aria-label='Matérias'>{indice}</nav>" if indice else "")
            + corpo + "</section>")
