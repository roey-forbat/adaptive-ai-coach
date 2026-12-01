/// <reference types="vitest/config" />
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { VitePWA } from 'vite-plugin-pwa'

const NIGHT = '#0B1020' // DESIGN.md colors.night

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    VitePWA({
      registerType: 'autoUpdate',
      includeAssets: ['icon.svg'],
      manifest: {
        name: 'Adaptive Coach',
        short_name: 'Coach',
        description: 'Your running and strength coach: today, the plan, progress.',
        lang: 'en',
        start_url: '/',
        scope: '/',
        display: 'standalone',
        orientation: 'portrait',
        background_color: NIGHT,
        theme_color: NIGHT,
        icons: [
          { src: 'icon-192.png', sizes: '192x192', type: 'image/png' },
          { src: 'icon-512.png', sizes: '512x512', type: 'image/png' },
          { src: 'icon-maskable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
        ],
      },
      workbox: {
        globPatterns: ['**/*.{js,css,html,svg,png,woff2}'],
        // Only Latin glyphs are rendered; skip the other font subsets.
        globIgnores: ['**/*-{latin-ext,vietnamese}-*.woff2'],
        navigateFallbackDenylist: [/^\/api\//],
        // Phone notifications (v2-4): the push and notification-tap handlers (public/push-sw.js).
        importScripts: ['push-sw.js'],
      },
    }),
  ],
  server: {
    // `npm run dev`: the API runs separately (python -m coach.api) and is proxied here.
    proxy: { '/api': { target: 'http://127.0.0.1:8600', changeOrigin: false } },
  },
  test: {
    environment: 'node',
    env: { TZ: 'Asia/Jerusalem' },
    include: ['src/**/*.test.ts'],
  },
})
