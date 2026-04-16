import { PublicKey } from '@solana/web3.js'

export const DEFAULT_RPC_URL = import.meta.env.VITE_SOLANA_RPC_URL || 'https://api.devnet.solana.com'

// Replace this with the deployed program id once you run `anchor deploy`.
export const PROGRAM_ID = new PublicKey(
  import.meta.env.VITE_INFO_HUB_PROGRAM_ID || 'Fg6PaFpoGXkYsidMpWxTWqkT5zqH5qX1uWZgGx6FQx',
)

export const CONTENT_SEED = 'content'
export const POINTS_SEED = 'points'

