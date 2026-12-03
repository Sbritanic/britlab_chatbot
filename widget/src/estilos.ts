export const estilos = `
:host {
  --color: #0b5cab; --color-texto: #ffffff; --fondo: #ffffff; --texto: #1f2933;
  --burbuja-bot: #f1f4f8; --borde: #d9dee5; --suave: #5f6b7a;
  all: initial; font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
}
@media (prefers-color-scheme: dark) {
  :host { --fondo: #1b1f24; --texto: #e6e9ed; --burbuja-bot: #2a3038; --borde: #3a414b; --suave: #a3adb9; }
}
* { box-sizing: border-box; }
.lanzador, .panel { position: fixed; right: 20px; bottom: 20px; z-index: 2147483000; }
.lanzador {
  width: 60px; height: 60px; border-radius: 50%; border: 0; cursor: pointer;
  background: var(--color); color: var(--color-texto); box-shadow: 0 6px 20px rgba(0,0,0,.25);
  display: grid; place-items: center;
}
.panel {
  width: min(380px, calc(100vw - 32px)); height: min(600px, calc(100vh - 40px));
  display: flex; flex-direction: column; background: var(--fondo); color: var(--texto);
  border-radius: 14px; box-shadow: 0 12px 40px rgba(0,0,0,.3); overflow: hidden; font-size: 14px;
}
@media (max-width: 480px) { .panel { right: 16px; bottom: 16px; } }
header {
  display: flex; justify-content: space-between; align-items: center; gap: 8px;
  padding: 12px 14px; background: var(--color); color: var(--color-texto);
}
header div { display: flex; flex-direction: column; }
header small { opacity: .85; font-size: 11px; margin-top: 2px; }
.cerrar { background: none; border: 0; color: inherit; font-size: 24px; cursor: pointer; line-height: 1; }
.mensajes { flex: 1; overflow-y: auto; padding: 14px; display: flex; flex-direction: column; gap: 10px; }
.burbuja { max-width: 88%; padding: 9px 12px; border-radius: 12px; line-height: 1.45; word-wrap: break-word; }
.burbuja p { margin: 0 0 8px; } .burbuja p:last-child { margin-bottom: 0; }
.burbuja ul { margin: 4px 0 8px; padding-left: 18px; }
.burbuja a { color: inherit; }
.burbuja.usuario { align-self: flex-end; background: var(--color); color: var(--color-texto); border-bottom-right-radius: 4px; }
.burbuja.bot { align-self: flex-start; background: var(--burbuja-bot); border-bottom-left-radius: 4px; }
.burbuja.estado { color: var(--suave); font-style: italic; }
.feedback { display: flex; gap: 4px; margin-top: 6px; }
.feedback button {
  background: none; border: 1px solid var(--borde); border-radius: 8px; cursor: pointer;
  padding: 2px 6px; font-size: 13px; opacity: .8;
}
.feedback button[aria-pressed="true"] { opacity: 1; border-color: var(--color); }
.feedback button:disabled { cursor: default; }
form { display: flex; gap: 8px; padding: 10px; border-top: 1px solid var(--borde); }
input {
  flex: 1; padding: 10px 12px; border: 1px solid var(--borde); border-radius: 10px;
  background: var(--fondo); color: var(--texto); font: inherit;
}
form button {
  padding: 0 14px; border: 0; border-radius: 10px; background: var(--color);
  color: var(--color-texto); font: inherit; cursor: pointer;
}
form button:disabled { opacity: .5; cursor: default; }
`;
