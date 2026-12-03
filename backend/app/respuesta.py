"""Armado de la respuesta final y mensajes fijos.

La preparación de cada estudio se copia TEXTUAL de la base: el LLM escribe la
introducción pero nunca reformula indicaciones médicas.
"""
from dataclasses import dataclass, field

from .agente import RespuestaAgente
from .repositorio import Estudio, Repositorio

DISCLAIMER = ("_Información orientativa. Ante cualquier duda, seguí las indicaciones de tu médico "
              "o comunicate con el laboratorio._")


@dataclass
class Mensajes:
    telefono: str
    whatsapp: str = ""

    @property
    def contacto(self) -> str:
        extra = f" o por WhatsApp al {self.whatsapp}" if self.whatsapp else ""
        return f"al {self.telefono}{extra}"

    @property
    def sin_informacion(self) -> str:
        return ("No tengo esa información cargada. Para consultarlo, comunicate con el laboratorio "
                f"{self.contacto}.")

    @property
    def fuera_de_alcance(self) -> str:
        return ("Solo puedo ayudarte con información sobre los estudios que realizamos y su preparación, "
                "preguntas frecuentes, sedes y horarios. Para otras consultas, comunicate con el laboratorio "
                f"{self.contacto}.")

    @property
    def bloqueada(self) -> str:
        return ("No puedo procesar ese mensaje. Puedo ayudarte con estudios y su preparación, "
                "preguntas frecuentes, sedes y horarios.")

    @property
    def error(self) -> str:
        return ("Tuve un problema para responder en este momento. Probá de nuevo en unos minutos o "
                f"comunicate con el laboratorio {self.contacto}.")

    @property
    def urgencia_medica(self) -> str:
        return ("Si estás ante una urgencia, **llamá al 107 (SAME)** o acudí a la guardia más cercana. "
                "Este asistente no puede atender emergencias.")

    @property
    def urgencia_salud_mental(self) -> str:
        return ("Si estás pasando por un momento difícil, no estás solo/a. Podés comunicarte las 24 h con el "
                "**Centro de Asistencia al Suicida: 135** (CABA y GBA) o **0800-345-1435** (todo el país). "
                "Ante una emergencia, llamá al **107** o al **911**.")

    def demasiado_largo(self, maximo: int) -> str:
        return f"El mensaje es muy largo. Escribí tu consulta en menos de {maximo} caracteres."


@dataclass
class RespuestaFinal:
    texto: str
    resultado: str
    intencion: str | None
    fuentes: list[dict] = field(default_factory=list)


async def componer(salida: RespuestaAgente, repo: Repositorio, mensajes: Mensajes) -> RespuestaFinal:
    if salida.intencion == "fuera_de_alcance":
        return RespuestaFinal(mensajes.fuera_de_alcance, "fuera_de_alcance", salida.intencion)

    usa_datos = bool(salida.estudio_ids or salida.faq_ids or salida.usa_sedes)
    # Si citó estudios válidos (ya verificados por el validador), se responde con ellos aunque
    # el modelo haya marcado sin_informacion: el bloque del estudio avisa si faltan indicaciones.
    sin_info = salida.sin_informacion and not salida.estudio_ids
    if salida.intencion != "saludo" and (sin_info or not (usa_datos or salida.pide_aclaracion)):
        return RespuestaFinal(mensajes.sin_informacion, "sin_informacion", salida.intencion)

    partes = [salida.texto.strip()]
    fuentes: list[dict] = [{"tipo": "faq", "id": i} for i in salida.faq_ids]
    if salida.usa_sedes:
        fuentes.append({"tipo": "sedes"})

    estudios = await repo.obtener_estudios(list(dict.fromkeys(salida.estudio_ids)))
    fuentes += [{"tipo": "estudio", "id": e.id, "codigo": e.codigo} for e in estudios]

    if not salida.pide_aclaracion:
        if len(estudios) >= 2 and salida.mismo_dia == "si":
            partes.append(preparacion_combinada(estudios, mensajes))
        elif len(estudios) >= 2 and salida.mismo_dia == "no":
            partes.append("Como te los hacés en días distintos, cada día seguí la preparación de ese estudio:")
        for estudio in estudios:
            bloque = [f"**{estudio.nombre}**"]
            if estudio.indicaciones:
                bloque.append(estudio.indicaciones)
            else:
                bloque.append("No tenemos indicaciones de preparación cargadas para este estudio. "
                              f"Antes de concurrir, consultá {mensajes.contacto}.")
            if estudio.muestra:
                bloque.append(f"Muestra: {estudio.muestra}.")
            if estudio.dias_demora:
                bloque.append(f"Demora estimada de resultados: {estudio.dias_demora} "
                              f"{'día' if estudio.dias_demora == 1 else 'días'}.")
            partes.append("\n\n".join(bloque))
        if salida.estudio_ids:
            partes.append(DISCLAIMER)

    return RespuestaFinal("\n\n".join(p for p in partes if p), "respondida", salida.intencion, fuentes)


def _horas(h: int) -> str:
    return f"{h} hora" if h == 1 else f"{h} horas"


def preparacion_combinada(estudios: list[Estudio], mensajes: Mensajes) -> str:
    """Regla fija (no la decide el LLM): si se hacen juntos, rige el ayuno más largo."""
    titulo = "**Si te hacés los estudios juntos**"
    sin_datos = [e.nombre for e in estudios if not e.indicaciones]
    if sin_datos:
        return (f"{titulo}\n\nNo podemos calcular el ayuno combinado porque no tenemos indicaciones cargadas "
                f"para: {', '.join(sin_datos)}. Antes de concurrir, consultá {mensajes.contacto}.")

    con_ayuno = [(e, e.ayuno_horas) for e in estudios if e.ayuno_horas]
    if not con_ayuno:
        texto = "Ninguno de estos estudios indica ayuno."
    else:
        maximo = max(h for _, h in con_ayuno)
        detalle = "; ".join(f"{e.nombre}: {_horas(h)}" for e, h in con_ayuno)
        texto = (f"Tenés que hacer **{_horas(maximo)} de ayuno**. Es el ayuno más largo entre tus estudios "
                 f"({detalle}), y cumpliéndolo cubrís también los que piden menos horas.")
        sin_mencion = [e.nombre for e in estudios if e.ayuno_horas is None]
        if sin_mencion:
            texto += f" Las indicaciones de {', '.join(sin_mencion)} no mencionan ayuno."
    return f"{titulo}\n\n{texto} Además, cumplí todas las indicaciones de cada estudio:"
