import { PublicKey } from '@solana/web3.js'
import { CONTENT_SEED, POINTS_SEED, PROGRAM_ID } from './config'

const enc = new TextEncoder()

export function contentRecordPda(contentHashBytes: number[] | Uint8Array): PublicKey {
  const hash = contentHashBytes instanceof Uint8Array ? contentHashBytes : Uint8Array.from(contentHashBytes)
  const [pda] = PublicKey.findProgramAddressSync([enc.encode(CONTENT_SEED), hash], PROGRAM_ID)
  return pda
}

export function pointsPda(owner: PublicKey): PublicKey {
  const [pda] = PublicKey.findProgramAddressSync([enc.encode(POINTS_SEED), owner.toBuffer()], PROGRAM_ID)
  return pda
}

