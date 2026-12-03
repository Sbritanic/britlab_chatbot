import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Genera un único archivo chatbot-widget.js que se inserta en cualquier sitio.
export default defineConfig({
  plugins: [react()],
  define: { "process.env.NODE_ENV": '"production"' },
  build: {
    lib: { entry: "src/main.tsx", name: "ChatbotWidget", formats: ["iife"], fileName: () => "chatbot-widget.js" },
  },
});
