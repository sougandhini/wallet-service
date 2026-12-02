from fastapi.testclient import TestClient
import pytest
from app import main

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("WALLET_DATABASE", str(tmp_path / "test.db"))
    from app.main import app

    with TestClient(app) as c:
        yield c
        
def make_account(client, owner, deposit=0):
    account_id = client.post("/accounts", json={"owner": owner}).json()["id"]
    if deposit:
        client.post(f"/accounts/{account_id}/deposits", json={"amount": deposit})
    return account_id

def balance(client, account_id):
    return client.get(f"/accounts/{account_id}").json()["balance"]



def test_transfer_succeeds(client):
    a = make_account(client, "asha", deposit=10_000)
    b = make_account(client, "ben")

    r = client.post(
        "/transfers", json={"from_account": a, "to_account": b, "amount": 4_000}
    )

    assert r.status_code == 200
    assert balance(client, a) == 6_000
    assert balance(client, b) == 4_000
    assert balance(client, a) + balance(client, b) == 10_000
    
    
def test_transfer_refused_when_balance_too_low(client):
    a = make_account(client, "asha", deposit=1000)
    b = make_account(client, "ben", deposit=500)

    r = client.post(
        "/transfers", json={"from_account": a, "to_account": b, "amount": 5000}
    )

    assert r.status_code == 409
    assert balance(client, a) == 1000
    assert balance(client, b) == 500
    
def test_same_idempotency_key_applies_once(client):
    a = make_account(client, "asha", deposit=10_000)
    b = make_account(client, "ben")
    body = {"from_account": a, "to_account": b, "amount": 4_000}
    headers = {"Idempotency-Key": "txn-001"}

    first = client.post("/transfers", json=body, headers=headers)
    second = client.post("/transfers", json=body, headers=headers)
    
    assert first.status_code == 200, first.json()

    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    assert balance(client, a) == 6_000
    assert balance(client, b) == 4_000

    changed = client.post("/transfers", json={**body, "amount": 1}, headers=headers)
    assert changed.status_code == 409