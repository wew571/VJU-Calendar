from concurrent.futures import ThreadPoolExecutor
import os

import pytest
from sqlalchemy import create_engine, text

from domain import schedule_versions as versions


@pytest.fixture
def engine(tmp_path):
    engine = create_engine(os.getenv("VJU_TEST_MYSQL") or f"sqlite:///{tmp_path}/old.db")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE IF NOT EXISTS legacy (id INTEGER PRIMARY KEY)"))
        conn.execute(text("DELETE FROM legacy"))
        conn.execute(text("INSERT INTO legacy VALUES (1)"))
    versions.migrate(engine)
    yield engine
    engine.dispose()


def test_upgrade_restart_replace(engine):
    base = versions.current(engine)
    payload = {"slots": {1: ((3,), 20)}, "pins": {1}, "name": "01"}
    plan = versions.create(engine, base, 4, "tester", None, payload)
    engine.dispose()
    versions.migrate(engine)
    with engine.begin() as conn:
        assert conn.scalar(text("SELECT id FROM legacy")) == 1
        versions.advance(conn, base, replace=True)
    assert versions.current(engine)["datasetId"] != base["datasetId"]
    assert versions.get(engine, plan["planId"])["payload"] == payload
    with pytest.raises(versions.Stale), engine.begin() as conn:
        versions.advance(conn, base)


def test_compare_and_swap(engine):
    base = versions.current(engine)

    def write(_):
        try:
            with engine.begin() as conn:
                versions.advance(conn, base)
            return True
        except versions.Stale:
            return False

    with ThreadPoolExecutor(2) as pool:
        assert sum(pool.map(write, range(2))) == 1
    assert versions.current(engine) == dict(base, revision=base["revision"] + 1)
