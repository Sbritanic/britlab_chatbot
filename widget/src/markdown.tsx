import { Fragment, ReactNode } from "react";

/**
 * Markdown mínimo y seguro (negrita, cursiva, listas, enlaces http/https).
 * No usa innerHTML: todo se renderiza como nodos de React, así que no hay riesgo de XSS.
 */
function enLinea(texto: string): ReactNode[] {
  const partes: ReactNode[] = [];
  const patron = /\*\*(.+?)\*\*|_(.+?)_|(https?:\/\/[^\s)]+)/g;
  let ultimo = 0;
  let m: RegExpExecArray | null;
  while ((m = patron.exec(texto))) {
    if (m.index > ultimo) partes.push(texto.slice(ultimo, m.index));
    if (m[1]) partes.push(<strong key={m.index}>{m[1]}</strong>);
    else if (m[2]) partes.push(<em key={m.index}>{m[2]}</em>);
    else if (m[3]) partes.push(<a key={m.index} href={m[3]} target="_blank" rel="noopener noreferrer">{m[3]}</a>);
    ultimo = patron.lastIndex;
  }
  if (ultimo < texto.length) partes.push(texto.slice(ultimo));
  return partes;
}

export function Markdown({ texto }: { texto: string }) {
  const bloques = texto.split(/\n{2,}/);
  return (
    <>
      {bloques.map((bloque, i) => {
        const lineas = bloque.split("\n");
        if (lineas.every((l) => l.startsWith("- "))) {
          return <ul key={i}>{lineas.map((l, j) => <li key={j}>{enLinea(l.slice(2))}</li>)}</ul>;
        }
        return (
          <p key={i}>
            {lineas.map((l, j) => (
              <Fragment key={j}>{j > 0 && <br />}{enLinea(l)}</Fragment>
            ))}
          </p>
        );
      })}
    </>
  );
}
