"""Resumo automatico de editais para os feeds.

Para cada item novo de um feed com "resumir: true":
  1. abre a pagina do item e, se houver, os PDFs do edital;
  2. separa os trechos que falam de requisitos, remuneracao, datas e prova;
  3. pede a um modelo de IA gratuito do GitHub (GitHub Models) um resumo
     em campos fixos, usando so o texto do edital;
  4. se a IA nao estiver disponivel ou falhar, usa regras simples
     (valores em R$, linhas com datas, frases com "requisito" etc.).

Cada link e resumido uma unica vez (cache em docs/estado.json), mesmo que
apareca em varios feeds, como acontece entre as paginas do PCI.
"""

import datetime
import html
import io
import json
import os
import re
import time
import unicodedata
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

# Endereco atual do GitHub Models e o antigo (Azure), usado se o atual nao responder direito.
ENDERECOS_IA = [
    ("https://models.github.ai/inference/chat/completions", "openai/gpt-4o-mini"),
    ("https://models.inference.ai.azure.com/chat/completions", "gpt-4o-mini"),
]
IA_POR_EXECUCAO = 20        # resumos com IA em cada execucao
IA_POR_DIA = 120            # o plano gratuito permite cerca de 150 por dia
RESUMOS_POR_EXECUCAO = 30   # teto geral (IA + regras), para nao sobrecarregar os sites
PAUSA_IA = 4.5              # segundos entre chamadas (limite de ~15 por minuto)
MAX_CONTEXTO = 18000        # caracteres de edital enviados a IA
MAX_PDF_BYTES = 20 * 1024 * 1024
MAX_PDF_PAGINAS = 80
MAX_PDFS = 2
CABECALHOS = {
    "User-Agent": ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"),
    "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
}

GRUPOS = {
    "requisitos": ["requisito", "titulacao", "formacao exigida", "graduacao em", "licenciatura",
                   "bacharel", "doutorado em", "mestrado em", "escolaridade", "habilitacao",
                   "perfil", "qualificacao"],
    "remuneracao": ["r$", "remuneracao", "vencimento", "salario", "retribuicao por titulacao",
                    "bolsa", "auxilio", "subsidio", "valor mensal"],
    "datas": ["inscricao", "inscricoes", "cronograma", "periodo", "prova", "resultado",
              "homologacao", "recurso", "isencao", "prazo", "data provavel", "convocacao"],
    "prova": ["conteudo programatico", "programa", "pontos", "prova escrita", "prova didatica",
              "prova pratica", "bibliografia", "sorteio", "temas", "avaliacao de titulos",
              "etapas", "memorial", "entrevista", "defesa"],
}

DATA_RE = re.compile(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b|\b\d{1,2}\s+de\s+[a-zç]+\s+de\s+\d{4}\b")
REAIS_RE = re.compile(r"R\$\s?\d{1,3}(?:\.\d{3})*(?:,\d{2})?")


# ------------------------------------------------------------------ utilidades

def sem_acento(texto):
    nfkd = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in nfkd if not unicodedata.combining(c)).lower()


def limpar(texto):
    return re.sub(r"[ \t\r\f\v]+", " ", texto or "").strip()


def cortar(texto, limite):
    texto = limpar(texto)
    return texto if len(texto) <= limite else texto[:limite].rsplit(" ", 1)[0] + "..."


# ------------------------------------------------------------- leitura de fontes

def texto_da_pagina(html_pagina):
    """Texto principal de uma pagina HTML, em linhas."""
    sopa = BeautifulSoup(html_pagina, "html.parser")
    for lixo in sopa(["script", "style", "noscript", "nav", "header", "footer", "aside", "form"]):
        lixo.decompose()
    corpo = (sopa.select_one(".texto-dou") or sopa.select_one(".post-body")
             or sopa.select_one("#content-core") or sopa.select_one("article")
             or sopa.select_one("main") or sopa.body or sopa)
    linhas = [limpar(l) for l in corpo.get_text("\n").split("\n")]
    return "\n".join(l for l in linhas if l)


