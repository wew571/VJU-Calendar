"""Read-only scheduling matrix. Run as a script, with imports in temporary SQLite."""
import argparse
from collections import defaultdict
from copy import deepcopy
import json
from math import ceil
import os
from pathlib import Path
from statistics import mean, median
import sys
import tempfile
from time import perf_counter

from joint_schedule_workbooks import FILES

ROOT = Path(__file__).resolve().parents[2]
NAMES = ["Test", "F52", "F292", "ECE"]


def import_once(path, client):
    from state import STATE
    with path.open("rb") as stream:
        response = client.post("/api/manual/import/preview", data={"file": (stream, path.name)})
    assert response.status_code == 200, response.status_code
    response = client.post("/api/manual/import/commit",
                           json={"mode": "replace", "importId": response.json["importId"]})
    assert response.status_code == 200, response.status_code
    return deepcopy(STATE["data"])


def prepare(original, scenario):
    import scheduler_core as sc
    from domain.bo_qua import la_don_vi_dieu_phoi
    from domain.imported_conflict_repair import is_import_lock
    data = deepcopy(original)
    if scenario == "rebuild":
        for x in data["sections"].values():
            if (sc.khoa_phai_xep(x) and not la_don_vi_dieu_phoi(data, x)
                    and (not x.get("chot") or is_import_lock(x)) and x.get("time_source") != "manual"):
                x.update(time_assumed=True, original_slot=None, day=None, period_start=None,
                         period_end=None, chot=None)
    return data


def quality(data):
    from domain.teacher_replacement import teacher_ids
    spd = data["params"]["slotsPerDay"]
    days = defaultdict(set)
    late = weekends = 0
    for x in data["sections"].values():
        if x["time_assumed"] or x["original_slot"] is None:
            continue
        day, p = divmod(x["original_slot"], spd)
        late += int(p + x["duration"] >= 10)
        weekends += int(day >= 5)
        for t in teacher_ids(x):
            if not data["teachers"][t].get("placeholder"):
                days[t, day].update(range(p, p + x["duration"]))
    return dict(late=late, weekends=weekends, days=len(days),
                gaps=sum(max(s) - min(s) + 1 - len(s) for s in days.values()))


def run(before, scenario, seed, *, alternative=None):
    from api.manual_section import _apply_teacher_assignments, _apply_scheduled_times
    from domain.availability_plan import build_test_domains, finish_simulation
    from domain.joint_schedule import plan_joint
    from domain.schedule_diagnostics import validate_proposal, annotate_waiting
    mode = "confirmed" if scenario == "confirmed" else "test"
    start = perf_counter()
    work = deepcopy(before)
    work["params"]["seed"] = seed
    visible = {i: x.get("original_slot") for i, x in work["sections"].items()}
    domains = build_test_domains(work, visible, work["teachers"]) if mode == "test" else {}
    for t, slots in domains.items():
        work["teachers"][t]["availability_source"] = "generated"
        work["manual_teacher_windows"][t] = slots
    t0 = perf_counter()
    report = alternative or plan_joint(work, visible, mode=mode, allow_excel_moves=scenario == "preview")
    duration = perf_counter() - t0
    annotate_waiting(work, visible, report)
    times, staff = report["autoSchedule"], report["autoAssignment"]
    moved = times["rearranged"]
    changed = _apply_teacher_assignments(work, staff["assignments"], mode, "benchmark")
    changed += _apply_scheduled_times(work, times["scheduled"] + moved, {}, set())
    after = {i: x.get("original_slot") for i, x in work["sections"].items()}
    if domains:
        finish_simulation(before, work, domains, changed, after, seed=seed)
    check = validate_proposal(before, work, set(visible), mode=mode, domains=domains,
                              excel_moves={x["sectionId"] for x in moved} if scenario == "preview" else set(),
                              joint=mode == "test")
    errors = check["errors"]
    if scenario != "preview" and any(q is not None and after[i] != q for i, q in visible.items()):
        errors.append("UNEXPECTED_MOVE")
    for a in staff["assignments"]:
        i = a["sectionId"]
        if (work["sections"][i]["teacher_id"], after[i]) != (a["teacherId"], a["slot"]):
            errors.append("PAIR_MISMATCH")
    stats = report["jointStats"]
    comparison = {}
    if report.get("alternative"):
        other = run(before, scenario, seed, alternative=report["alternative"])
        if other["errors"] or other["completed"] < stats["completed"] or other["moves"] > len(moved):
            errors.append("INVALID_ALTERNATIVE")
        comparison = dict(primary=times["impact"], closer=report["alternative"]["autoSchedule"]["impact"])
    return dict(stats, ok=not errors and stats["completed"] == stats["total"], errors=errors,
                comparison=comparison,
                seconds=duration, pipeline=perf_counter() - start, moves=len(moved),
                scheduled=times["scheduledCount"], assigned=staff["assignedCount"],
                reasons={x["classCode"]: x["diagnostic"]["code"] for x in times["unresolved"] + staff["unresolved"]},
                **quality(work))


def summarize(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row["file"], row["scenario"]].append(row)
    for key, runs in groups.items():
        values = sorted(x["seconds"] for x in runs)
        print(*key, "full", sum(x["ok"] for x in runs), "/", len(runs),
              "errors", sum(bool(x["errors"]) for x in runs),
              "mean/median/p95", *(round(x, 4) for x in (mean(values), median(values),
                                                        values[ceil(.95 * len(values)) - 1])), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=Path.home() / "Downloads")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seeds", default="0:100")
    parser.add_argument("--scenario", choices=["fill", "rebuild", "preview", "confirmed", "all"], default="all")
    parser.add_argument("--allow-excel-moves", action="store_true")
    parser.add_argument("--files", nargs="+", choices=NAMES, default=NAMES)
    args = parser.parse_args()
    first, end = map(int, args.seeds.split(":"))
    if not 0 <= first < end or (args.allow_excel_moves and args.scenario != "fill"):
        parser.error("Use start:end, and --allow-excel-moves only with --scenario fill")
    scenarios = ["preview" if args.allow_excel_moves else args.scenario]
    if args.scenario == "all":
        scenarios = ["fill", "rebuild", "preview"]
    sys.path[:0] = [str(ROOT / "webapp"), str(ROOT / "test")]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, args.output.open("x", encoding="utf8") as out:
        os.environ.update(DATABASE_URL="sqlite:///" + str(Path(tmp) / "app.db"),
                          SNAPSHOT_PATH=str(Path(tmp) / "snapshot.json"), VJU_JSON_BACKUP="false")
        from app import app
        from client_helpers import authenticated_test_client
        errors = 0
        for name in args.files:
            original = import_once(args.input_dir / FILES[NAMES.index(name)],
                                   authenticated_test_client(app, Path(tmp) / (name + ".db")))
            for scenario in scenarios:
                before = prepare(original, scenario)
                rows = []
                for seed in range(first, end):
                    start = perf_counter()
                    try:
                        result = run(before, scenario, seed)
                    except Exception as exc:
                        result = dict(ok=False, errors=[repr(exc)], seconds=perf_counter() - start)
                    row = dict(file=name, scenario=scenario, seed=seed, **result)
                    rows.append(row)
                    errors += bool(result["errors"])
                    print(json.dumps(row, ensure_ascii=False), file=out, flush=True)
                summarize(rows)
        if errors:
            raise SystemExit(f"{errors} failed validations or exceptions")


if __name__ == "__main__":
    main()
