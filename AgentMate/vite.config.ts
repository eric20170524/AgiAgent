import path from 'path';
import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({ mode }) => {
    const env = loadEnv(mode, '.', '');
    return {
      base: '/agentMate/',
      server: {
        port: 3000,
        host: '0.0.0.0',
        proxy: {
          '/api-agentMate': {
            target: 'http://127.0.0.1:18001',
            changeOrigin: true,
            secure: false,
            ws: true,
            rewrite: (path) => path.replace(/^\/api-agentMate/, '/api-agentMate') // Keeps the prefix as backend expects it
          },
          '/agentMate/api-agentMate': {
            target: 'http://127.0.0.1:18001',
            changeOrigin: true,
            secure: false,
            ws: true,
            rewrite: (path) => path.replace(/^\/agentMate\/api-agentMate/, '/api-agentMate')
          },
          '/live2dModel': {
            target: 'http://127.0.0.1:80',
            changeOrigin: true,
            secure: false
          },
          '/agentMate/live2dModel': {
            target: 'http://127.0.0.1:80',
            changeOrigin: true,
            secure: false,
            rewrite: (path) => path.replace(/^\/agentMate\/live2dModel/, '/live2dModel')
          }
        },
      },
      plugins: [react()],
      resolve: {
        alias: {
          '@': path.resolve(__dirname, './src'),
        }
      }
    };
});
