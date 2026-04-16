declare module '@solana/wallet-adapter-vue' {
  export const initWallet: (args: any) => void
  export const provideWallet: (args: any) => void
  export const useWallet: () => any
}

