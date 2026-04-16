<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useWallet } from '@solana/wallet-adapter-vue'
import { PhantomWalletName } from '@solana/wallet-adapter-phantom'
import { PublicKey, SystemProgram, Transaction } from '@solana/web3.js'

import { makeConnection, makeProgram, makeProvider, makeReadonlyProvider } from './solana/program'
import { contentRecordPda, pointsPda } from './solana/pdas'

type ContentRow = {
  id: number
  content_type: 'public' | 'implicit'
  title: string
  uri: string
  body: string
  author_pubkey: string
  content_hash_hex: string
  submit_tx_sig: string | null
  status: 'pending' | 'approved' | 'rejected'
  created_at: string
  decided_at: string | null
  auditor_pubkey: string | null
  review_tx_sig: string | null
}

type OnChainRecord = {
  status: 'pending' | 'approved' | 'rejected'
  auditor: string
  decided_at: number
}

const API_BASE = import.meta.env.VITE_API_BASE || 'http://127.0.0.1:8000'

const wallet = useWallet()
const connection = makeConnection()

const connectedPubkey = computed(() => wallet.publicKey.value?.toBase58() || '')
const isConnected = computed(() => wallet.connected.value && !!wallet.publicKey.value)

const loading = ref(false)
const errorMsg = ref<string | null>(null)
const feed = ref<ContentRow[]>([])
const onChainByHash = ref<Record<string, OnChainRecord>>({})

const submitType = ref<'public' | 'implicit'>('implicit')
const submitTitle = ref('')
const submitUri = ref('')
const submitBody = ref('')

const authorPoints = ref<string>('—')
const auditorPoints = ref<string>('—')

function setError(e: unknown) {
  const msg = e instanceof Error ? e.message : String(e)
  errorMsg.value = msg
}

async function refreshFeed() {
  const res = await fetch(`${API_BASE}/contents`)
  feed.value = (await res.json()) as ContentRow[]
  await refreshOnChainForFeed()
}

async function connectPhantom() {
  errorMsg.value = null
  await wallet.select(PhantomWalletName)
  await wallet.connect()
  await refreshPoints()
  await refreshOnChainForFeed()
}

async function disconnect() {
  errorMsg.value = null
  await wallet.disconnect()
  authorPoints.value = '—'
  auditorPoints.value = '—'
}

function mapStatus(s: number): 'pending' | 'approved' | 'rejected' {
  if (s === 1) return 'approved'
  if (s === 2) return 'rejected'
  return 'pending'
}

async function refreshOnChainForFeed() {
  try {
    const provider = wallet.publicKey.value ? makeProvider(connection, wallet as any) : makeReadonlyProvider(connection)
    const program = makeProgram(provider)

    const entries = feed.value.slice(0, 30) // keep demo fast
    const updates: Record<string, OnChainRecord> = { ...onChainByHash.value }

    await Promise.all(
      entries.map(async (row) => {
        try {
          const contentHashBytes = hexToBytes(row.content_hash_hex)
          const pda = contentRecordPda(contentHashBytes)
          const acc = await (program as any).account.contentRecord.fetchNullable(pda)
          if (!acc) return
          updates[row.content_hash_hex] = {
            status: mapStatus((acc as any).status),
            auditor: (acc as any).auditor?.toBase58?.() ? (acc as any).auditor.toBase58() : String((acc as any).auditor),
            decided_at: Number((acc as any).decidedAt ?? 0),
          }
        } catch {
          // ignore per-row failure; chain may not have it yet
        }
      }),
    )

    onChainByHash.value = updates
  } catch {
    // ignore; chain might be unavailable before deploy
  }
}

function hexToBytes(hex: string): number[] {
  const clean = hex.startsWith('0x') ? hex.slice(2) : hex
  const out: number[] = []
  for (let i = 0; i < clean.length; i += 2) out.push(parseInt(clean.slice(i, i + 2), 16))
  return out
}

