import {defineConfig} from '@playwright/test';
export default defineConfig({testDir:'./e2e',use:{baseURL:process.env.QUIZ_URL||'http://localhost:8080',headless:true},timeout:60000});
