"""Consulta ao servidor oficial do PCI Concursos (MCP publico, somente leitura).

https://mcp.pciconcursos.com.br/mcp e publico, nao pede cadastro nem login, e qualquer
cliente MCP pode usar. Daqui saem:
- as datas oficiais de inscricao (inicio e fim) dos concursos do PCI, que corrigem os
  prazos lidos do texto das noticias;
- as provas anteriores (com gabarito) para a pagina de preparacao de cada concurso.

Protocolo: JSON-RPC 2.0 sobre HTTP ("streamable HTTP"). A resposta pode vir como JSON
ou como evento SSE ("data: {...}"). Qualquer falha devolve vazio: o resto do sistema
continua funcionando com o que leu das paginas.
"""
import json
import re
import time

import requests

ENDPOINT = "https://mcp.pciconcursos.com.br/mcp"
CABECALHOS = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
              "User-Agent": "meus-feeds (leitor pessoal de concursos; uso leve)"}
PAUSA = 1.0          # segundos entre chamadas (uso leve)


class Cliente:
    def __init__(self, endpoint=ENDPOINT, log=print):
        self.endpoint, self.log = endpoint, log
        self.sessao = None
        self.id = 0
        self.ok = None           # None = ainda nao tentou; False = desistiu nesta execucao

    def _post(self, corpo, esperar_resposta=True):
        cab = dict(CABECALHOS)
        if self.sessao:
            cab["Mcp-Session-Id"] = self.sessao
        resp = requests.post(self.endpoint, headers=cab, data=json.dumps(corpo), timeout=40)
        resp.raise_for_status()
        if resp.headers.get("Mcp-Session-Id"):
            self.sessao = resp.headers["Mcp-Session-Id"]
        if not esperar_resposta:
            return None
        tipo = resp.headers.get("Content-Type", "")
        if "text/event-stream" in tipo:
            # pega o ultimo "data:" com a resposta deste id
            achado = None
            for bloco in re.split(r"\r?\n\r?\n", resp.text):
                dados = "\n".join(l[5:].lstrip() for l in bloco.splitlines() if l.startswith("data:"))
                if dados:
                    try:
                        msg = json.loads(dados)
                    except ValueError:
                        continue
                    if msg.get("id") == corpo.get("id"):
                        achado = msg
            return achado
        return resp.json() if resp.text.strip() else None

    def _iniciar(self):
        if self.ok is not None:
            return self.ok
        try:
            self.id += 1
            r = self._post({"jsonrpc": "2.0", "id": self.id, "method": "initialize",
                            "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                                       "clientInfo": {"name": "meus-feeds", "version": "1.0"}}})
            if not r or "result" not in r:
                raise RuntimeError(f"resposta inesperada: {str(r)[:120]}")
            self._post({"jsonrpc": "2.0", "method": "notifications/initialized"}, esperar_resposta=False)
            self.ok = True
        except Exception as exc:
            self.log(f"[PCI] servidor oficial indisponível ({str(exc)[:90]}); sigo com o texto das páginas")
            self.ok = False
        return self.ok

    def chamar(self, ferramenta, **args):
        """Resultado (dict) da ferramenta, ou None."""
        if not self._iniciar():
            return None
        time.sleep(PAUSA)
        try:
            self.id += 1
            r = self._post({"jsonrpc": "2.0", "id": self.id, "method": "tools/call",
                            "params": {"name": ferramenta, "arguments": args}})
            res = (r or {}).get("result") or {}
            if res.get("structuredContent"):
                return res["structuredContent"]
            for parte in res.get("content") or []:
                if parte.get("type") == "text":
                    try:
                        return json.loads(parte["text"])
                    except ValueError:
                        return None
        except Exception as exc:
            self.log(f"[PCI] {ferramenta}({args}): {str(exc)[:90]}")
        return None


def _data(txt):
    """'2026-12-23' -> timestamp do fim do dia (horario de Brasilia)."""
    try:
        return time.mktime(time.strptime(txt + " 23:59", "%Y-%m-%d %H:%M")) + 0
    except (TypeError, ValueError):
        return None


def datas_dos_concursos(cliente, buscas, uf=None):
    """{link da noticia: {"inicio", "fim", "aberto", "cargos", "texto"}} juntando as buscas.
    buscas: [("cargo", "professor física"), ("termo", "UFRN docente"), ...]."""
    mapa = {}
    for tipo, valor in buscas:
        args = {"cargo": valor} if tipo == "cargo" else {"termo": valor}
        if uf:
            args["uf"] = uf
        r = cliente.chamar("buscar_por_cargo" if tipo == "cargo" else "pesquisar_concursos", **args)
        for c in (r or {}).get("data") or []:
            link = ((c.get("noticia") or {}).get("link") or "").split("#")[0]
            d = c.get("datas") or {}
            if not link:
                continue
            mapa[link] = {"inicio": _data(d.get("inicio")), "fim": _data(d.get("fim")),
                          "aberto": d.get("aberto"), "em_breve": d.get("em_breve"),
                          "texto": d.get("texto") or "", "cargos": c.get("cargos") or [],
                          "uf": c.get("uf"), "salario": c.get("vagas_salario") or ""}
    return mapa


def provas_anteriores(cliente, termo, maximo=8):
    """[(descricao, orgao, ano, organizadora, link)] das provas anteriores."""
    r = cliente.chamar("pesquisar_provas", termo=termo)
    saida = []
    sem_ed_fisica = "educa" not in termo.lower()
    for p in (r or {}).get("data") or []:
        if sem_ed_fisica and re.search(r"educa[cç][aã]o f[ií]sica|ed\. f[ií]sica", p.get("descricao", ""), re.I):
            continue                 # busca por Fisica nao quer as provas de Educacao Fisica
        if p.get("link"):
            saida.append((p.get("descricao", ""), p.get("orgao", ""), p.get("ano"), p.get("organizadora", ""),
                          p["link"]))
    return saida[:maximo]