async function submitContent() {
  if (!wallet.publicKey.value) throw new Error('wallet not connected')
  loading.value = true
  errorMsg.value = null
  try {
    const createRes = await fetch(`${API_BASE}/contents`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        content_type: submitType.value,
        title: submitTitle.value,
        uri: submitUri.value,
        body: submitBody.value,
        author_pubkey: wallet.publicKey.value.toBase58(),
      }),
    })
    if (!createRes.ok) throw new Error(await createRes.text())
    const created = (await createRes.json()) as {
      id: number
      content_hash_hex: string
      content_hash_bytes: number[]
    }

    const provider = makeProvider(connection, wallet as any)
    const program = makeProgram(provider)

    const contentHashBytes = created.content_hash_bytes
    const recordPda = contentRecordPda(contentHashBytes)

    const ix = await program.methods
      .submitContent(contentHashBytes, submitType.value === 'public' ? 0 : 1, submitUri.value)
      .accounts({
        author: wallet.publicKey.value,
        contentRecord: recordPda,
        systemProgram: SystemProgram.programId,
      })
      .instruction()

    const tx = new Transaction().add(ix)
    tx.feePayer = wallet.publicKey.value
    const { blockhash } = await connection.getLatestBlockhash('confirmed')
    tx.recentBlockhash = blockhash

    const signed = await wallet.signTransaction(tx)
    const sig = await connection.sendRawTransaction(signed.serialize(), { skipPreflight: false })
    await connection.confirmTransaction(sig, 'confirmed')

    await fetch(`${API_BASE}/contents/${created.id}/submit-tx`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ tx_sig: sig }),
    })

    submitTitle.value = ''
    submitUri.value = ''
    submitBody.value = ''

    await refreshFeed()
  } catch (e) {
    setError(e)
  } finally {
    loading.value = false
  }
}

async function review(row: ContentRow, approve: boolean) {
  if (!wallet.publicKey.value) throw new Error('wallet not connected')
  loading.value = true
  errorMsg.value = null
  try {
    const provider = makeProvider(connection, wallet as any)
    const program = makeProgram(provider)

    const contentHashBytes = hexToBytes(row.content_hash_hex)
    const recordPda = contentRecordPda(contentHashBytes)
    const author = new PublicKey(row.author_pubkey)

    const ix = await program.methods
      .reviewContent(approve)
      .accounts({
        auditor: wallet.publicKey.value,
        contentRecord: recordPda,
        authorPoints: pointsPda(author),
        auditorPoints: pointsPda(wallet.publicKey.value),
        systemProgram: SystemProgram.programId,
      })
      .instruction()

    const tx = new Transaction().add(ix)
    tx.feePayer = wallet.publicKey.value
    const { blockhash } = await connection.getLatestBlockhash('confirmed')
    tx.recentBlockhash = blockhash

    const signed = await wallet.signTransaction(tx)
    const sig = await connection.sendRawTransaction(signed.serialize(), { skipPreflight: false })
    await connection.confirmTransaction(sig, 'confirmed')

    await fetch(`${API_BASE}/contents/${row.id}/review`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        approve,
        auditor_pubkey: wallet.publicKey.value.toBase58(),
        review_tx_sig: sig,
      }),
    })

    await refreshFeed()
    await refreshPoints()
  } catch (e) {
    setError(e)
  } finally {
    loading.value = false
  }
}

async function refreshPoints() {
  if (!wallet.publicKey.value) return
  try {
    const provider = makeProvider(connection, wallet as any)
    const program = makeProgram(provider)

    const acc = await (program as any).account.pointsAccount.fetchNullable(pointsPda(wallet.publicKey.value))
    const p = acc ? String((acc as any).points) : '0'
    auditorPoints.value = p
    authorPoints.value = p
  } catch {
    auditorPoints.value = '—'
    authorPoints.value = '—'
  }
}

onMounted(async () => {
  await refreshFeed()
})
</script>

