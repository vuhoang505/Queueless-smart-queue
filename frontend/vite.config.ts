import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath, URL } from "node:url";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  return {
    plugins: [react()],
    resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
    server: {
      host: "127.0.0.1",
      port: 5173,
      proxy: {
        "/api": { target: env.VITE_DEV_PROXY_TARGET || "http://127.0.0.1:8000" },
        "/ws": { target: env.VITE_DEV_WS_PROXY_TARGET || "ws://127.0.0.1:8000", ws: true },
      },
    },
    build: { sourcemap: false },
  };
});
