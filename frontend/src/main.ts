import { createApp } from 'vue'
import { initWallet } from '@solana/wallet-adapter-vue'
import { PhantomWalletAdapter } from '@solana/wallet-adapter-phantom'

import './style.css'
import App from './App.vue'

initWallet({
  wallets: [new PhantomWalletAdapter()],
  autoConnect: false,
})

createApp(App).mount('#app')