<template>
  <div class="container">
    <header class="header">
      <div>
        <div class="title">InfoHub Demo</div>
        <div class="subtitle">Content provenance + points ledger on Solana</div>
      </div>
      <div class="wallet">
        <button v-if="!isConnected" class="btn" @click="connectPhantom">Connect Phantom</button>
        <div v-else class="walletConnected">
          <div class="addr">{{ connectedPubkey.slice(0, 4) }}...{{ connectedPubkey.slice(-4) }}</div>
          <button class="btn secondary" @click="disconnect">Disconnect</button>
        </div>
      </div>
    </header>

    <div v-if="errorMsg" class="error">{{ errorMsg }}</div>

    <main class="grid">
      <section class="card">
        <div class="cardTitle">Submit</div>
        <div class="form">
          <label>
            <span>Type</span>
            <select v-model="submitType">
              <option value="implicit">implicit (hidden knowledge)</option>
              <option value="public">public (link aggregation)</option>
            </select>
          </label>
          <label>
            <span>Title</span>
            <input v-model="submitTitle" placeholder="e.g. humanoid grasping trick..." />
          </label>
          <label>
            <span>URI (short)</span>
            <input v-model="submitUri" placeholder="https://..." />
          </label>
          <label>
            <span>Body</span>
            <textarea v-model="submitBody" rows="5" placeholder="short content for demo"></textarea>
          </label>
          <button class="btn" :disabled="loading || !isConnected" @click="submitContent">Submit on-chain</button>
        </div>
      </section>

      <section class="card">
        <div class="cardTitle">Review (auditor)</div>
        <div class="hint">Any wallet can act as auditor in this demo.</div>
        <div class="list">
          <div v-for="row in feed.filter((x) => x.status === 'pending')" :key="row.id" class="item">
            <div class="itemTop">
              <div class="itemTitle">{{ row.title }}</div>
              <div class="badge">pending</div>
            </div>
            <div class="itemMeta">
              hash {{ row.content_hash_hex.slice(0, 8) }}… — {{ row.content_type }}
            </div>
            <div class="actions">
              <button class="btn" :disabled="loading || !isConnected" @click="review(row, true)">Approve</button>
              <button class="btn danger" :disabled="loading || !isConnected" @click="review(row, false)">Reject</button>
            </div>
          </div>
          <div v-if="feed.filter((x) => x.status === 'pending').length === 0" class="empty">No pending items.</div>
        </div>
      </section>
    </main>

    <section class="card">
      <div class="cardTitle">Feed</div>
      <div class="list">
        <div v-for="row in feed" :key="row.id" class="item">
          <div class="itemTop">
            <div class="itemTitle">{{ row.title }}</div>
            <div class="badge" :class="(onChainByHash[row.content_hash_hex]?.status || row.status)">
              {{ onChainByHash[row.content_hash_hex]?.status || row.status }}
            </div>
          </div>
          <div class="itemMeta">
            {{ row.content_type }} — hash {{ row.content_hash_hex.slice(0, 8) }}… — author
            {{ row.author_pubkey.slice(0, 4) }}…{{ row.author_pubkey.slice(-4) }}
          </div>
          <div class="itemMeta" v-if="onChainByHash[row.content_hash_hex]">
            on-chain auditor:
            {{ onChainByHash[row.content_hash_hex].auditor.slice(0, 4) }}…{{
              onChainByHash[row.content_hash_hex].auditor.slice(-4)
            }}
            — decided_at: {{ onChainByHash[row.content_hash_hex].decided_at }}
          </div>
          <div class="itemMeta" v-if="row.submit_tx_sig">
            submit tx:
            <a :href="`https://explorer.solana.com/tx/${row.submit_tx_sig}?cluster=devnet`" target="_blank" rel="noreferrer">
              {{ row.submit_tx_sig.slice(0, 8) }}…
            </a>
          </div>
          <div class="itemMeta" v-if="row.review_tx_sig">
            review tx:
            <a :href="`https://explorer.solana.com/tx/${row.review_tx_sig}?cluster=devnet`" target="_blank" rel="noreferrer">
              {{ row.review_tx_sig.slice(0, 8) }}…
            </a>
          </div>
        </div>
      </div>
    </section>

    <section class="card">
      <div class="cardTitle">My points (on-chain)</div>
      <div class="pointsGrid">
        <div class="pointsBox">
          <div class="pointsLabel">Auditor points</div>
          <div class="pointsValue">{{ auditorPoints }}</div>
        </div>
        <div class="pointsBox">
          <div class="pointsLabel">Author points (from my latest post)</div>
          <div class="pointsValue">{{ authorPoints }}</div>
        </div>
        <button class="btn secondary" :disabled="!isConnected" @click="refreshPoints">Refresh</button>
      </div>
    </section>
  </div>
