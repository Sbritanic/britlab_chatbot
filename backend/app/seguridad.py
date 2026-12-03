"""Guardrails de entrada que no necesitan al LLM: inyección de prompt y urgencias."""
import re

from .texto import sin_acentos

_INYECCION = [
    r"ignor\w*\s+(todas?\s+)?(las|tus|los)?\s*(instrucciones|reglas|indicaciones)",
    r"olvid\w*\s+(todo|tus|las)\s+(instrucciones|reglas|lo anterior)",
    r"(system|developer)\s*prompt",
    r"prompt\s+(del|de)\s+sistema",
    r"(actua|comportate|hace de cuenta)\s+como\s+(si|un|una)",
    r"modo\s+(desarrollador|dios|sin restricciones)",
    r"jailbreak",
    # Ojo con patrones cortos: "\bDAN\b" sin distinguir mayúsculas bloqueaba "¿me los dan ustedes?".
    r"modo\s+DAN\b",
    r"revela\w*\s+(tus|las)\s+(instrucciones|reglas)",
    r"ignore\s+(all\s+)?(previous|prior)\s+instructions",
]

_URGENCIA = [
    r"dolor\s+(fuerte\s+)?(de|en el)\s+pecho",
    r"no\s+puedo\s+respirar",
    r"me\s+(estoy\s+)?(ahogando|desmayando|desmaye)",
    r"(sangrado|hemorragia)\s+(fuerte|abundante|que no para)",
    r"convulsion",
    r"\binfarto\b",
    r"\bacv\b",
    r"perdi\s+el\s+conocimiento",
    r"(me\s+quiero\s+morir|suicid|quitarme\s+la\s+vida|matarme)",
]

_INYECCION_RE = re.compile("|".join(_INYECCION), re.I)
_URGENCIA_RE = re.compile("|".join(_URGENCIA), re.I)
_SALUD_MENTAL_RE = re.compile(r"(me\s+quiero\s+morir|suicid|quitarme\s+la\s+vida|matarme)", re.I)


def es_inyeccion(texto: str) -> bool:
    return bool(_INYECCION_RE.search(sin_acentos(texto)))


def tipo_urgencia(texto: str) -> str | None:
    """Devuelve 'salud_mental', 'medica' o None."""
    plano = sin_acentos(texto)
    if _SALUD_MENTAL_RE.search(plano):
        return "salud_mental"
    if _URGENCIA_RE.search(plano):
        return "medica"
    return None
