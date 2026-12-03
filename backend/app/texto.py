"""Limpieza y normalización de texto."""
import hashlib
import re
import unicodedata

from bs4 import BeautifulSoup, NavigableString, Tag

_BLOQUE = {"div", "p", "br", "ul", "ol", "li", "h1", "h2", "h3", "h4", "tr"}


def html_a_markdown(html: str | None) -> str:
    """Convierte el HTML del editor del panel a Markdown simple.

    Conserva negritas, listas y saltos de línea; descarta estilos y etiquetas.
    """
    if not html or not html.strip():
        return ""
    soup = BeautifulSoup(html, "html.parser")

    def recorrer(nodo) -> str:
        if isinstance(nodo, NavigableString):
            return str(nodo)
        if not isinstance(nodo, Tag):
            return ""
        interior = "".join(recorrer(h) for h in nodo.children)
        nombre = nodo.name
        if nombre in ("b", "strong"):
            limpio = interior.strip()
            return f"**{limpio}**" if limpio else ""
        if nombre == "li":
            return f"\n- {interior.strip()}\n"
        if nombre == "br":
            return "\n"
        if nombre in _BLOQUE:
            return f"\n{interior}\n"
        return interior

    texto = recorrer(soup).replace("\xa0", " ")
    texto = re.sub(r"\*\*\s*:\s*\*\*", ":", texto)
    lineas = [re.sub(r"[ \t]+", " ", l).strip() for l in texto.splitlines()]
    texto = "\n".join(lineas)
    texto = re.sub(r"\n{3,}", "\n\n", texto)
    return texto.strip()


_AYUNO_HORAS = re.compile(r"ayuno\s*(?:de|:)?\s*(\d{1,2})\s*(?:h\b|hs\b|horas?\b)", re.I)
_SIN_AYUNO = re.compile(r"no\s+requiere\s+ayuno|sin\s+ayuno|no\s+es\s+necesario\s+(el\s+)?ayuno", re.I)


def extraer_ayuno_horas(indicaciones: str) -> int | None:
    """Horas de ayuno indicadas en el texto; 0 si dice que no requiere; None si no lo menciona.

    Provisorio: lo ideal es que el panel tenga un campo numérico "ayuno_horas" por estudio.
    """
    plano = indicaciones.replace("*", "")
    if horas := [int(h) for h in _AYUNO_HORAS.findall(plano)]:
        return max(horas)
    if _SIN_AYUNO.search(plano):
        return 0
    return None


def sin_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def normalizar(texto: str) -> str:
    """Minúsculas, sin acentos ni signos: para comparar nombres y deduplicar preguntas."""
    texto = sin_acentos(texto.lower())
    texto = re.sub(r"[^a-z0-9ñ ]+", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()


def hash_texto(*partes: str) -> str:
    return hashlib.sha256("\x1f".join(partes).encode()).hexdigest()
