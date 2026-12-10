import react from "@vitejs/plugin-react";
import { VitePWA } from "vite-plugin-pwa";
import { defineConfig } from "vitest/config";

// Static pages that Meta and TikTok must be able to read without logging in.
const LEGAL_PAGES = ["confidentialite", "conditions", "suppression-donnees"];

export default defineConfig({
  build: {
    rolldownOptions: {
      input: ["index.html", ...LEGAL_PAGES.map((page) => `${page}.html`)],
    },
  },
  plugins: [
    react(),
    VitePWA({
      registerType: "autoUpdate",
      manifest: {
        name: "FANGNI AI",
        short_name: "FANGNI AI",
        lang: "fr",
        theme_color: "#17140f",
        background_color: "#17140f",
        icons: [
          { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
          { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png" },
          {
            src: "/icons/icon-512.png",
            sizes: "512x512",
            type: "image/png",
            purpose: "maskable",
          },
        ],
      },
      workbox: {
        globPatterns: ["**/*.{js,css,html,png,woff2}"],
        navigateFallbackDenylist: [
          /^\/api\//,
          /^\/webhooks\//,
          ...LEGAL_PAGES.map((page) => new RegExp(`^/${page}`)),
        ],
      },
    }),
  ],
  server: {
    proxy: {
      "/api": "http://localhost:8000",
      "/webhooks": "http://localhost:8000",
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
  },
});
