"""T12 regression gate for synchronous scheduling. No artificial latency threshold."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event

from test_automatic_schedule import automatic_api
from database import create_user


def test_reader_finishes_before_solver_and_sees_official_grid(automatic_api, monkeypatch):
    from api import solve

    a, _ = automatic_api
    with a.application.app_context():
        create_user("bench-reader", "test-password-long", "assistant")
    b = a.application.test_client()
    assert b.post("/api/auth/login", json={
        "username": "bench-reader", "password": "test-password-long"}).status_code == 200
    initial = b.get("/api/data").json
    entered, resume = Event(), Event()
    original = solve.plan_automatic_schedule

    def paused(*args):
        entered.set()
        assert resume.wait(15)
        return original(*args)

    monkeypatch.setattr(solve, "plan_automatic_schedule", paused)
    with ThreadPoolExecutor(2) as pool:
        solving = pool.submit(a.post, "/api/solve-automatic", json={})
        try:
            assert entered.wait(5)
            read = pool.submit(b.get, "/api/data").result(timeout=5)
            assert read.status_code == 200 and read.json == initial
            assert not solving.done()
        finally:
            resume.set()
        assert solving.result().status_code == 200
    assert b.get("/api/data").json == initial
