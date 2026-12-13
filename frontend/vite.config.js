import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';
const target=process.env.API_TARGET || 'http://localhost:8000';
export default defineConfig({plugins:[react()],server:{proxy:{'/api':target,'/uploads':target,'/ws':{target,ws:true}}}});
