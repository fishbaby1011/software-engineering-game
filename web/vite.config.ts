import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  server: {
    // The reverse proxy connects through the host's LAN address.
    host: '0.0.0.0',
    port: 5173,
    strictPort: true,
    allowedHosts: [
      'game.fishbaby1011.net'
    ],
  },
});
