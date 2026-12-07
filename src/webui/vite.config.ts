import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
export default defineConfig({
  base: './', plugins: [vue()],
  build: {
    target: 'chrome120', cssTarget: 'chrome120', cssCodeSplit: false,
    minify: 'oxc', cssMinify: 'lightningcss', sourcemap: false,
  },
})
