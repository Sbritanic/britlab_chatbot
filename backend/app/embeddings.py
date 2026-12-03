"""Embeddings con Gemini, con caché en Redis para las consultas."""
import asyncio
import hashlib
import json
import logging

from pydantic_ai import ModelHTTPError
from pydantic_ai.embeddings import Embedder

from .config import Config

log = logging.getLogger(__name__)


class Embeddings:
    def __init__(self, config: Config, redis=None):
        self._embedder = Embedder(config.embedding_modelo, settings={"dimensions": config.embedding_dimensiones})
        self._redis = redis
        self._modelo = config.embedding_modelo

    async def consulta(self, texto: str) -> list[float] | None:
        """Embedding de una consulta. Devuelve None si falla: la búsqueda sigue sin vectores."""
        clave = f"emb:{hashlib.sha256((self._modelo + texto).encode()).hexdigest()}"
        if self._redis is not None:
            guardado = await self._redis.get(clave)
            if guardado:
                return json.loads(guardado)
        try:
            resultado = await self._embedder.embed_query(texto)
        except Exception as exc:  # cuota agotada, red, etc.
            log.warning("No se pudo generar el embedding de la consulta: %s", exc)
            return None
        vector = list(resultado.embeddings[0])
        if self._redis is not None:
            await self._redis.set(clave, json.dumps(vector), ex=86400)
        return vector

    async def documentos(self, textos: list[str], lote: int = 20) -> list[list[float]]:
        """Embeddings de documentos en lotes, reintentando si se agota la cuota (plan gratuito)."""
        vectores: list[list[float]] = []
        for i in range(0, len(textos), lote):
            parte = textos[i : i + lote]
            for intento in range(5):
                try:
                    resultado = await self._embedder.embed_documents(parte)
                    vectores.extend(list(v) for v in resultado.embeddings)
                    break
                except ModelHTTPError as exc:
                    if exc.status_code != 429 or intento == 4:
                        raise
                    espera = 15 * (intento + 1)
                    log.info("Cuota de embeddings agotada, reintento en %ss", espera)
                    await asyncio.sleep(espera)
        return vectores
