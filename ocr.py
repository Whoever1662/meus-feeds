"""OCR de PDF escaneado (v137).

Alguns editais e retificacoes sao imagem (papel escaneado): o pypdf devolve pouco ou nenhum texto e
o sistema nao acha datas, cronograma nem programa. Quando o texto extraido tem menos de MIN_TEXTO
caracteres, este modulo passa as primeiras paginas pelo Tesseract (o mesmo OCR livre usado em toda
parte), em portugues.

Precisa de dois programas do sistema, instalados no workflow com
    sudo apt-get install -y tesseract-ocr tesseract-ocr-por poppler-utils
Sem eles, nada acontece (o texto fica como estava), entao o resto do sistema funciona igual.

Limites para nao pesar no Actions: no maximo MAX_PDFS_POR_RODADA PDFs por rodada, MAX_PAGINAS
paginas de cada um, 200 dpi em tons de cinza e TEMPO_MAX_S segundos por pagina.
Os programas sao chamados com lista de argumentos (sem shell) e arquivos numa pasta temporaria.
"""
import os
import shutil
import subprocess
import tempfile
import threading

MIN_TEXTO = 200
MAX_PDFS_POR_RODADA = 2
MAX_PAGINAS = 6
DPI = 200
TEMPO_MAX_S = 60

_TRAVA = threading.Lock()
_ESTADO = {"usados": 0, "lingua": None, "feitos": []}


def disponivel():
    return bool(shutil.which("tesseract") and shutil.which("pdftoppm"))


def _lingua():
    """'por' se o pacote de portugues estiver instalado; senao 'eng' (acentos saem piores)."""
    if _ESTADO["lingua"] is None:
        try:
            saida = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True,
                                   timeout=20).stdout + ""
        except Exception:
            saida = ""
        _ESTADO["lingua"] = "por" if "por" in saida.split() else "eng"
    return _ESTADO["lingua"]


def precisa(texto):
    return len((texto or "").strip()) < MIN_TEXTO


def _reservar():
    with _TRAVA:
        if _ESTADO["usados"] >= MAX_PDFS_POR_RODADA:
            return False
        _ESTADO["usados"] += 1
        return True


def texto_por_ocr(dados, paginas=MAX_PAGINAS):
    """Texto das primeiras paginas do PDF (bytes) lido por OCR. Levanta erro se algo falhar."""
    with tempfile.TemporaryDirectory(prefix="ocr-") as pasta:
        pdf = os.path.join(pasta, "doc.pdf")
        with open(pdf, "wb") as arq:
            arq.write(dados)
        subprocess.run(["pdftoppm", "-r", str(DPI), "-gray", "-png", "-f", "1", "-l", str(paginas),
                        pdf, os.path.join(pasta, "pg")],
                       check=True, capture_output=True, timeout=TEMPO_MAX_S * paginas)
        imagens = sorted(n for n in os.listdir(pasta) if n.startswith("pg") and n.endswith(".png"))
        partes = []
        for nome in imagens[:paginas]:
            r = subprocess.run(["tesseract", os.path.join(pasta, nome), "stdout", "-l", _lingua(), "--psm", "3"],
                               capture_output=True, text=True, timeout=TEMPO_MAX_S)
            if r.returncode == 0:
                partes.append(r.stdout)
        return "\n".join(partes)


def completar(texto, dados, origem=""):
    """Devolve o texto do pypdf ou, se ele veio quase vazio (PDF escaneado), o texto do OCR,
    dentro do limite da rodada. Nunca levanta erro."""
    if not precisa(texto) or not dados or dados[:5] != b"%PDF-" or not disponivel():
        return texto
    if not _reservar():
        return texto
    try:
        lido = texto_por_ocr(dados)
    except Exception as exc:
        print(f"[OCR] não consegui ler {origem[:80]}: {str(exc)[:80]}")
        return texto
    if len(lido.strip()) > len((texto or "").strip()):
        _ESTADO["feitos"].append(origem)
        print(f"[OCR] PDF escaneado lido por OCR ({len(lido)} caracteres): {origem[:80]}")
        return lido
    return texto


def resumo():
    if not disponivel():
        return "OCR desligado (tesseract/pdftoppm não instalados no workflow)"
    return f"{len(_ESTADO['feitos'])} PDF(s) escaneado(s) lido(s) por OCR nesta rodada"
