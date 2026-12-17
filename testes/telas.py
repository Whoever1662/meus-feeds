"""Teste das telas do site (v149).

Abre as paginas de docs/ no Chromium e no Firefox, em 1280, 390 e 360 px,
e falha se:
  - alguma pagina ficar mais larga que a tela (rolagem para o lado);
  - aparecer erro de JavaScript (erro na pagina ou no console).
Sem JS, confere so a largura, em 360 px.

Uso:  python testes/telas.py [pasta] [navegadores]
      pasta padrao: docs ; navegadores padrao: chromium,firefox
Precisa de:  pip install playwright && python -m playwright install chromium firefox
"""
import functools
import http.server
import os
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

LARGURAS = (1280, 390, 360)
MAX_FICHAS = 4          # so algumas paginas e/<id>.html, para nao demorar
PULAR = {"fichas.html"}  # pedaco carregado pelo JS, nao e pagina inteira


def paginas(raiz: Path):
    lista, fichas = [], []
    for p in sorted(raiz.rglob("*.html")):
        rel = p.relative_to(raiz).as_posix()
        if rel in PULAR or rel.startswith(("cal/", "concurso/")):
            continue
        if rel.startswith("e/"):
            fichas.append(rel)
            continue
        if rel.endswith("index.html"):
            rel = rel[: -len("index.html")]
        lista.append(rel)
    return lista + fichas[:MAX_FICHAS]


def servir(raiz: Path):
    class Quieto(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    h = functools.partial(Quieto, directory=str(raiz))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}/"


LARGURA_JS = """() => {
  const d = document.documentElement, w = innerWidth;
  if (d.scrollWidth <= w + 1) return null;
  const fora = [];
  for (const el of document.body.querySelectorAll('*')) {
    const r = el.getBoundingClientRect();
    if (r.width && r.right > w + 1) {
      let p = el.parentElement, rola = false;
      while (p && p !== document.body) {
        const s = getComputedStyle(p);
        if (/(auto|scroll|hidden|clip)/.test(s.overflowX)) { rola = true; break; }
        p = p.parentElement;
      }
      if (!rola) fora.push(el.tagName.toLowerCase() + (el.className && typeof el.className === 'string' ? '.' + el.className.trim().split(/\\s+/).join('.') : ''));
    }
    if (fora.length >= 3) break;
  }
  return d.scrollWidth + 'px numa tela de ' + w + 'px' + (fora.length ? ' (' + fora.join(', ') + ')' : '');
}"""


def testar(pw, nome, base, lista, problemas):
    exe = os.environ.get("CHROMIUM_PATH") if nome == "chromium" else None
    nav = getattr(pw, nome).launch(executable_path=exe) if exe else getattr(pw, nome).launch()
    for js in (True, False):
        for larg in (LARGURAS if js else (360,)):
            ctx = nav.new_context(viewport={"width": larg, "height": 800},
                                  java_script_enabled=js, service_workers="block")
            pg = ctx.new_page()
            erros = []
            pg.on("pageerror", lambda e: erros.append(str(e).splitlines()[0]))
            pg.on("console", lambda m: m.type == "error" and erros.append(m.text[:200]))
            for rel in lista:
                erros.clear()
                onde = f"{nome} {larg}px {'com' if js else 'sem'} JS: /{rel}"
                try:
                    r = pg.goto(base + rel, wait_until="load", timeout=30000)
                    if r and r.status >= 400:
                        problemas.append(f"{onde}: resposta {r.status}")
                        continue
                    pg.wait_for_timeout(300)
                    larga = pg.evaluate(LARGURA_JS)
                except Exception as e:  # noqa: BLE001
                    problemas.append(f"{onde}: nao abriu ({str(e).splitlines()[0]})")
                    continue
                if larga:
                    problemas.append(f"{onde}: pagina mais larga que a tela, {larga}")
                # Aviso do Firefox quando a pagina esta em segundo plano (teste sem tela):
                # a animacao de troca de pagina e pulada; nao e erro do site.
                erros[:] = [e for e in erros if "Skipped ViewTransition" not in e]
                for e in dict.fromkeys(erros):
                    problemas.append(f"{onde}: erro de JS: {e}")
            ctx.close()
    nav.close()


def main():
    raiz = Path(sys.argv[1] if len(sys.argv) > 1 else "docs").resolve()
    navs = (sys.argv[2] if len(sys.argv) > 2 else "chromium,firefox").split(",")
    lista = paginas(raiz)
    srv, base = servir(raiz)
    problemas = []
    with sync_playwright() as pw:
        for n in navs:
            testar(pw, n.strip(), base, lista, problemas)
    srv.shutdown()
    total = len(lista) * len(navs) * (len(LARGURAS) + 1)
    linhas = [f"{len(lista)} paginas, {', '.join(navs)}, {total} aberturas."]
    linhas += [f"- {p}" for p in problemas] or ["Tudo certo: nenhuma pagina passou da tela e nao houve erro de JS."]
    texto = "\n".join(linhas)
    print(texto)
    resumo = os.environ.get("GITHUB_STEP_SUMMARY")
    if resumo:
        with open(resumo, "a", encoding="utf-8") as f:
            f.write("## Teste das telas\n\n" + texto + "\n")
    sys.exit(1 if problemas else 0)


if __name__ == "__main__":
    main()
