from fastapi.testclient import TestClient

from app import main


def client_for(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DATABASE_PATH", tmp_path / "wallet-test.db")
    return TestClient(main.app)


def create_funded_accounts(client):
    source = client.post("/accounts").json()["id"]
    destination = client.post("/accounts").json()["id"]
    client.post(f"/accounts/{source}/deposits", json={"amount_paise": 1000})
    return source, destination


def test_transfer_succeeds_and_preserves_total(tmp_path, monkeypatch):
    with client_for(tmp_path, monkeypatch) as client:
        source, destination = create_funded_accounts(client)
        response = client.post(
            "/transfers",
            json={"from_account_id": source, "to_account_id": destination, "amount_paise": 350},
            headers={"Idempotency-Key": "successful-transfer"},
        )
        assert response.status_code == 200
        assert client.get(f"/accounts/{source}/balance").json()["balance_paise"] == 650
        assert client.get(f"/accounts/{destination}/balance").json()["balance_paise"] == 350


def test_transfer_is_refused_when_funds_are_insufficient(tmp_path, monkeypatch):
    with client_for(tmp_path, monkeypatch) as client:
        source, destination = create_funded_accounts(client)
        response = client.post(
            "/transfers",
            json={"from_account_id": source, "to_account_id": destination, "amount_paise": 1001},
        )
        assert response.status_code == 409
        assert client.get(f"/accounts/{source}/balance").json()["balance_paise"] == 1000
        assert client.get(f"/accounts/{destination}/balance").json()["balance_paise"] == 0


def test_idempotency_key_prevents_duplicate_transfer(tmp_path, monkeypatch):
    with client_for(tmp_path, monkeypatch) as client:
        source, destination = create_funded_accounts(client)
        payload = {"from_account_id": source, "to_account_id": destination, "amount_paise": 350}
        first = client.post("/transfers", json=payload, headers={"Idempotency-Key": "retry-me"})
        second = client.post("/transfers", json=payload, headers={"Idempotency-Key": "retry-me"})
        assert first.json()["id"] == second.json()["id"]
        assert client.get(f"/accounts/{source}/balance").json()["balance_paise"] == 650
        assert client.get(f"/accounts/{destination}/balance").json()["balance_paise"] == 350
