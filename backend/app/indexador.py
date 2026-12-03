"""Sincroniza chatbot.documento con el contenido habilitado en las vistas.

Compara un hash por registro: solo regenera embeddings de lo nuevo o modificado,
y borra lo que dejó de estar habilitado.
"""
import logging
from dataclasses import dataclass

import asyncpg

from .embeddings import Embeddings
from .repositorio import fila_a_estudio, fila_a_faq
from .texto import hash_texto, normalizar

log = logging.getLogger(__name__)


@dataclass
class Documento:
    origen_id: int
    titulo: str
    claves: str
    contenido: str

    @property
    def hash(self) -> str:
        return hash_texto(self.titulo, self.claves, self.contenido)


async def documentos_deseados(conn: asyncpg.Connection, origen: str) -> list[Documento]:
    if origen == "estudio":
        docs = []
        for fila in await conn.fetch("SELECT * FROM chatbot.v_estudio"):
            e = fila_a_estudio(fila)
            otros = [n for n in [e.nemonico, e.codigo, *e.alias] if n]
            contenido = f"Estudio: {e.nombre}."
            if otros:
                contenido += f" También conocido como: {', '.join(otros)}."
            if e.muestra:
                contenido += f" Muestra: {e.muestra}."
            if e.indicaciones:
                contenido += f" Preparación: {e.indicaciones}"
            docs.append(Documento(e.id, e.nombre, normalizar(" ".join([e.nombre, *otros])), contenido))
        return docs
    if origen == "faq":
        return [
            Documento(f.id, f.pregunta, normalizar(f.pregunta), f"Pregunta: {f.pregunta}\nRespuesta: {f.respuesta}")
            for f in map(fila_a_faq, await conn.fetch("SELECT * FROM chatbot.v_faq"))
        ]
    raise ValueError(f"Origen desconocido: {origen}")


async def sincronizar(pool: asyncpg.Pool, embeddings: Embeddings | None, origen: str) -> int:
    """Devuelve la cantidad de documentos creados, modificados o borrados."""
    async with pool.acquire() as conn:
        deseados = {d.origen_id: d for d in await documentos_deseados(conn, origen)}
        existentes = {
            f["origen_id"]: (f["hash"], f["sin_embedding"])
            for f in await conn.fetch(
                "SELECT origen_id, hash, embedding IS NULL AS sin_embedding FROM chatbot.documento WHERE origen = $1",
                origen)
        }

        cambiados = [d for i, d in deseados.items() if existentes.get(i, (None,))[0] != d.hash]
        faltan_embedding = [d for i, d in deseados.items()
                            if embeddings and i in existentes and existentes[i] == (d.hash, True)]
        borrados = [i for i in existentes if i not in deseados]

        a_indexar = cambiados + faltan_embedding
        vectores: list[list[float] | None] = [None] * len(a_indexar)
        if embeddings and a_indexar:
            try:
                vectores = await embeddings.documentos([d.contenido for d in a_indexar])
            except Exception as exc:
                # Se guarda sin embedding; la próxima reconciliación reintenta.
                log.warning("No se pudieron generar embeddings (%s): se indexa solo por texto", exc)

        async with conn.transaction():
            for doc, vector in zip(a_indexar, vectores):
                await conn.execute(
                    """INSERT INTO chatbot.documento (origen, origen_id, titulo, claves, contenido, hash, embedding)
                       VALUES ($1, $2, $3, $4, $5, $6, $7)
                       ON CONFLICT (origen, origen_id) DO UPDATE
                       SET titulo = EXCLUDED.titulo, claves = EXCLUDED.claves, contenido = EXCLUDED.contenido,
                           hash = EXCLUDED.hash, embedding = EXCLUDED.embedding, updated_at = now()""",
                    origen, doc.origen_id, doc.titulo, doc.claves, doc.contenido, doc.hash, vector)
            if borrados:
                await conn.execute(
                    "DELETE FROM chatbot.documento WHERE origen = $1 AND origen_id = ANY($2)", origen, borrados)

    total = len(cambiados) + len(borrados)
    if total or faltan_embedding:
        log.info("Sincronizado '%s': %d nuevos/modificados, %d borrados, %d embeddings completados",
                 origen, len(cambiados), len(borrados), len(faltan_embedding))
    return total + len(faltan_embedding)
