"""Compare two archived backends with the same workbook and isolated SQLite databases."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
import json
from math import ceil
import os
from pathlib import Path
from secrets import token_urlsafe
from statistics import median
import sys
from tempfile import TemporaryDirectory
from threading import Event
from time import perf_counter
from unittest.mock import patch


def run(root, workbook, tmp):
    db = tmp / "test.db"
    os.environ.update(VJU_DATABASE_PATH=str(db), SNAPSHOT_PATH=str(tmp / "unused.json"),
                      DATABASE_URL="", DB_HOST="", VJU_JSON_BACKUP="false",
                      VJU_BOOTSTRAP_ADMIN_USER="", VJU_SECRET_KEY=token_urlsafe(36),
                      VJU_COOKIE_SECURE="false", VJU_PERSIST_CONFIG_FILE="false")
    sys.path.insert(0, str(root / "webapp"))
    from app import app
    from api import solve
    from database import create_user, get_engine

    assert Path(get_engine().url.database).resolve() == db.resolve()

    def login(name):
        password = token_urlsafe(20)
        create_user(name, password, "assistant")
        client = app.test_client()
        auth = client.post("/api/auth/login", json={"username": name, "password": password})
        client.environ_base["HTTP_X_CSRF_TOKEN"] = auth.json["csrfToken"]
        return client

    a, b = login("bench-a"), login("bench-b")
    preview = a.post("/api/manual/import/preview", data={"file": (BytesIO(workbook), "semester.xlsx")})
    imported = a.post("/api/manual/import/commit", json={"mode": "replace", "importId": preview.json["importId"]})
    assert imported.status_code == 200 and len(imported.json["classes"]) == 290
    start = Event()
    solver = solve.plan_automatic_schedule

    def signal(*args, **kwargs):
        start.set()
        return solver(*args, **kwargs)

    def timed(call):
        t = perf_counter()
        response = call()
        assert response.status_code == 200, response.status_code
        return (perf_counter() - t) * 1000, response

    samples, grids = [], set()
    with patch.object(solve, "plan_automatic_schedule", signal), ThreadPoolExecutor(1) as pool:
        for i in range(21):
            start.clear()
            idle, _ = timed(lambda: b.get("/api/data"))
            future = pool.submit(timed, lambda: a.post("/api/solve-automatic", json={}))
            assert start.wait(10)
            busy, response = timed(lambda: b.get("/api/data"))
            finished_first = not future.done()
            elapsed, result = future.result()
            assert len(response.json["classes"]) == 290
            data = result.json
            grid = sorted((r["id"], r["slot"], r["teacherIds"]) for key in ("guestResult", "residentResult")
                          for r in data[key]["lessons"])
            if i:
                grids.add((len(grid), sha256(json.dumps(grid).encode()).hexdigest()))
                samples.append((elapsed, idle, busy, finished_first))
            if "plan" not in data:
                assert a.post("/api/teacher-replacement/discard", json={}).status_code == 200
    print("n", len(samples), "B before A", sum(r[3] for r in samples), "grid", sorted(grids))
    for label, col in zip(("solve", "idle", "busy"), zip(*samples)):
        print(label, "median/p95 ms", round(median(col), 2), round(sorted(col)[ceil(.95 * len(col)) - 1], 2))
    get_engine().dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("fate", type=Path)
    args = parser.parse_args()
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    with TemporaryDirectory() as directory:
        run(args.root.resolve(), args.fate.read_bytes(), Path(directory))