def links_de_pdf(html_pagina, base, texto_pagina=""):
    """PDFs citados na pagina, os que parecem edital primeiro."""
    sopa = BeautifulSoup(html_pagina, "html.parser")
    achados = []
    for a in sopa.find_all("a", href=True):
        href = a["href"]
        if ".pdf" not in href.lower():
            continue
        url = urljoin(base, href)
        rotulo = sem_acento(a.get_text(" ") + " " + href)
        achados.append((url, rotulo))
    # URLs de PDF escritas no texto (comum no DOU)
    for url in re.findall(r"https?://[^\s\"'<>]+\.pdf", texto_pagina, flags=re.I):
        achados.append((url, sem_acento(url)))
    vistos, ordenados = set(), []
    for url, rotulo in sorted(achados, key=lambda x: ("edital" not in x[1], "retific" in x[1])):
        if url not in vistos:
            vistos.add(url)
            ordenados.append(url)
    return ordenados[:MAX_PDFS]


def texto_do_pdf(url):
    from pypdf import PdfReader
    resp = requests.get(url, headers=CABECALHOS, timeout=60, stream=True)
    resp.raise_for_status()
    conteudo = io.BytesIO()
    for pedaco in resp.iter_content(65536):
        conteudo.write(pedaco)
        if conteudo.tell() > MAX_PDF_BYTES:
            raise ValueError("PDF grande demais")
    leitor = PdfReader(conteudo)
    partes = []
    for i, pagina in enumerate(leitor.pages):
        if i >= MAX_PDF_PAGINAS:
            break
        partes.append(pagina.extract_text() or "")
    return "\n".join(limpar(l) for l in "\n".join(partes).split("\n") if l.strip())


def reunir_texto(link):
    """Texto da pagina do item mais o dos PDFs de edital ligados a ela."""
    resp = requests.get(link, headers=CABECALHOS, timeout=40)
    resp.raise_for_status()
    tipo = resp.headers.get("Content-Type", "") if hasattr(resp, "headers") else ""
    if link.lower().endswith(".pdf") or "pdf" in tipo:
        return texto_do_pdf(link), ["o próprio PDF"]
    resp.encoding = resp.apparent_encoding or resp.encoding
    texto = texto_da_pagina(resp.text)
    fontes = ["página"]
    for url_pdf in links_de_pdf(resp.text, link, texto):
        try:
            texto += "\n\n[EDITAL EM PDF]\n" + texto_do_pdf(url_pdf)
            fontes.append("PDF do edital")
        except Exception as exc:
            print(f"[RESUMO] não consegui ler o PDF {url_pdf}: {exc}")
        time.sleep(1)
    return texto, fontes


# ------------------------------------------------------ selecao de trechos

def selecionar_trechos(texto, limite=MAX_CONTEXTO):
    """Comeco do texto + trechos em volta das linhas de cada assunto."""
    linhas = texto.split("\n")
    norm = [sem_acento(l) for l in linhas]
    escolhidas = set(range(min(len(linhas), 25)))  # cabecalho: cargo, vagas, orgao
    por_grupo = limite // (len(GRUPOS) + 1)
    for chaves in GRUPOS.values():
        usados = 0
        for i, l in enumerate(norm):
            if usados >= por_grupo:
                break
            if any(k in l for k in chaves):
                for j in range(max(0, i - 1), min(len(linhas), i + 3)):
                    if j not in escolhidas:
                        escolhidas.add(j)
                        usados += len(linhas[j])
    saida, total = [], 0
    for i in sorted(escolhidas):
        if total + len(linhas[i]) > limite:
            break
        saida.append(linhas[i])
        total += len(linhas[i]) + 1
    return "\n".join(saida)


# ------------------------------------------------------------------- IA

PROMPT = """Você recebe trechos de um edital ou anúncio de vaga (concurso, seleção ou bolsa) no Brasil.
Extraia as informações principais USANDO SOMENTE o texto fornecido. Não invente nada.
Se uma informação não aparecer no texto, use null. Seja conciso e escreva em português.
Se houver várias vagas ou áreas, priorize as de Física; cite outras áreas só de passagem.

Responda apenas com um JSON neste formato:
{
  "cargo": "cargo e área (e número de vagas, se houver)",
  "requisitos": "formação e titulação exigidas, em uma ou duas frases",
  "remuneracao": "valores e o que compõe (ex.: vencimento + retribuição por titulação), ou valor da bolsa",
  "datas": [{"evento": "inscrições", "data": "dd/mm/aaaa a dd/mm/aaaa"}],
  "prova": "etapas da seleção e pontos/conteúdo da prova, se listados (resuma a lista)",
  "observacoes": "algo importante que não caiba acima (taxa, regime de trabalho, local), ou null"
}
No campo datas, inclua no máximo 6 eventos, os mais importantes para o candidato."""


