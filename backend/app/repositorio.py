"""Acceso a datos del chatbot. Solo lee las vistas chatbot.v_* y escribe en chatbot.*"""
from dataclasses import dataclass, field
from datetime import date, time

import asyncpg

from .texto import extraer_ayuno_horas, html_a_markdown, normalizar

DIAS = {1: "lunes", 2: "martes", 3: "miércoles", 4: "jueves", 5: "viernes", 6: "sábado", 7: "domingo"}
SERVICIOS = {"atencion": "Atención al público", "extraccion": "Extracciones",
             "entrega_resultados": "Entrega de resultados"}


@dataclass
class Estudio:
    id: int
    nombre: str
    codigo: str
    nemonico: str | None
    alias: list[str]
    muestra: str | None
    indicaciones: str           # Markdown limpio; "" si no hay indicaciones cargadas
    dias_demora: int | None
    relevancia: float = 0.0

    @property
    def ayuno_horas(self) -> int | None:
        return extraer_ayuno_horas(self.indicaciones) if self.indicaciones else None


@dataclass
class Faq:
    id: int
    pregunta: str
    respuesta: str
    categoria: str
    relevancia: float = 0.0


@dataclass
class Sede:
    id: int
    nombre: str
    direccion: str
    localidad: str | None
    telefono: str | None
    whatsapp: str | None
    link_maps: str | None
    accesibilidad: str | None
    horarios: dict[str, list[str]] = field(default_factory=dict)   # servicio -> ["lunes 07:00–11:00", ...]
    dias_especiales: list[str] = field(default_factory=list)


_BUSQUEDA_HIBRIDA = """
WITH tri AS (
    SELECT id, word_similarity($1, claves) AS s
      FROM chatbot.documento
     WHERE origen = $2 AND word_similarity($1, claves) >= $4
),
fts AS (
    SELECT id, ts_rank(tsv, q) AS s
      FROM chatbot.documento, websearch_to_tsquery('chatbot.es', $3) q
     WHERE origen = $2 AND tsv @@ q
),
vec AS (
    SELECT id, 1 - (embedding <=> $5) AS s
      FROM chatbot.documento
     WHERE origen = $2 AND $5::vector IS NOT NULL AND embedding IS NOT NULL
       AND 1 - (embedding <=> $5) >= $6
),
candidatos AS (SELECT id FROM tri UNION SELECT id FROM fts UNION SELECT id FROM vec)
SELECT d.origen_id,
       coalesce(tri.s, 0) * 0.45
     + least(coalesce(fts.s, 0) * 10, 1) * 0.20
     + coalesce(vec.s, 0) * 0.35 AS relevancia
  FROM candidatos c
  JOIN chatbot.documento d ON d.id = c.id
  LEFT JOIN tri ON tri.id = c.id
  LEFT JOIN fts ON fts.id = c.id
  LEFT JOIN vec ON vec.id = c.id
 ORDER BY relevancia DESC
 LIMIT $7
"""


