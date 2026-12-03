import { createRoot, Root } from "react-dom/client";
import { App } from "./App";
import { estilos } from "./estilos";

/**
 * Web Component: <britlab-chatbot api-url="https://.../api"></britlab-chatbot>
 * Usa Shadow DOM para que los estilos del sitio no afecten al chat (ni al revés).
 */
class BritlabChatbot extends HTMLElement {
  private root?: Root;

  connectedCallback() {
    const shadow = this.attachShadow({ mode: "open" });
    const style = document.createElement("style");
    style.textContent = estilos;
    const contenedor = document.createElement("div");
    shadow.append(style, contenedor);
    this.root = createRoot(contenedor);
    this.root.render(
      <App
        apiUrl={this.getAttribute("api-url") ?? "/api"}
        titulo={this.getAttribute("titulo") ?? "Asistente BritLab"}
      />,
    );
  }

  disconnectedCallback() {
    this.root?.unmount();
  }
}

if (!customElements.get("britlab-chatbot")) {
  customElements.define("britlab-chatbot", BritlabChatbot);
}
