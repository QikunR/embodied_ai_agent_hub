from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field


APP_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("INFOHUB_DB_PATH", str(APP_DIR.parent / "data.sqlite3"))).resolve()

ContentType = Literal["public", "implicit"]


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _init_db() -> None:
    conn = _connect()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS contents (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              content_type TEXT NOT NULL,
              title TEXT NOT NULL,
              uri TEXT NOT NULL,
              body TEXT NOT NULL,
              author_pubkey TEXT NOT NULL,
              canonical_json TEXT NOT NULL,
              content_hash_hex TEXT NOT NULL,
              submit_tx_sig TEXT,
              status TEXT NOT NULL DEFAULT 'pending',
              created_at TEXT NOT NULL,
              decided_at TEXT,
              auditor_pubkey TEXT,
              review_tx_sig TEXT
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def canonicalize_content(payload: dict[str, Any]) -> str:
    """
    Canonical JSON is the shared input for hashing.
    Keep this stable, because on-chain PDA seeds use the resulting hash.
    """
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def sha256_hex(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


class CreateContentRequest(BaseModel):
    content_type: ContentType
    title: str = Field(min_length=1, max_length=200)
    uri: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=4000)
    author_pubkey: str = Field(min_length=20, max_length=60)


class CreateContentResponse(BaseModel):
    id: int
    canonical_json: str
    content_hash_hex: str
    content_hash_bytes: list[int]


class UpdateTxRequest(BaseModel):
    tx_sig: str = Field(min_length=20, max_length=200)


class ReviewRequest(BaseModel):
    approve: bool
    auditor_pubkey: str = Field(min_length=20, max_length=60)
    review_tx_sig: str = Field(min_length=20, max_length=200)


app = FastAPI(title="InfoHub Demo API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def _on_startup() -> None:
    _init_db()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/contents", response_model=CreateContentResponse)
def create_content(req: CreateContentRequest) -> CreateContentResponse:
    canonical_payload = {
        "content_type": req.content_type,
        "title": req.title.strip(),
        "uri": req.uri.strip(),
        "body": req.body.strip(),
        "author_pubkey": req.author_pubkey.strip(),
    }
    canonical = canonicalize_content(canonical_payload)
    h = sha256_hex(canonical)

    conn = _connect()
    try:
        cur = conn.execute(
            """
            INSERT INTO contents (
              content_type, title, uri, body, author_pubkey, canonical_json, content_hash_hex, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                req.content_type,
                req.title.strip(),
                req.uri.strip(),
                req.body.strip(),
                req.author_pubkey.strip(),
                canonical,
                h,
                _utc_now_iso(),
            ),
        )
        conn.commit()
        content_id = int(cur.lastrowid)
    finally:
        conn.close()

    content_hash_bytes = list(bytes.fromhex(h))
    return CreateContentResponse(
        id=content_id,
        canonical_json=canonical,
        content_hash_hex=h,
        content_hash_bytes=content_hash_bytes,
    )


@app.get("/contents")
def list_contents() -> list[dict[str, Any]]:
    conn = _connect()
    try:
        rows = conn.execute(
            """
            SELECT
              id, content_type, title, uri, body, author_pubkey,
              content_hash_hex, submit_tx_sig, status,
              created_at, decided_at, auditor_pubkey, review_tx_sig
            FROM contents
            ORDER BY id DESC
            """
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@app.post("/contents/{content_id}/submit-tx")
def set_submit_tx(content_id: int, req: UpdateTxRequest) -> dict[str, Any]:
    conn = _connect()
    try:
        row = conn.execute("SELECT id FROM contents WHERE id = ?", (content_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="content not found")
        conn.execute(
            "UPDATE contents SET submit_tx_sig = ? WHERE id = ?",
            (req.tx_sig, content_id),
        )
        conn.commit()
        return {"ok": True}
    finally:
        conn.close()


@app.post("/contents/{content_id}/review")
def review_content(content_id: int, req: ReviewRequest) -> dict[str, Any]:
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT id, status FROM contents WHERE id = ?",
            (content_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="content not found")
        if row["status"] != "pending":
            raise HTTPException(status_code=409, detail="content already reviewed")

        conn.execute(
            """
            UPDATE contents
            SET status = ?, decided_at = ?, auditor_pubkey = ?, review_tx_sig = ?
            WHERE id = ?
            """,
            (
                "approved" if req.approve else "rejected",
                _utc_now_iso(),
                req.auditor_pubkey.strip(),
                req.review_tx_sig.strip(),
                content_id,
            ),
        )
        conn.commit()
        return {"ok": True}
    finally:
        conn.close()

