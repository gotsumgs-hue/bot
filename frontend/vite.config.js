import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

const BOT = 'http://127.0.0.1:8600';
// The bot refuses requests from other origins, so the dev proxy presents its own.
const proxy = { '/api': { target: BOT, changeOrigin: true, headers: { origin: BOT } } };

export default defineConfig({ plugins: [react()], server: { proxy }, build: { outDir: '../web', emptyOutDir: true } });
