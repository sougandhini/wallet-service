from concurrent.futures import ThreadPoolExecutor

from app import service
from app.db import connect, init_db


def test_concurrent_transfers_conserve_money(tmp_path, monkeypatch):
    monkeypatch.setenv("WALLET_DATABASE", str(tmp_path / "race.db"))
    init_db()

    setup = connect()
    ids = [service.create_account(setup, f"user{i}")["id"] for i in range(4)]
    for account_id in ids:
        service.deposit(setup, account_id, 10_000)
    setup.close()
    total = 4 * 10_000

    def move(i):
        conn = connect()  # one connection per thread
        try:
            service.transfer(conn, ids[i % 4], ids[(i + 1) % 4], 700)
            return "ok"
        except service.InsufficientFunds:
            return "refused"
        finally:
            conn.close()

    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(move, range(200)))

    check = connect()
    balances = [service.get_account(check, i)["balance"] for i in ids]
    check.close()

    assert set(results) <= {"ok", "refused"}
    assert sum(balances) == total
    assert min(balances) >= 0