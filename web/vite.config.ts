import { alphaTab } from "@coderline/alphatab-vite";
import vue from "@vitejs/plugin-vue";
import { defineConfig } from "vitest/config";

// The server adds the API; during development Vite forwards to it.
export default defineConfig({
    plugins: [vue(), alphaTab()],
    server: {
        host: "127.0.0.1",
        port: 4311,
        strictPort: true,
        proxy: { "/api": "http://127.0.0.1:4310" },
    },
    build: { target: "es2022", chunkSizeWarningLimit: 2500 },
    test: { environment: "happy-dom", include: ["src/**/*.test.ts"] },
});
