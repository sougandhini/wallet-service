import uuid
from contextlib import contextmanager

class NotFound(Exception):
    pass


class InsufficientFunds(Exception):
    pass


class InvalidRequest(Exception):
    pass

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

def deposit(conn, account_id: int, amount: int) -> dict:
    with transaction(conn):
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
    return get_account(conn, account_id)

def transfer(conn, from_id: int, to_id: int, amount: int) -> dict:
    if from_id == to_id:
        raise InvalidRequest("cannot transfer to the same account")
    with transaction(conn):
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
    return {
        "from_account": from_id,
        "to_account": to_id,
        "amount": amount,
        "from_balance": src["balance"] - amount,
        "to_balance": dst["balance"] + amount,
    }
    
