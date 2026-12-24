"""Durable timetable identity and optimistic plan updates. No ORM session cache."""
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import Column, Integer, JSON, MetaData, String, Table, select, update
from sqlalchemy.exc import IntegrityError

schema = MetaData()
head = Table("schedule_head", schema, Column("id", Integer, primary_key=True),
             Column("schemaVersion", Integer), Column("datasetId", String(32)), Column("revision", Integer))
plans = Table("schedule_plans", schema, Column("planId", String(32), primary_key=True),
              Column("datasetId", String(32)), Column("baseRevision", Integer),
              Column("ownerId", Integer, index=True), Column("creator", String(128)),
              Column("name", String(150)), Column("scope", JSON), Column("status", String(16)),
              Column("version", Integer), Column("payload", JSON), Column("createdAt", String(40)),
              Column("sharedWith", Integer, index=True), Column("appliedBy", Integer),
              Column("appliedAt", String(40)), Column("parentId", String(32)))


events = Table("schedule_plan_events", schema,
               Column("planId", String(32), primary_key=True),
               Column("version", Integer, primary_key=True),
               Column("actorId", Integer, nullable=False), Column("reviewerId", Integer, nullable=False),
               Column("action", String(16), nullable=False), Column("reason", String(500)),
               Column("createdAt", String(40), nullable=False))


publications = Table("schedule_publications", schema,
                     Column("datasetId", String(32), primary_key=True),
                     Column("revision", Integer, primary_key=True),
                     Column("planId", String(32), nullable=False),
                     Column("program", String(255), nullable=False))


def record_publication(conn, head_version, plan):
    program, = plan["scope"]["programs"]
    conn.execute(publications.insert().values(**head_version, planId=plan["planId"], program=program))


def independent_publications(conn, plan, base):
    """Any gap means a manual edit, a non-publication write or unknown history."""
    scope = plan["scope"] or {}
    programs = scope.get("programs", [])
    if (plan["datasetId"] != base["datasetId"] or not scope.get("programOnly")
            or len(programs) != 1 or plan["status"] not in ("submitted", "approved")):
        return False
    start, end = plan["baseRevision"], base["revision"]
    if start >= end:
        return False
    rows = conn.scalars(select(publications.c.program).where(
        publications.c.datasetId == base["datasetId"],
        publications.c.revision > start, publications.c.revision <= end)).all()
    return len(rows) == end - start and all(p.lower() != programs[0].lower() for p in rows)


class Stale(RuntimeError):
    pass


def now():
    return datetime.now(timezone.utc).isoformat()


def migrate(engine):
    schema.create_all(engine)
    try:
        with engine.begin() as conn:
            if not conn.scalar(select(head.c.schemaVersion).where(head.c.id == 1)):
                conn.execute(head.insert().values(id=1, schemaVersion=1, datasetId=uuid4().hex, revision=0))
    except IntegrityError:
        if not current(engine):
            raise


def current(engine):
    with engine.connect() as conn:
        return dict(conn.execute(select(head.c.datasetId, head.c.revision)).mappings().one())


def check(conn, base, **values):
    changed = conn.execute(update(head).where(head.c.id == 1, head.c.datasetId == base["datasetId"],
                                              head.c.revision == base["revision"]).values(**values))
    if changed.rowcount != 1:
        raise Stale()


def advance(conn, base, replace=False):
    new = (dict(datasetId=uuid4().hex, revision=0) if replace else
           dict(base, revision=base["revision"] + 1))
    check(conn, base, **new)
    return new


# JSON objects coerce integer keys to strings. Tag non-native containers explicitly.
def pack(value):
    if isinstance(value, dict):
        return {"map": [[k, pack(v)] for k, v in value.items()]}
    if isinstance(value, (tuple, list, set)):
        return {type(value).__name__: [pack(v) for v in value]}
    return value


def unpack(value):
    if not isinstance(value, dict):
        return value
    if "map" in value:
        return {k: unpack(v) for k, v in value["map"]}
    kind, items = next(iter(value.items()))
    return {"set": set, "list": list, "tuple": tuple}[kind](map(unpack, items))


def create(engine, base, owner, creator, scope, payload, name=None, parent=None):
    key = uuid4().hex
    row = dict(planId=key, datasetId=base["datasetId"], baseRevision=base["revision"],
               ownerId=owner, creator=creator, name=name or f"Phương án {key[:8]}",
               scope=scope, status="draft", version=1, createdAt=now(), parentId=parent)
    with engine.begin() as conn:
        check(conn, base, revision=base["revision"])
        conn.execute(plans.insert().values(**row, payload=pack(payload)))
    return row


def get(engine, key):
    with engine.connect() as conn:
        row = conn.execute(select(plans).where(plans.c.planId == key)).mappings().first()
        if row:
            return dict(row, payload=unpack(row["payload"]))


def change(conn, plan, *, expected_status="draft", **values):
    result = conn.execute(update(plans).where(
        plans.c.planId == plan["planId"], plans.c.version == plan["version"],
        plans.c.status == expected_status).values(**values, version=plan["version"] + 1))
    if result.rowcount != 1:
        raise Stale()


def transition(conn, plan, action, actor, reviewer, reason=None):
    previous, status = {
        "submit": ("draft", "submitted"), "return": ("submitted", "draft"),
        "approve": ("submitted", "approved"), "publish": ("approved", "published"),
    }[action]
    timestamp = now()
    fields = dict(status=status, sharedWith=None if action == "return" else reviewer)
    if action == "publish":
        fields.update(appliedAt=timestamp, appliedBy=actor)
    change(conn, plan, expected_status=previous, **fields)
    version = plan["version"] + 1
    conn.execute(events.insert().values(planId=plan["planId"], version=version, actorId=actor,
                                       reviewerId=reviewer, action=action, reason=reason, createdAt=timestamp))
    return dict(plan, version=version, **fields)


def timeline(engine, key):
    with engine.connect() as conn:
        rows = conn.execute(select(events).where(events.c.planId == key).order_by(events.c.version))
        return [dict(row) for row in rows.mappings()]


RESULT_KEYS = ("guestResult", "residentResult", "teacher_replacement_draft", "overrides",
               "bo_ghim", "pham_vi")


def capture(state, options):
    # Only scheduling fields. Never snapshot accounts, staff profiles or the undo graph.
    data = state["data"]
    fields = ("teacher_id", "teacher_ids", "original_slot", "time_source", "time_assumed",
              "chot", "duration", "course_id", "cohort", "hoc_chung_id")
    return {
        "results": {key: state.get(key) for key in RESULT_KEYS},
        "sections": {sid: {k: section[k] for k in fields if k in section}
                     for sid, section in data["sections"].items()},
        "params": data["params"], "options": options,
    }