class SemCota(Exception):
    """A cota gratuita da IA acabou ou o servico recusou."""


def _chamar_ia(trechos, titulo, json_estrito):
    """POST para a IA sem seguir redirecionamentos automaticamente.

    O requests transforma um POST redirecionado num GET vazio, e o servidor
    responde so "OK". Aqui o redirecionamento e seguido a mao, mantendo o POST.
    """
    token = os.environ.get("GITHUB_TOKEN")
    url, modelo = ENDERECOS_IA[EXECUCAO["endereco"]]
    corpo = {
        "model": modelo,
        "messages": [
            {"role": "system", "content": PROMPT},
            {"role": "user", "content": f"Título do item: {titulo}\n\nTrechos:\n{trechos}"},
        ],
        "temperature": 0,
        "max_tokens": 800,
    }
    if json_estrito:
        corpo["response_format"] = {"type": "json_object"}
    cabecalhos = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    for _ in range(4):
        resp = requests.post(url, json=corpo, timeout=90, headers=cabecalhos,
                             allow_redirects=False)
        if resp.status_code in (301, 302, 303, 307, 308) and resp.headers.get("Location"):
            novo = urljoin(url, resp.headers["Location"])
            print(f"[RESUMO] IA redirecionou {url} -> {novo}; repetindo o POST no novo endereço")
            url = novo
            continue
        resp.url_final = url
        return resp
    return resp


def _conteudo_da_resposta(resp):
    """Extrai o texto da resposta da IA, explicando no erro o que veio de verdade."""
    bruto = getattr(resp, "text", "") or ""
    tipo = (getattr(resp, "headers", None) or {}).get("Content-Type", "?")
    try:
        dados = resp.json()
    except ValueError:
        raise ValueError(f"resposta não-JSON de {getattr(resp, 'url_final', '?')} "
                         f"(código {resp.status_code}, tipo {tipo}): {bruto[:300]!r}") from None
    try:
        conteudo = dados["choices"][0]["message"].get("content")
    except (KeyError, IndexError, TypeError, AttributeError):
        raise ValueError(f"formato inesperado: {json.dumps(dados)[:300]}") from None
    if not conteudo:
        raise ValueError(f"IA devolveu conteúdo vazio: {json.dumps(dados)[:300]}")
    return conteudo


def _ler_json(texto):
    texto = (texto or "").strip()
    texto = texto.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    inicio, fim = texto.find("{"), texto.rfind("}")
    if inicio < 0 or fim < 0:
        raise ValueError("a resposta da IA não contém JSON")
    dados = json.loads(texto[inicio:fim + 1])
    if not isinstance(dados, dict):
        raise ValueError("resposta da IA não é um objeto JSON")
    return dados