class Repositorio:
    def __init__(self, pool: asyncpg.Pool, *, umbral_trigrama: float, umbral_vector: float, max_resultados: int):
        self.pool = pool
        self.umbral_trigrama = umbral_trigrama
        self.umbral_vector = umbral_vector
        self.max_resultados = max_resultados

    # ------------------------------------------------------------- búsqueda
    async def _buscar(self, origen: str, consulta: str, embedding: list[float] | None) -> list[tuple[int, float]]:
        filas = await self.pool.fetch(
            _BUSQUEDA_HIBRIDA, normalizar(consulta), origen, consulta,
            self.umbral_trigrama, embedding, self.umbral_vector, self.max_resultados,
        )
        return [(f["origen_id"], float(f["relevancia"])) for f in filas]

    async def buscar_estudios(self, consulta: str, embedding: list[float] | None = None) -> list[Estudio]:
        encontrados = await self._buscar("estudio", consulta, embedding)
        estudios = {e.id: e for e in await self.obtener_estudios([i for i, _ in encontrados])}
        resultado = []
        for id_, relevancia in encontrados:
            if id_ in estudios:          # si dejó de estar habilitado, la vista ya no lo devuelve
                estudios[id_].relevancia = round(relevancia, 3)
                resultado.append(estudios[id_])
        return resultado

    async def buscar_faqs(self, consulta: str, embedding: list[float] | None = None) -> list[Faq]:
        encontrados = await self._buscar("faq", consulta, embedding)
        faqs = {f.id: f for f in await self.obtener_faqs([i for i, _ in encontrados])}
        resultado = []
        for id_, relevancia in encontrados:
            if id_ in faqs:
                faqs[id_].relevancia = round(relevancia, 3)
                resultado.append(faqs[id_])
        return resultado

    # ------------------------------------------------------------- lectura
    async def obtener_estudios(self, ids: list[int]) -> list[Estudio]:
        if not ids:
            return []
        filas = await self.pool.fetch("SELECT * FROM chatbot.v_estudio WHERE id = ANY($1)", ids)
        return [fila_a_estudio(f) for f in filas]

    async def obtener_faqs(self, ids: list[int]) -> list[Faq]:
        if not ids:
            return []
        filas = await self.pool.fetch("SELECT * FROM chatbot.v_faq WHERE id = ANY($1)", ids)
        return [fila_a_faq(f) for f in filas]

    async def sedes_y_horarios(self, desde: date) -> list[Sede]:
        """Trae TODAS las excepciones desde 'desde' en adelante, sin tope: son
        pocas filas (feriados/días especiales) y la IA tiene que poder avisar
        de un feriado lejano igual que uno próximo (a diferencia de la web,
        que sí acota lo que publica según "días de anticipación", ver
        sede.dias_anticipacion_publicacion -- eso es sólo para la web)."""
        async with self.pool.acquire() as conn:
            sedes = await conn.fetch("SELECT * FROM chatbot.v_sede ORDER BY nombre")
            horarios = await conn.fetch(
                "SELECT * FROM chatbot.v_sede_horario ORDER BY sede_id, servicio, dia_semana, desde")
            excepciones = await conn.fetch(
                "SELECT * FROM chatbot.v_sede_excepcion WHERE coalesce(fecha_hasta, fecha) >= $1 ORDER BY fecha",
                desde)

        resultado = []
        for s in sedes:
            sede = Sede(id=s["id"], nombre=s["nombre"], direccion=s["direccion"], localidad=s["localidad"],
                        telefono=s["telefono"], whatsapp=s["whatsapp"], link_maps=s["link_maps"],
                        accesibilidad=s["accesibilidad"])
            for h in horarios:
                if h["sede_id"] == s["id"]:
                    franja = f"{DIAS[h['dia_semana']]} {_hora(h['desde'])}–{_hora(h['hasta'])}"
                    sede.horarios.setdefault(SERVICIOS[h["servicio"]], []).append(franja)
            for x in excepciones:
                if x["sede_id"] in (None, s["id"]):
                    # cerrado=False y desde/hasta NULL ("horario habitual"): sólo
                    # leyenda informativa, no cierra ni cambia el horario (ver
                    # chk sede_excepcion_check, relajado en migracion_horarios_ajuste.sql).
                    if x["cerrado"]:
                        detalle = "cerrado"
                    elif x["desde"] is not None:
                        detalle = f"horario especial {_hora(x['desde'])}–{_hora(x['hasta'])}"
                    else:
                        detalle = "horario habitual"
                    motivo = f" ({x['motivo']})" if x["motivo"] else ""
                    periodo = x["fecha"].isoformat()
                    if x["fecha_hasta"] and x["fecha_hasta"] != x["fecha"]:
                        periodo += f" al {x['fecha_hasta'].isoformat()}"
                    sede.dias_especiales.append(f"{periodo}: {detalle}{motivo}")
            resultado.append(sede)
        return resultado

    # ------------------------------------------------------------- escritura
    async def asegurar_conversacion(self, conversacion_id, ip_hash: str, origen: str = "web") -> None:
        await self.pool.execute(
            "INSERT INTO chatbot.conversacion (id, ip_hash, origen) VALUES ($1, $2, $3) ON CONFLICT (id) DO NOTHING",
            conversacion_id, ip_hash, origen)

    async def guardar_mensaje(self, **campos) -> int:
        columnas = list(campos)
        marcadores = ", ".join(f"${i}" for i in range(1, len(columnas) + 1))
        return await self.pool.fetchval(
            f"INSERT INTO chatbot.mensaje ({', '.join(columnas)}) VALUES ({marcadores}) RETURNING id",
            *campos.values())

    async def registrar_sin_respuesta(self, texto: str, motivo: str = "sin_informacion") -> None:
        await self.pool.execute(
            """INSERT INTO chatbot.pregunta_sin_respuesta (texto_normalizado, ejemplo, motivo) VALUES ($1, $2, $3)
               ON CONFLICT (texto_normalizado)
               DO UPDATE SET veces = pregunta_sin_respuesta.veces + 1, ultima_vez = now(),
                             motivo = EXCLUDED.motivo, revisada = false""",
            normalizar(texto)[:500], texto[:1000], motivo)

    async def guardar_feedback(self, mensaje_id: int, util: bool, comentario: str | None) -> bool:
        resultado = await self.pool.execute(
            """INSERT INTO chatbot.feedback (mensaje_id, util, comentario)
               SELECT id, $2, $3 FROM chatbot.mensaje WHERE id = $1
               ON CONFLICT (mensaje_id) DO UPDATE SET util = $2, comentario = $3, created_at = now()""",
            mensaje_id, util, comentario)
        return resultado.endswith("1")


def _hora(t: time) -> str:
    return t.strftime("%H:%M")


def fila_a_estudio(f) -> Estudio:
    return Estudio(id=f["id"], nombre=f["nombre"], codigo=f["codigo"], nemonico=f["nemonico"],
                   alias=list(f["alias"] or []), muestra=f["muestra"],
                   indicaciones=html_a_markdown(f["indicaciones_html"]), dias_demora=f["dias_demora"])


def fila_a_faq(f) -> Faq:
    return Faq(id=f["id"], pregunta=f["pregunta"], respuesta=html_a_markdown(f["respuesta_html"]),
               categoria=f["categoria"])
