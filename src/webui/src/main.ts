import { createApp } from 'vue'
import 'miuix-vue/style.css'
import './style.css'
import App from './App.vue'
import { i18n } from './i18n'

async function start() {
  await i18n.init()
  createApp(App).mount('#app')
}
start().catch(error => {
  document.querySelector('#app')!.textContent = `Unable to open OP Unlocker: ${String(error)}`
})
