import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Use relative base './' so GitHub Pages works on any repository name out-of-the-box!
export default defineConfig({
  base: './',
  plugins: [react()],
});
