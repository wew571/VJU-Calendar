"""Opt-in end-to-end check: py test/acceptance/joint_schedule_workbooks.py [directory]."""
import os
import sys
import tempfile
from copy import deepcopy
from pathlib import Path


FILES = ["test.xlsx", "FATE.TKB.HK1 2026-2027.xlsx", "FATE.TKB.HK1 2026-2027-2.xlsx",
         "Nga TKB ECE HK2 2026-2027 - ke hoach da co gio.xlsx"]


def check(path, client):
    import scheduler_core as sc
    from database import load_data_from_db
    from domain.bo_qua import la_don_vi_dieu_phoi
    from domain.luoi import dat_lich_ban_dau
    from domain.nhom_sinh_vien import cac_cap_can_ne
    from domain.teacher_replacement import teacher_ids, _conflicts, _other_conflicts
    from state import STATE

    def post(route, **kwargs):
        response = client.post("/api/manual/" + route, **kwargs)
        assert response.status_code == 200, (route, response.status_code, response.json.get("error"))
        return response.json

    def conflicts(data):
        rows = {i: (teacher_ids(x), x["original_slot"]) for i, x in data["sections"].items()
                if not x["time_assumed"] and x["original_slot"] is not None}
        students, rooms, campus = _other_conflicts(data, rows, cac_cap_can_ne(data))
        return students, set(rooms.items()), campus, _conflicts(data, rows)

    with path.open("rb") as file:
        info = post("import/preview", data={"file": (file, path.name)})
    post("import/commit", json={"mode": "replace", "importId": info["importId"]})
    original = deepcopy(STATE["data"])
    route = "sections/auto-schedule-times"
    for scenario in ("confirmed", "fill", "preview", "closer", "rebuild"):
        preview = scenario in ("preview", "closer")
        data = deepcopy(original)
        STATE.update(data=data, guestResult=None, residentResult=None, overrides={}, bo_ghim=set())
        if scenario == "rebuild":
            for x in data["sections"].values():
                if sc.khoa_phai_xep(x) and not la_don_vi_dieu_phoi(data, x):
                    x.update(time_assumed=True, original_slot=None, day=None, period_start=None,
                             period_end=None, chot=None)
        dat_lich_ban_dau(data, "benchmark")
        before = deepcopy(data)
        result = post(route, json={"assignTeachers": True, "mode": "confirmed" if scenario == "confirmed" else "test",
                                   "previewExcelMoves": preview})
        if preview:
            assert before == STATE["data"]
            draft = result["excelPreview"]
            if scenario == "closer":
                if "alternative" not in draft:
                    post(route, json={"discardExcelMoves": draft["id"]})
                    assert before == STATE["data"]
                    continue
                other = draft["alternative"]
                assert other["autoSchedule"]["impact"]["distance"] < draft["autoSchedule"]["impact"]["distance"]
                assert other["autoSchedule"]["rearrangedCount"] <= draft["autoSchedule"]["rearrangedCount"]
                draft = other
            result = post(route, json={"confirmExcelMoves": draft["id"]})
            assert draft["autoSchedule"] == result["autoSchedule"]
            assert draft["autoAssignment"] == result["autoAssignment"]
        after = STATE["data"]
        stats = result["jointStats"]
        times, teachers = result["autoSchedule"], result["autoAssignment"]
        summary = times["summary"]
        assert summary["simulation"] == (scenario != "confirmed")
        assert summary["total"] == stats["total"]
        assert summary["waiting"] == stats["total"] - stats["completed"]
        for row in times["unresolved"] + teachers["unresolved"]:
            assert row["diagnostic"]["message"] and row["diagnostic"]["suggestion"]
        moves = {r["sectionId"] for r in times["rearranged"]}
        assert not moves or preview
        if preview or scenario == "rebuild":
            assert times["scheduledCount"] == times["total"] > 0
            assert stats["completed"] == stats["total"]
        if scenario == "confirmed":
            assert before["manual_teacher_windows"] == after["manual_teacher_windows"]
            assert before["teachers"] == after["teachers"]
            for a in teachers["assignments"]:
                assert a["teacherId"] in before["sections"][a["sectionId"]]["replacement_teacher_ids"]
        else:
            assert teachers["assignedCount"] == teachers["total"]
        assert all(not (new - old) for new, old in zip(conflicts(after), conflicts(before)))
        with client.application.app_context():
            db = load_data_from_db()["data"]["sections"]
        for i, x in after["sections"].items():
            old = before["sections"][i]
            if not old["time_assumed"] and i not in moves:
                assert x["original_slot"] == old["original_slot"]
            assert db[str(i)]["original_slot"] == x["original_slot"]
            assert db[str(i)]["teacher_ids"] == x["teacher_ids"]
        for tid, teacher in after["teachers"].items():
            free = after["manual_teacher_windows"].get(tid, [])
            if teacher.get("availability_source") == "declared":
                assert free == before["manual_teacher_windows"].get(tid, [])
            if teacher.get("availability_source") == "generated":
                for x in after["sections"].values():
                    if tid in teacher_ids(x) and not x["time_assumed"] and x["original_slot"] is not None:
                        start = x["original_slot"]
                        assert set(free).isdisjoint(range(start, start + x["duration"]))
        for a in teachers["assignments"]:
            x = after["sections"][a["sectionId"]]
            assert (x["teacher_id"], x["original_slot"]) == (a["teacherId"], a["slot"])
        print(path.name, scenario, stats, times["quality"], "time", times["scheduledCount"], times["total"],
              "teachers", teachers["assignedCount"], teachers["total"], "moves", len(moves),
              "waiting", [(x["classCode"], x["diagnostic"]["code"])
                          for x in times["unresolved"] + teachers["unresolved"]], flush=True)


def main():
    root = Path(__file__).resolve().parents[2]
    sys.path[:0] = [str(root / "webapp"), str(root / "test")]
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.home() / "Downloads"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(tmp) / "app.db")
        from app import app
        from client_helpers import authenticated_test_client
        for i, filename in enumerate(FILES):
            check(folder / filename, authenticated_test_client(app, Path(tmp) / f"{i}.db"))


if __name__ == "__main__":
    main()
