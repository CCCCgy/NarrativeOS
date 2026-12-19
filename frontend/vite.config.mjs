import {defineConfig} from "vite";
import vue from "@vitejs/plugin-vue";
export default defineConfig({plugins:[vue()],publicDir:false,envPrefix:"PUBLIC_UNUSED_",build:{emptyOutDir:false}});
