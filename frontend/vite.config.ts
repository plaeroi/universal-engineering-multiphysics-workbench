import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';
export default defineConfig({ plugins: [react()], server: { proxy: { '/api': 'http://127.0.0.1:8766' } }, build: { rollupOptions: { output: { manualChunks: { 'three-engine': ['three', '@react-three/fiber', '@react-three/drei'] } } } }, test: { include: ['src/**/*.test.ts'] } });
