// https://nuxt.com/docs/api/configuration/nuxt-config
export default defineNuxtConfig({
  compatibilityDate: '2025-07-15',
  devtools: { enabled: true },
  // Auth is a cookie session against the separate API origin and nothing needs SEO yet.
  ssr: false,
  modules: ['@nuxt/ui'],
  css: ['~/assets/css/main.css'],
  // Light by default; users can switch to dark with the colour-mode button.
  colorMode: { preference: 'light', fallback: 'light' },
  runtimeConfig: {
    public: {
      apiBase: 'http://localhost:8000',
    },
  },
  app: {
    head: { title: 'Deal Marketplace' },
  },
})