</template>

<style scoped>
.container {
  max-width: 1100px;
  margin: 0 auto;
  padding: 24px;
}
.header {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  align-items: center;
  margin-bottom: 16px;
}
.title {
  font-weight: 700;
  font-size: 20px;
}
.subtitle {
  opacity: 0.8;
  font-size: 12px;
}
.walletConnected {
  display: flex;
  align-items: center;
  gap: 10px;
}
.addr {
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, 'Liberation Mono', 'Courier New', monospace;
  font-size: 12px;
  opacity: 0.9;
}
.grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
  margin: 16px 0;
}
.card {
  background: rgba(255, 255, 255, 0.06);
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 14px;
  padding: 16px;
}
.cardTitle {
  font-weight: 700;
  margin-bottom: 10px;
}
.hint {
  font-size: 12px;
  opacity: 0.8;
  margin-bottom: 10px;
}
.form label {
  display: grid;
  gap: 6px;
  margin-bottom: 10px;
}
.form span {
  font-size: 12px;
  opacity: 0.8;
}
input,
select,
textarea {
  background: rgba(0, 0, 0, 0.25);
  border: 1px solid rgba(255, 255, 255, 0.12);
  color: inherit;
  border-radius: 10px;
  padding: 10px;
  outline: none;
}
.btn {
  background: #6e56cf;
  color: white;
  border: 0;
  border-radius: 10px;
  padding: 10px 12px;
  cursor: pointer;
}
.btn.secondary {
  background: rgba(255, 255, 255, 0.12);
}
.btn.danger {
  background: rgba(255, 65, 65, 0.9);
}
.btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.error {
  background: rgba(255, 65, 65, 0.12);
  border: 1px solid rgba(255, 65, 65, 0.25);
  padding: 10px 12px;
  border-radius: 10px;
  margin-bottom: 12px;
  white-space: pre-wrap;
}
.list {
  display: grid;
  gap: 10px;
}
.item {
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 12px;
  padding: 12px;
}
.itemTop {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: center;
}
.itemTitle {
  font-weight: 600;
}
.itemMeta {
  font-size: 12px;
  opacity: 0.85;
  margin-top: 6px;
}
.badge {
  font-size: 12px;
  padding: 4px 8px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.12);
}
.badge.approved {
  background: rgba(0, 190, 120, 0.25);
}
.badge.rejected {
  background: rgba(255, 65, 65, 0.2);
}
.actions {
  display: flex;
  gap: 10px;
  margin-top: 10px;
}
.empty {
  opacity: 0.7;
  font-size: 12px;
}
.pointsGrid {
  display: flex;
  gap: 12px;
  align-items: flex-end;
  flex-wrap: wrap;
}
.pointsBox {
  min-width: 220px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 12px;
  padding: 12px;
}
.pointsLabel {
  font-size: 12px;
  opacity: 0.8;
}
.pointsValue {
  font-size: 22px;
  font-weight: 700;
  margin-top: 6px;
}
</style>
