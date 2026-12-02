# Wallet Service

A small FastAPI wallet API backed by SQLite. All amounts are positive integer paise; a new account starts with a zero balance. SQLite transactions serialize balance-changing operations so concurrent transfers cannot spend the same funds twice.

## Run locally

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

The API is at `http://127.0.0.1:8000`; interactive docs are at `http://127.0.0.1:8000/docs`. The database is `wallet.db` in the working directory. Set `WALLET_DATABASE` to use a different path.

## API

- `POST /accounts` creates an empty account.
- `POST /accounts/{account_id}/deposits` with `{"amount_paise": 2500}` deposits ₹25.00.
- `POST /transfers` with `{"from_account_id": 1, "to_account_id": 2, "amount_paise": 500}` transfers ₹5.00. Optionally send an `Idempotency-Key` header to make retries safe.
- `GET /accounts/{account_id}/balance` reads the balance.

Transfers return `409 Conflict` when funds are insufficient; balances never go below zero. Unknown accounts return `404`. `400` transfer to the same account, `422` invalid input (for example a non-positive amount)

## Tests

```powershell
pytest
```

Tests cover a successful transfer, a refused transfer, and retry behavior with an idempotency key.