def resumo_por_ia(trechos, titulo):
    if not os.environ.get("GITHUB_TOKEN"):
        raise SemCota("sem GITHUB_TOKEN: falta o bloco env na etapa Gerar feeds do workflow")
    json_estrito = True
    for tentativa in range(5):
        resp = _chamar_ia(trechos, titulo, json_estrito)
        detalhe = (getattr(resp, "text", "") or "")[:300].replace("\n", " ")
        if resp.status_code in (401, 403):
            raise SemCota(f"IA respondeu {resp.status_code} (falta 'models: read' no workflow?): {detalhe}")
        if resp.status_code == 429:
            raise SemCota(f"IA respondeu 429, cota esgotada: {detalhe}")
        if resp.status_code == 413 or "tokens_limit" in detalhe or "too large" in detalhe.lower():
            trechos = trechos[: len(trechos) // 2]   # texto grande demais: manda a metade
            print(f"[RESUMO] texto grande demais para a IA; tentando com {len(trechos)} caracteres")
            continue
        if resp.status_code == 400 and json_estrito:
            json_estrito = False                       # alguns modelos recusam o modo JSON
            print(f"[RESUMO] IA recusou o modo JSON ({detalhe}); tentando sem ele")
            continue
        if resp.status_code >= 400:
            raise ValueError(f"IA respondeu {resp.status_code}: {detalhe}")
        try:
            return _ler_json(_conteudo_da_resposta(resp))
        except ValueError as exc:
            if "não-JSON" in str(exc) and EXECUCAO["endereco"] + 1 < len(ENDERECOS_IA):
                EXECUCAO["endereco"] += 1   # endereco atual respondeu algo estranho: tenta o outro
                print(f"[RESUMO] {exc}; tentando o endereço alternativo "
                      f"{ENDERECOS_IA[EXECUCAO['endereco']][0]}")
                continue
            if json_estrito:
                json_estrito = False   # tenta sem o modo JSON antes de desistir
                print(f"[RESUMO] resposta da IA não aproveitável ({exc}); tentando sem modo JSON")
                continue
            raise
    raise ValueError("IA recusou o pedido mesmo após as novas tentativas")


# ---------------------------------------------------------------- regras

def linhas_com(linhas, chaves, maximo, usadas, excluir=(), exigir=None):
    """Linhas que citam alguma das chaves, sem repetir linhas ja usadas."""
    achadas = []
    for i, linha in enumerate(linhas):
        if i in usadas or len(linha) < 12:
            continue
        n = sem_acento(linha)
        if not any(k in n for k in chaves) or any(k in n for k in excluir):
            continue
        if exigir and not exigir.search(linha):
            continue
        usadas.add(i)
        achadas.append(cortar(linha, 220))
        if len(achadas) >= maximo:
            break
    return achadas


def resumo_por_regras(texto):
    """Extracao simples, sem IA, linha a linha: devolve o mesmo formato da IA."""
    linhas = [l for l in texto.split("\n") if l.strip()]
    usadas = set()
    remuneracao = linhas_com(linhas, GRUPOS["remuneracao"], 3, usadas, exigir=REAIS_RE)
    datas = linhas_com(linhas, GRUPOS["datas"], 6, usadas,
                       exigir=re.compile(DATA_RE.pattern, re.I))
    requisitos = linhas_com(linhas, ["requisito", "titulacao", "formacao exigida", "graduacao em",
                                     "escolaridade", "doutorado em", "licenciatura"], 2, usadas,
                            excluir=["r$", "remuneracao", "retribuicao"])
    prova = []
    for i, linha in enumerate(linhas):
        n = sem_acento(linha)
        if i in usadas or not any(k in n for k in GRUPOS["prova"]):
            continue
        usadas.add(i)
        trecho = linha
        # Conteudo programatico costuma continuar na linha seguinte.
        if "conteudo programatico" in n or "pontos" in n:
            for k in range(i + 1, min(i + 3, len(linhas))):
                if k not in usadas:
                    usadas.add(k)
                    trecho += " " + linhas[k]
        prova.append(cortar(trecho, 260))
        if len(prova) >= 2:
            break
    return {
        "cargo": None,
        "requisitos": " | ".join(requisitos) or None,
        "remuneracao": " | ".join(remuneracao) or None,
        "datas": [{"evento": d, "data": ""} for d in datas],
        "prova": " | ".join(prova) or None,
        "observacoes": None,
    }


# ------------------------------------------------------------ formatacao

def para_html(dados, metodo, fontes):
    def campo(rotulo, valor):
        if not valor:
            return ""
        return f"<p><b>{rotulo}:</b> {html.escape(str(valor))}</p>"

    partes = [
        campo("Cargo", dados.get("cargo")),
        campo("Requisitos", dados.get("requisitos")),
        campo("Remuneração", dados.get("remuneracao")),
    ]
    datas = [d for d in (dados.get("datas") or []) if isinstance(d, dict) and d.get("evento")]
    if datas:
        itens = "".join(
            f"<li>{html.escape(str(d['evento']))}"
            + (f": {html.escape(str(d['data']))}" if d.get("data") else "") + "</li>"
            for d in datas)
        partes.append(f"<p><b>Datas:</b></p><ul>{itens}</ul>")
    partes += [campo("Prova", dados.get("prova")), campo("Observações", dados.get("observacoes"))]
    corpo = "".join(p for p in partes if p)
    if not corpo:
        return ""
    origem = "IA" if metodo == "ia" else "regras automáticas"
    return (corpo + f"<p><i>Resumo por {origem}, a partir de: {', '.join(fontes)}. "
            "Confira sempre no edital.</i></p>")


# ------------------------------------------------------------ orquestracao

# Contadores desta execucao (cada execucao do GitHub e um processo novo).
EXECUCAO = {"usadas": 0, "sem_cota": False, "resumos": 0, "falhas_seguidas": 0, "endereco": 0}
FALHAS_PARA_DESLIGAR = 3


def enriquecer(itens, cfg, estado):
    """Acrescenta o resumo a descricao dos itens (in-place)."""
    cache = estado.setdefault("_resumos", {})
    cota = estado.setdefault("_ia", {"dia": "", "usadas": 0})
    hoje = datetime.date.today().isoformat()
    if cota.get("dia") != hoje:
        cota.update(dia=hoje, usadas=0)
    tem_token = bool(os.environ.get("GITHUB_TOKEN"))

    for it in itens:
        link = it.get("link")
        if not link:
            continue
        registro = cache.get(link)
        ia_ok = tem_token and not EXECUCAO["sem_cota"] and cota["usadas"] < IA_POR_DIA
        # Resumo feito por regras porque a IA estava fora: refaz com IA quando ela voltar.
        if registro and registro.get("ia_pendente") and ia_ok:
            registro = None
        if registro is None:
            if EXECUCAO["resumos"] >= RESUMOS_POR_EXECUCAO or (
                    ia_ok and EXECUCAO["usadas"] >= IA_POR_EXECUCAO):
                continue  # limite desta execucao: o item e resumido na proxima
            EXECUCAO["resumos"] += 1
            # Sem IA (cota do dia esgotada, servico recusou ou sem token): usa as regras.
            registro = resumir_link(link, it.get("titulo", ""), ia_ok, cota)
            cache[link] = registro
        if registro.get("html"):
            original = it.get("descricao") or ""
            it["descricao_html"] = registro["html"] + (
                f"<p><b>Da listagem:</b> {html.escape(original)}</p>" if original else "")

    limite = time.time() - 120 * 86400
    for link in [k for k, v in cache.items() if v.get("quando", 0) < limite]:
        del cache[link]


def resumir_link(link, titulo, pode_ia, cota):
    try:
        texto, fontes = reunir_texto(link)
    except Exception as exc:
        print(f"[RESUMO] não consegui abrir {link}: {exc}")
        return {"html": "", "quando": time.time(), "erro": str(exc)[:200]}
    if len(texto) < 200:
        return {"html": "", "quando": time.time(), "erro": "página sem texto legível"}
    dados, metodo = None, "regras"
    if pode_ia:
        cota["usadas"] += 1          # tentativas tambem contam, para nunca estourar a cota
        EXECUCAO["usadas"] += 1
        try:
            time.sleep(PAUSA_IA)
            dados = resumo_por_ia(selecionar_trechos(texto), titulo)
            metodo = "ia"
            EXECUCAO["falhas_seguidas"] = 0
        except SemCota as exc:
            print(f"[RESUMO] IA indisponível ({exc}); usando regras")
            EXECUCAO["sem_cota"] = True
        except Exception as exc:
            EXECUCAO["falhas_seguidas"] += 1
            print(f"[RESUMO] IA falhou para {link} ({exc}); usando regras")
            if EXECUCAO["falhas_seguidas"] >= FALHAS_PARA_DESLIGAR:
                print(f"[RESUMO] IA desligada nesta execução após {FALHAS_PARA_DESLIGAR} "
                      "falhas seguidas; o resto vai por regras e será refeito depois")
                EXECUCAO["sem_cota"] = True
    if dados is None:
        dados = resumo_por_regras(texto)
    print(f"[RESUMO] {metodo}: {cortar(titulo, 80)}")
    return {"html": para_html(dados, metodo, fontes), "quando": time.time(), "metodo": metodo,
            # Se caiu nas regras sem a IA ter sido tentada com sucesso, tenta de novo depois.
            "ia_pendente": metodo != "ia"}
