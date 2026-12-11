import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import en from 'element-plus/es/locale/lang/en'
import 'element-plus/dist/index.css'
import './style.css'
import App from './App.vue'

createApp(App).use(createPinia()).use(ElementPlus, { locale: en }).mount('#app')
