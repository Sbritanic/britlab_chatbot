import { FormEvent, useEffect, useRef, useState } from "react";
import { enviarFeedback, enviarMensaje } from "./api";
import { Markdown } from "./markdown";

type Mensaje = { rol: "usuario" | "bot"; texto: string; id?: number; feedback?: boolean };

const BIENVENIDA =
  "¡Hola! Te puedo ayudar con la **preparación de estudios**, **preguntas frecuentes**, **sedes y horarios**.";
const CLAVE_SESION = "britlab-chatbot-conversacion";

function leerSesion(): string | null {
  try { return sessionStorage.getItem(CLAVE_SESION); } catch { return null; }
}
function guardarSesion(id: string) {
  try { sessionStorage.setItem(CLAVE_SESION, id); } catch { /* modo privado */ }
}

export function App({ apiUrl, titulo }: { apiUrl: string; titulo: string }) {
  const [abierto, setAbierto] = useState(false);
  const [mensajes, setMensajes] = useState<Mensaje[]>([{ rol: "bot", texto: BIENVENIDA }]);
  const [entrada, setEntrada] = useState("");
  const [estado, setEstado] = useState<string | null>(null);
  const conversacion = useRef<string | null>(leerSesion());
  const fin = useRef<HTMLDivElement>(null);

  useEffect(() => fin.current?.scrollIntoView({ behavior: "smooth" }), [mensajes, estado]);

  async function enviar(e: FormEvent) {
    e.preventDefault();
    const texto = entrada.trim();
    if (!texto || estado) return;
    setEntrada("");
    setMensajes((m) => [...m, { rol: "usuario", texto }]);
    setEstado("Escribiendo…");
    try {
      await enviarMensaje(apiUrl, texto, conversacion.current, (ev) => {
        if (ev.tipo === "conversacion") {
          conversacion.current = ev.conversacion_id;
          guardarSesion(ev.conversacion_id);
        } else if (ev.tipo === "estado") {
          setEstado(ev.texto);
        } else if (ev.tipo === "respuesta") {
          setMensajes((m) => [...m, { rol: "bot", texto: ev.texto, id: ev.mensaje_id }]);
        }
      });
    } catch (err) {
      setMensajes((m) => [...m, { rol: "bot", texto: (err as Error).message }]);
    } finally {
      setEstado(null);
    }
  }

  async function calificar(indice: number, util: boolean) {
    const msj = mensajes[indice];
    if (!msj.id || msj.feedback !== undefined) return;
    setMensajes((m) => m.map((x, i) => (i === indice ? { ...x, feedback: util } : x)));
    await enviarFeedback(apiUrl, msj.id, util).catch(() => undefined);
  }

  if (!abierto) {
    return (
      <button className="lanzador" onClick={() => setAbierto(true)} aria-label="Abrir asistente virtual">
        <svg viewBox="0 0 24 24" width="28" height="28" aria-hidden="true">
          <path fill="currentColor" d="M4 4h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H8l-4 4V6a2 2 0 0 1 2-2Z" />
        </svg>
      </button>
    );
  }

  return (
    <section className="panel" role="dialog" aria-label={titulo}>
      <header>
        <div>
          <strong>{titulo}</strong>
          <small>Asistente automático · No ingreses datos personales</small>
        </div>
        <button className="cerrar" onClick={() => setAbierto(false)} aria-label="Cerrar">×</button>
      </header>

      <div className="mensajes" aria-live="polite">
        {mensajes.map((m, i) => (
          <div key={i} className={`burbuja ${m.rol}`}>
            <Markdown texto={m.texto} />
            {m.rol === "bot" && m.id && (
              <div className="feedback">
                <button aria-label="Me sirvió" aria-pressed={m.feedback === true}
                        disabled={m.feedback !== undefined} onClick={() => calificar(i, true)}>👍</button>
                <button aria-label="No me sirvió" aria-pressed={m.feedback === false}
                        disabled={m.feedback !== undefined} onClick={() => calificar(i, false)}>👎</button>
              </div>
            )}
          </div>
        ))}
        {estado && <div className="burbuja bot estado">{estado}</div>}
        <div ref={fin} />
      </div>

      <form onSubmit={enviar}>
        <input value={entrada} onChange={(e) => setEntrada(e.target.value)} maxLength={600}
               placeholder="Escribí tu consulta…" aria-label="Mensaje" disabled={!!estado} />
        <button type="submit" disabled={!entrada.trim() || !!estado}>Enviar</button>
      </form>
    </section>
  );
}
