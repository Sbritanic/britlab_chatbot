export type EventoChat =
  | { tipo: "conversacion"; conversacion_id: string }
  | { tipo: "estado"; texto: string }
  | { tipo: "respuesta"; mensaje_id: number; texto: string; resultado: string };

/** POST /chat y lectura del stream SSE (EventSource no admite POST). */
export async function enviarMensaje(
  apiUrl: string,
  mensaje: string,
  conversacionId: string | null,
  alEvento: (e: EventoChat) => void,
): Promise<void> {
  const resp = await fetch(`${apiUrl}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify({ mensaje, conversacion_id: conversacionId }),
  });
  if (resp.status === 429) throw new Error("Enviaste muchos mensajes seguidos. Esperá unos minutos.");
  if (!resp.ok || !resp.body) throw new Error("No se pudo conectar con el asistente.");

  const lector = resp.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await lector.read();
    if (done) break;
    buffer += value.replace(/\r\n/g, "\n");
    let corte: number;
    while ((corte = buffer.indexOf("\n\n")) >= 0) {
      const bloque = buffer.slice(0, corte);
      buffer = buffer.slice(corte + 2);
      let evento = "message";
      let datos = "";
      for (const linea of bloque.split("\n")) {
        if (linea.startsWith("event:")) evento = linea.slice(6).trim();
        else if (linea.startsWith("data:")) datos += linea.slice(5).trim();
      }
      if (datos && ["conversacion", "estado", "respuesta"].includes(evento)) {
        alEvento({ tipo: evento, ...JSON.parse(datos) } as EventoChat);
      }
    }
  }
}

export async function enviarFeedback(apiUrl: string, mensajeId: number, util: boolean): Promise<void> {
  await fetch(`${apiUrl}/feedback`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mensaje_id: mensajeId, util }),
  });
}
