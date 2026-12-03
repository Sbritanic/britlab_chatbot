"""Detección y enmascarado de datos personales (DNI, CUIL, teléfono, mail, tarjeta, nombre).

Corre localmente: el texto se anonimiza ANTES de enviarse a Gemini y antes de guardarse.
Es deliberadamente simple (regex + dígitos verificadores). Expone la misma idea que
Presidio (analizar → anonimizar) para poder reemplazarlo por Presidio más adelante.
"""
import re
from dataclasses import dataclass, field


@dataclass
class ResultadoPII:
    texto: str
    entidades: list[str] = field(default_factory=list)


def _cuil_valido(digitos: str) -> bool:
    if len(digitos) != 11:
        return False
    pesos = [5, 4, 3, 2, 7, 6, 5, 4, 3, 2]
    suma = sum(int(d) * p for d, p in zip(digitos[:10], pesos))
    verificador = 11 - suma % 11
    verificador = {11: 0, 10: 9}.get(verificador, verificador)
    return verificador == int(digitos[10])


def _luhn_valido(digitos: str) -> bool:
    total = 0
    for i, d in enumerate(reversed(digitos)):
        n = int(d)
        if i % 2:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
_CUIL = re.compile(r"\b(20|23|24|27|30|33|34)[-\s.]?(\d{2}\.?\d{3}\.?\d{3})[-\s.]?(\d)\b")
_DNI_CON_PUNTOS = re.compile(r"\b\d{1,2}\.\d{3}\.\d{3}\b")
_DNI_CONTEXTO = re.compile(r"\b(dni|documento|d\.n\.i\.?)\s*(n(ro|°|º)?\.?\s*)?:?\s*(\d[\d.\s]{5,10}\d)", re.I)
_SECUENCIA_NUMERICA = re.compile(r"(?<![\w<])\+?\d[\d\s\-().]{5,22}\d(?![\w>])")
_NOMBRE = re.compile(
    r"\b((?i:soy|me llamo|mi nombre es|habla|paciente))\s+"
    r"([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\s+(?:de\s+)?[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+){0,3})"
)


def anonimizar(texto: str) -> ResultadoPII:
    encontradas: list[str] = []

    def marcar(etiqueta: str):
        encontradas.append(etiqueta)
        return f"<{etiqueta}>"

    texto = _EMAIL.sub(lambda m: marcar("EMAIL"), texto)

    def cuil(m: re.Match) -> str:
        digitos = re.sub(r"\D", "", m.group(0))
        return marcar("CUIL") if _cuil_valido(digitos) else m.group(0)

    texto = _CUIL.sub(cuil, texto)
    texto = _DNI_CONTEXTO.sub(lambda m: m.group(0).replace(m.group(4), marcar("DNI")), texto)
    texto = _DNI_CON_PUNTOS.sub(lambda m: marcar("DNI"), texto)

    def numero(m: re.Match) -> str:
        bruto = m.group(0)
        digitos = re.sub(r"\D", "", bruto)
        if 13 <= len(digitos) <= 19 and _luhn_valido(digitos):
            return marcar("TARJETA")
        if 8 <= len(digitos) <= 13 and (len(digitos) > 8 or re.search(r"[\s\-()+]", bruto)):
            return marcar("TELEFONO")
        if 7 <= len(digitos) <= 8:
            return marcar("DNI")
        return bruto

    texto = _SECUENCIA_NUMERICA.sub(numero, texto)
    texto = _NOMBRE.sub(lambda m: f"{m.group(1)} {marcar('PERSONA')}", texto)

    return ResultadoPII(texto=texto, entidades=sorted(set(encontradas)))
