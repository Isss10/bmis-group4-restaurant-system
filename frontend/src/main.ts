import { createApp } from 'vue'
import {
  ElAlert,
  ElButton,
  ElCard,
  ElCol,
  ElDatePicker,
  ElRow,
} from 'element-plus'
import 'element-plus/dist/index.css'
import './style.css'
import App from './App.vue'

const app = createApp(App)
app.component('ElAlert', ElAlert)
app.component('ElButton', ElButton)
app.component('ElCard', ElCard)
app.component('ElCol', ElCol)
app.component('ElDatePicker', ElDatePicker)
app.component('ElRow', ElRow)
app.mount('#app')
