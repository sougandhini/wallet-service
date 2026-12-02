import uuid
from contextlib import contextmanager
import hashlib
import json

class NotFound(Exception):
    pass


class InsufficientFunds(Exception):
    pass


class InvalidRequest(Exception):
    pass

class IdempotencyConflict(Exception):
    pass


def _hash(*parts) -> str:
    return hashlib.sha256(":".join(map(str, parts)).encode()).hexdigest()

def _replay(conn, key, request_hash):
    """Return the saved response if this key was already used, else None."""
    if not key:
        return None
    row = conn.execute(
        "SELECT request_hash, response FROM idempotency_keys WHERE key = ?", (key,)
    ).fetchone()
    if row is None:
        return None
    if row["request_hash"] != request_hash:
        raise IdempotencyConflict(key)
    return json.loads(row["response"])

def _remember(conn, key, request_hash, response):
    if key:
        conn.execute(
            "INSERT INTO idempotency_keys (key, request_hash, response) VALUES (?, ?, ?)",
            (key, request_hash, json.dumps(response)),
        )

@contextmanager
def transaction(conn):
    """BEGIN IMMEDIATE takes the write lock up front, so the
    read-check-write inside is atomic with respect to other writers."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
    except Exception:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")
        
def create_account(conn, owner: str) -> dict:
    cur = conn.execute("INSERT INTO accounts (owner) VALUES (?)", (owner,))
    return {"id": cur.lastrowid, "owner": owner, "balance": 0}

def get_account(conn, account_id: int) -> dict:
    row = conn.execute(
        "SELECT id, owner, balance FROM accounts WHERE id = ?", (account_id,)
    ).fetchone()
    if row is None:
        raise NotFound(account_id)
    return dict(row)

def deposit(conn, account_id: int, amount: int, idempotency_key=None) -> dict:
    request_hash = _hash("deposit", account_id, amount)

    with transaction(conn):
        replay = _replay(conn, idempotency_key, request_hash)
        if replay is not None:
            return replay
        cur = conn.execute(
            "UPDATE accounts SET balance = balance + ? WHERE id = ?",
            (amount, account_id),
        )
        if cur.rowcount == 0:
            raise NotFound(account_id)
        conn.execute(
            "INSERT INTO ledger (account_id, kind, amount) VALUES (?, 'DEPOSIT', ?)",
            (account_id, amount),
        )
        result = get_account(conn, account_id)
        _remember(conn, idempotency_key, request_hash, result)
    return result

def transfer(conn, from_id: int, to_id: int, amount: int, idempotency_key=None) -> dict:
    if from_id == to_id:
        raise InvalidRequest("cannot transfer to the same account")
    request_hash = _hash("transfer", from_id, to_id, amount)
    with transaction(conn):
        replay = _replay(conn, idempotency_key, request_hash)
        if replay is not None:
            return replay
        src = get_account(conn, from_id)
        dst = get_account(conn, to_id)
        if src["balance"] < amount:
            raise InsufficientFunds(f"balance {src['balance']} < amount {amount}")
        conn.execute(
            "UPDATE accounts SET balance = balance - ? WHERE id = ?", (amount, from_id)
        )
        conn.execute(
            "UPDATE accounts SET balance = balance + ? WHERE id = ?", (amount, to_id)
        )
        tid = str(uuid.uuid4())
        conn.execute(
            "INSERT INTO ledger (account_id, kind, amount, transfer_id) "
            "VALUES (?, 'TRANSFER_OUT', ?, ?)",
            (from_id, amount, tid),
        )
        conn.execute(
            "INSERT INTO ledger (account_id, kind, amount, transfer_id) "
            "VALUES (?, 'TRANSFER_IN', ?, ?)",
            (to_id, amount, tid),
        )
        result = {
            "from_account": from_id,
            "to_account": to_id,
            "amount": amount,
            "from_balance": src["balance"] - amount,
            "to_balance": dst["balance"] + amount,
        }
        _remember(conn, idempotency_key, request_hash, result)
    return result
