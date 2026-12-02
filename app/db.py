import os
import sqlite3

SCHEMA = """
            CREATE TABLE IF NOT EXISTS accounts (
            id      INTEGER PRIMARY KEY AUTOINCREMENT,
            owner   TEXT NOT NULL,
            balance INTEGER NOT NULL DEFAULT 0 CHECK (balance >= 0)
        );
        CREATE TABLE IF NOT EXISTS ledger (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id  INTEGER NOT NULL REFERENCES accounts(id),
            kind        TEXT NOT NULL CHECK (kind IN ('DEPOSIT', 'TRANSFER_IN', 'TRANSFER_OUT')),
            amount      INTEGER NOT NULL CHECK (amount > 0),
            transfer_id TEXT,
            created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS idempotency_keys (
        key          TEXT PRIMARY KEY,
        request_hash TEXT NOT NULL,
        response     TEXT NOT NULL
        );
            """

def connect() -> sqlite3.Connection:
    path = os.environ.get("WALLET_DATABASE","wallet.db" )
    connection = sqlite3.connect(path, timeout=30, isolation_level=None) # transactions controlled in service.py
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db() -> None:
    conn = connect()
    try: 
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(SCHEMA)
    finally:
        conn.close()
        
