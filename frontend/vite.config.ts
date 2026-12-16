import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Geliştirme: npm run dev  -> http://localhost:5173  (API adresi: VITE_API_URL, varsayılan http://localhost:8000)
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, host: true },
});
