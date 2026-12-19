import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import path from 'path'
import fs from 'fs'

function copyAlphaTabFonts() {
  return {
    name: 'copy-alphatab-fonts',
    closeBundle() {
      const srcDir = path.resolve(__dirname, 'node_modules/@coderline/alphatab/dist/font')
      const dstDir = path.resolve(__dirname, '../dist/AI扒谱工作室/app/web_dist/font')
      if (fs.existsSync(srcDir)) {
        fs.mkdirSync(dstDir, { recursive: true })
        for (const f of fs.readdirSync(srcDir)) {
          fs.copyFileSync(path.join(srcDir, f), path.join(dstDir, f))
        }
      }
    }
  }
}

export default defineConfig({
  plugins: [react(), copyAlphaTabFonts()],
  base: '/',
  build: {
    outDir: '../dist/AI扒谱工作室/app/web_dist',
    emptyOutDir: true,
    sourcemap: false,
  },
  server: {
    port: 5173,
    proxy: {
      '/api': 'http://127.0.0.1:18765',
    },
  },
})
