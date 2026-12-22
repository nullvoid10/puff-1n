import {defineConfig} from 'vite';
export default defineConfig({base:'./',server:{port:5190,strictPort:true,watch:{ignored:['**/raw/**','**/shots/**','**/reference/**','**/tools/**','**/docs/**']}},build:{target:'esnext',chunkSizeWarningLimit:4000}});
