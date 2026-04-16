## Solana Hackathon Demo — Content Provenance + Points (Ledger)

### What you get (MVP demo loop)
- Connect wallet (Phantom)
- Submit content (public/implicit)
- On-chain provenance record (PDA by content hash)
- Auditor review (approve/reject)
- On-chain points ledger for author + auditor (PDA by owner)

### Repo structure
- `program/` — Anchor program (Rust)
- `frontend/` — Vue3 + Vite + Anchor client
- `backend/` — FastAPI (content hashing + indexing APIs)

### Prereqs (Windows)
- Node.js (you already have it)
- Python 3.11+ (you already have it)
- Rust toolchain + Solana CLI + Anchor

#### Install Solana CLI
Follow Solana docs and ensure `solana --version` works in a new terminal.

#### Install Anchor
Follow Anchor install docs and ensure `anchor --version` works.

### Environment files
- **Frontend**: copy `frontend/.env.example` → `frontend/.env`
- **Backend** (optional): set `INFOHUB_DB_PATH` if you want a custom sqlite path

### Run (expected workflow)

#### 1) Anchor: build & deploy to devnet (or localnet)
Important: after `anchor keys list` / `anchor deploy`, you must keep **ProgramId consistent** in 3 places:
- `program/programs/info_hub/src/lib.rs` → `declare_id!(...)`
- `program/Anchor.toml` → `[programs.devnet] info_hub = "..."` (and/or localnet)
- `frontend/.env` → `VITE_INFO_HUB_PROGRAM_ID=...`

```powershell
cd program
anchor keys list
anchor build
# for localnet:
# solana-test-validator
# anchor deploy
```

##### Devnet demo tips
- Switch your CLI to devnet:

```powershell
solana config set --url https://api.devnet.solana.com
```

- Airdrop SOL to your test wallets (so they can pay tx fees):

```powershell
solana airdrop 2
```

- Demo flow recommendation: prepare **two wallets** in Phantom
  - Wallet A = submitter (author)
  - Wallet B = auditor (reviewer)
  - Submit with A → switch Phantom to B → approve/reject → points increase for B (and author points account created/updated)

#### 2) Backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

#### 3) Frontend
```powershell
cd frontend
npm install
npm run dev
```

### Notes
- This demo intentionally uses **program-internal points ledger** (not SPL token) to keep hackathon reliability high.
- Chain transactions are sent from the frontend wallet for best “Web3-native” demo impact.
- Frontend is **Phantom-only** on purpose (avoids WalletConnect/yarn dependency issues on Windows).

