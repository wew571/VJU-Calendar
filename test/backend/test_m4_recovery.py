"""Acceptance regressions for E05 and E08."""
from sqlalchemy import select, func

from database import get_engine, schedules_table, load_meta_json
from domain.hoan_tac import nap_moc
from state import STATE
from test_automatic_schedule import automatic_api


def test_new_dataset_does_not_restore_previous_sections(automatic_api):
    client, _ = automatic_api
    assert client.post("/api/manual/save-schedule").status_code == 200
    assert STATE["moc_hoan_tac"]["data"]["sections"]
    assert client.post("/api/manual/init").status_code == 200
    assert not STATE["moc_hoan_tac"]["data"]["sections"]
    with client.application.app_context():
        nap_moc()
    assert client.post("/api/manual/hoan-tac").json["classes"] == []


def test_sql_locks_match_durable_checkpoint(automatic_api):
    client, _ = automatic_api
    assert client.post("/api/manual/save-schedule").status_code == 200
    with client.application.app_context():
        sections = load_meta_json("moc_hoan_tac")["data"]["sections"]
        expected = sum(bool(s.get("chot")) for s in sections.values() if s.get("day") is not None)
        with get_engine().connect() as conn:
            count = conn.scalar(select(func.count()).select_from(schedules_table)
                                .where(schedules_table.c.is_locked))
        assert count == expected > 0


def test_upgrade_recovers_only_matching_legacy_locks(automatic_api):
    from database import _migrate_schedule_locks
    from domain.schedule_versions import head

    client, _ = automatic_api
    assert client.post("/api/manual/save-schedule").status_code == 200
    with client.application.app_context():
        engine = get_engine()
        with engine.begin() as conn:
            conn.execute(head.update().values(schemaVersion=1))
            conn.execute(schedules_table.update().values(is_locked=False))
            first = conn.scalar(select(schedules_table.c.id).limit(1))
            conn.execute(schedules_table.update().where(schedules_table.c.id == first).values(start_period=99))
        _migrate_schedule_locks(engine)
        _migrate_schedule_locks(engine)
        with engine.connect() as conn:
            assert conn.scalar(select(head.c.schemaVersion)) == 2
            locked = conn.scalars(select(schedules_table.c.id).where(schedules_table.c.is_locked)).all()
            assert len(locked) == 1 and first not in locked
