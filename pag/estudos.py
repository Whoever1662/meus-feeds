"""v169: Fisica > Estudos. Aulas em video e notas de aula gratuitas para concurso de professor de Fisica, de
Mecanica Classica, Quantica, Estatistica e Eletromagnetismo. A lista fica no estudos.yml (raiz do repositorio):
para incluir, tirar ou mudar um item, edite so aquele arquivo. Pagina estatica, sem itens novos nem lidos."""
import html
from pathlib import Path

import yaml

ARQ_ESTUDOS = Path(__file__).resolve().parent.parent / "estudos.yml"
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
    saida = []
    for m in dados.get("materias") or []:
        itens = [i for i in m.get("itens") or [] if isinstance(i, dict) and str(i.get("url") or "").startswith("https://")]
        itens.sort(key=lambda i: (int(i.get("nivel") or 2), _ORDEM_TIPO.get(i.get("tipo"), 1)))
        if itens:
            saida.append({"id": m.get("id") or "", "nome": m.get("nome") or "", "itens": itens})
    return saida


def _item(i):
    n = int(i.get("nivel") or 2)
    tipo = _TIPO.get(i.get("tipo"), "Notas")
    lingua = "Português" if i.get("idioma") == "pt" else "Inglês"
    return (f"<li class='est-item est-n{n}'><a class='est-tit' href='{_e(i['url'])}' target='_blank' rel='noopener'>"
            f"{_e(i.get('titulo'))}</a><span class='est-autor'>{_e(i.get('autor'))}</span>"
            f"<span class='est-tags'><span class='est-nivel'>{_NIVEL_CURTO.get(n, '')}</span>"
            f"<span class='est-tag'>{tipo}</span><span class='est-tag'>{lingua}</span></span>"
            + (f"<p class='est-nota'>{_e(i.get('nota'))}</p>" if i.get("nota") else "") + "</li>")


def _painel_estudos(dados=None):
    materias = dados if dados is not None else ler_estudos()
    indice = "".join(f"<a class='est-m-{_e(m['id'])}' href='#est-{_e(m['id'])}'><b class='est-letra'>{_e(_LETRA.get(m['id'], m['nome'][:1]))}</b>"
                     f"{_e(m['nome'])} <span class='n'>{len(m['itens'])}</span></a>" for m in materias)
    blocos = []
    for m in materias:
        por_nivel = []
        for n in (1, 2, 3):
            itens = [i for i in m["itens"] if int(i.get("nivel") or 2) == n]
            if itens:
                por_nivel.append(f"<div class='est-grupo'><h3>{_NIVEIS[n]}</h3><ul class='est-lista'>"
                                 + "".join(_item(i) for i in itens) + "</ul></div>")
        conta = {t: sum(1 for i in m["itens"] if (i.get("tipo") or "notas") == t) for t in _TIPO}
        resumo = " · ".join(f"{n} {r.lower() if n == 1 else {'Vídeo': 'vídeos', 'Notas': 'notas', 'Exercícios': 'listas e provas'}[r]}"
                            for t, r in _TIPO.items() if (n := conta[t]))
        # v171 (Diego, 24/12/2026): cada materia num bloco proprio, com cor e cabecalho, sem clique a mais
        blocos.append(f"<section class='est-materia est-m-{_e(m['id'])}' id='est-{_e(m['id'])}'>"
                      f"<header class='est-cab'><b class='est-letra'>{_e(_LETRA.get(m['id'], m['nome'][:1]))}</b>"
                      f"<div><h2>{_e(m['nome'])}</h2><p>{_e(resumo)}</p></div></header>"
                      + "".join(por_nivel) + "</section>")
    corpo = ("".join(blocos) if blocos else "<p class='vazio'>A lista de estudos está vazia.</p>")
    return ("<section class='painel area-fisica' id='p-estudos'>" + _nav_area("estudos")
            + "<p class='intro'>Aulas em vídeo, notas de aula e listas e provas resolvidas, gratuitas, em português e em inglês, para a prova de "
              "concurso de professor de Física. Em cada matéria, do nível de graduação básica ao de pós-graduação; "
              "os concursos costumam cobrar graduação avançada e pós. Todos os links abrem em outra aba.</p>"
            + (f"<nav class='est-indice' aria-label='Matérias'>{indice}</nav>" if indice else "")
            + corpo + "</section>")
