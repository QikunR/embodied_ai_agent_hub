import { AnchorProvider, Program, type Idl } from '@coral-xyz/anchor'
import { Connection, PublicKey } from '@solana/web3.js'
import idlJson from '../idl/info_hub.json'
import { DEFAULT_RPC_URL, PROGRAM_ID } from './config'

export function makeConnection() {
  return new Connection(DEFAULT_RPC_URL, 'confirmed')
}

export function makeProvider(connection: Connection, wallet: any) {
  return new AnchorProvider(connection, wallet, { commitment: 'confirmed' })
}

export function makeReadonlyProvider(connection: Connection) {
  const readonlyWallet = {
    publicKey: new PublicKey('11111111111111111111111111111111'),
    signTransaction: async () => {
      throw new Error('readonly wallet')
    },
    signAllTransactions: async () => {
      throw new Error('readonly wallet')
    },
  }
  return new AnchorProvider(connection, readonlyWallet as any, { commitment: 'confirmed' })
}

export function makeProgram(provider: AnchorProvider) {
  const idl = idlJson as unknown as Idl & { address?: string }
  ;(idl as any).address = PROGRAM_ID.toBase58()
  return new Program(idl as any, provider as any)
}

