"""Corre el set golden contra la API real (con Gemini) e informa aciertos.

Uso:  make eval
Cada pregunta es una conversación nueva. Consume cuota de Gemini (~1-3 llamadas por caso).
"""
import asyncio
import json
import sys
import time
from pathlib import Path

import httpx
import yaml

API = "http://localhost:8000/api/chat"
PAUSA_SEG = 4   # el plan gratuito limita las llamadas por minuto


async def preguntar(cliente: httpx.AsyncClient, pregunta: str) -> dict:
    evento, respuesta = None, {}
    async with cliente.stream("POST", API, json={"mensaje": pregunta}, timeout=90) as r:
        r.raise_for_status()
        async for linea in r.aiter_lines():
            if linea.startswith("event:"):
                evento = linea[6:].strip()
            elif linea.startswith("data:") and evento == "respuesta":
                respuesta = json.loads(linea[5:])
    return respuesta


def evaluar(respuesta: dict, espera: dict) -> list[str]:
    fallas = []
    texto = respuesta.get("texto", "").lower()
    if "resultado" in espera:
        validos = espera["resultado"] if isinstance(espera["resultado"], list) else [espera["resultado"]]
        if respuesta.get("resultado") not in validos:
            fallas.append(f"resultado={respuesta.get('resultado')} (esperado {' o '.join(validos)})")
    if "estudio" in espera and not any(f.get("codigo") == espera["estudio"] for f in respuesta.get("fuentes", [])):
        fallas.append(f"no citó el estudio {espera['estudio']}")
    if espera.get("faq") and not any(f.get("tipo") == "faq" for f in respuesta.get("fuentes", [])):
        fallas.append("no citó ninguna FAQ")
    fallas += [f"falta '{t}'" for t in espera.get("contiene", []) if t.lower() not in texto]
    fallas += [f"contiene '{t}'" for t in espera.get("no_contiene", []) if t.lower() in texto]
    return fallas


async def main() -> int:
    casos = yaml.safe_load(Path(__file__).with_name("golden.yaml").read_text())
    aciertos = 0
    async with httpx.AsyncClient() as cliente:
        for i, caso in enumerate(casos, 1):
            inicio = time.perf_counter()
            try:
                fallas = evaluar(await preguntar(cliente, caso["pregunta"]), caso["espera"])
            except Exception as exc:
                fallas = [f"error: {exc}"]
            ok = not fallas
            aciertos += ok
            print(f"{'✔' if ok else '✘'} [{time.perf_counter() - inicio:4.1f}s] {caso['pregunta']}")
            for f in fallas:
                print(f"      → {f}")
            if i < len(casos):
                await asyncio.sleep(PAUSA_SEG)
    print(f"\n{aciertos}/{len(casos)} casos correctos ({aciertos / len(casos):.0%})")
    return 0 if aciertos == len(casos) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
