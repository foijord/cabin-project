import { defineConfig } from "vite";

// GitHub Pages project site: https://<user>.github.io/cabin-project/
export default defineConfig({
  base: "/cabin-project/",
  build: {
    chunkSizeWarningLimit: 800,
    rollupOptions: { input: ["index.html", "cabin.html"] }, // the terrain, and the new cabin to walk around in
  },
});
