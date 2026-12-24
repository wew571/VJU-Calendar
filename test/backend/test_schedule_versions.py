from concurrent.futures import ThreadPoolExecutor
import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select

from database import metadata_table

from domain import schedule_versions as versions


@pytest.fixture
def engine(tmp_path):
    engine = create_engine(os.getenv("VJU_TEST_MYSQL") or f"sqlite:///{tmp_path}/old.db")
    # Exercise the actual pre-M3 JSON schema using a disposable test database.
    metadata_table.create(engine, checkfirst=True)
    key = "probe_" + uuid4().hex
    old = {"sections": {"1": {"teacher_id": 3, "original_slot": 20}}}
    with engine.begin() as conn:
        conn.execute(metadata_table.insert().values(key=key, value=old))
    versions.migrate(engine)
    yield engine, key, old
    engine.dispose()


def test_upgrade_restart_replace(engine):
    engine, key, old = engine
    base = versions.current(engine)
    payload = {"slots": {1: ((3,), 20)}, "pins": {1}, "name": "01"}
    plan = versions.create(engine, base, 4, "tester", None, payload)
    engine.dispose()
    versions.migrate(engine)
    with engine.begin() as conn:
        assert conn.scalar(select(metadata_table.c.value).where(metadata_table.c.key == key)) == old
        versions.advance(conn, base, replace=True)
    assert versions.current(engine)["datasetId"] != base["datasetId"]
    assert versions.get(engine, plan["planId"])["payload"] == payload
    with pytest.raises(versions.Stale), engine.begin() as conn:
        versions.advance(conn, base)


def test_compare_and_swap(engine):
    engine, _, _ = engine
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
