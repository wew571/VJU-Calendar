"""Local M4 smoke test. Run after building frontend. Requires Playwright, a Chromium browser and FATE.
Optional --mysql-port must point at an isolated local MySQL with empty-password root.
Creates a fresh schema, retained for recovery checks. Never uses deployment settings.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import logging
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
from threading import Thread, Event
from time import perf_counter
from unittest.mock import patch
from uuid import uuid4

from openpyxl import load_workbook
from playwright.sync_api import sync_playwright
from sqlalchemy import event
from werkzeug.serving import make_server

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "webapp"))
PASSWORD = secrets.token_urlsafe(20)
START = perf_counter()


def mark(case, *details):
    global START
    print(case, round(perf_counter() - START, 2), "s", *details, flush=True)
    START = perf_counter()


class Profile:
    def __init__(self, browser, url, login, role, **fields):
        from database import create_user, get_engine
        if role == "resident":
            fields["teacher_dataset"] = get_engine().schedule_base["datasetId"]
        create_user(login, PASSWORD, role, **fields)
        self.url = url
        self.page = browser.new_context().new_page()
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(type(e).__name__))
        self.page.goto(url)
        self.page.fill("#login-username", login)
        self.page.fill("#login-password", PASSWORD)
        with self.page.expect_response("**/api/auth/login") as response:
            self.page.click("button[type=submit]")
        self.token = response.value.json()["csrfToken"]

    def call(self, path, data=None, *, method=None, plan=None, status=200, file=None):
        headers = {"X-CSRF-Token": self.token}
        if plan:
            headers.update({"X-Plan-Id": plan["planId"], "X-Plan-Version": str(plan["version"])})
        body = {"multipart": {"file": {"name": file[0], "buffer": file[1],
                "mimeType": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}}} if file else {"data": data}
        r = self.page.request.fetch(self.url + "/api/" + path, headers=headers,
                                    method=method or ("POST" if file or data is not None else "GET"), **body)
        assert r.status == status, (path.split("?")[0], r.status, status)
        return r.json() if "application/json" in r.headers.get("content-type", "") else r.body()

    def upload(self, name, blob, mode):
        preview = self.call("manual/import/preview", file=(name, blob))
        key = preview["importId"]
        issues = self.call("manual/import/issues.xlsx?importId=" + key)
        assert load_workbook(BytesIO(issues)).sheetnames
        return self.call("manual/import/commit", {"mode": mode, "importId": key})


def seed(a):
    a.call("manual/init", {})
    for i, (program, kind) in enumerate([("CT", "GUEST"), ("CT", "RESIDENT"), ("OTHER", "GUEST")]):
        code = f"DEMO{i}"
        a.call("manual/teacher", {"name": f"Demo Teacher {i}", "teacherType": kind,
                                  "programs": [program], "availability": [1 + i*3, 2 + i*3]})
        a.call("manual/course", {"name": "Subject " + code, "code": code, "credits": 2})
        a.call("manual/section", {"teacherIds": [i], "courseId": i, "duration": 2,
                                  "classCode": code + "-1", "program": program,
                                  "cohort": "VJU2026", "autoSchedule": True})


def signature(data):
    return sorted(((s["classCode"], s["teacherNameRaw"], s["day"], s["periodStart"], s["periodEnd"])
                  for s in data["classes"]), key=repr)


def exercise(browser, url, fate, engine):
    from api import solve
    from state import STATE
    a = Profile(browser, url, "test-alpha", "assistant")
    b = Profile(browser, url, "test-beta", "assistant")
    assert a.page.context != b.page.context
    mark("setup")
    seed(a)
    result = a.upload("semester.xlsx", fate, "merge")
    assert len(result["classes"]) == 293 and "semester.xlsx" in result["importedFrom"]
    result = a.upload("replacement.xlsx", fate, "replace")
    assert len(result["classes"]) == 290 and "semester.xlsx" not in result["importedFrom"]
    a.page.reload()
    reopened = a.call("data")
    assert signature(reopened) == signature(result) and "replacement.xlsx" in reopened["importedFrom"]
    mark("E01", "293 -> 290")
    auto = a.call("solve-automatic", {"testerMode": False})
    report = auto["residentResult"]["automaticSchedule"]
    assert report["waiting"] and all(x["reason"] for x in report["waiting"]) and not report["canSave"]
    a.call("manual/save-schedule", {}, plan=auto["plan"], status=409)
    mark("E04-FATE", report["placed"], len(report["waiting"]))
    seed(a)
    dp = Profile(browser, url, "test-dp", "dpct", program="CT")
    gv = Profile(browser, url, "test-gv", "resident", teacher_id=1)
    director = Profile(browser, url, "test-director", "gdct", program="CT")
    viewer = Profile(browser, url, "test-viewer", "viewer")
    for profile, tid, slots in ((dp, 0, [1, 2, 9, 10]), (gv, 1, [4, 5])):
        updated = profile.call(f"manual/teacher/{tid}", {"availability": slots}, method="PATCH")
        assert updated["teachers"][tid]["availabilitySlots"] == slots
        profile.call("manual/teacher/2", {"availability": slots}, method="PATCH", status=403)
    mark("E02")
    step = director.call("solve-guest", {})["plan"]
    director.call("solve-resident", {"phamVi": {"programs": ["OTHER"]}}, plan=step, status=403)
    director.call("solve-resident", {"phamVi": {"cohorts": ["OTHER"]}}, plan=step, status=400)
    merged = director.call("solve-resident", {}, plan=step)
    assert merged["placedCount"] == 1
    grid = director.call("results", plan=merged["plan"])
    assert {x["id"] for k in ("guestResult", "residentResult") for x in grid[k]["lessons"]} == {0, 1}
    mark("E03")
    auto = a.call("solve-automatic", {})
    assert auto["residentResult"]["automaticSchedule"]["canSave"]
    applied = a.call("manual/save-schedule", {}, plan=auto["plan"])
    assert len(signature(applied)) == 3 and all(row[2] is not None for row in signature(applied))
    mark("E04-demo")
    old = signature(applied)
    target = 9 if old[0][3] != 10 else 1
    a.page.set_viewport_size({"width": 1600, "height": 1400})
    a.page.goto(url + "/#p=schedule")
    a.page.reload()
    for label in ("Toàn màn hình", "Lưới buổi"):
        a.page.get_by_role("button", name=label, exact=True).click()
    source = a.page.locator('[data-lesson-id="0"] [draggable="true"]')
    # The grid renders one row per period, ordered Monday through the last day.
    columns = a.page.locator(".schedv2-grid-cell.day").count()
    assert columns == STATE["data"]["params"]["numDays"]
    destination = a.page.locator(".sv-drop-cell").nth(target * columns)
    source.drag_to(destination, timeout=10000)
    a.page.get_by_role("button", name="Áp dụng", exact=True).click(timeout=6000)
    with a.page.expect_response("**/api/move-lesson") as moved:
        a.page.get_by_role("button", name="Xác nhận cập nhật", exact=True).click(timeout=6000)
    assert moved.value.ok
    move = moved.value.json()
    assert move["slot"] == target
    assert STATE["data"]["sections"][0]["original_slot"] != target
    assert "0" in move["guestResult"]["overrides"]
    checkpoint_grid = signature(a.call("manual/save-schedule", {}, plan=move["plan"]))
    assert STATE["data"]["sections"][0]["original_slot"] == target
    back = a.page.get_by_role("button", name="Về lịch chính thức", exact=True)
    back.wait_for()
    source.drag_to(a.page.locator(".sv-drop-cell").nth((1 if target == 9 else 9) * columns))
    cancel = a.page.get_by_role("button", name="Hủy", exact=True)
    cancel.wait_for()
    assert back.is_disabled()
    cancel.click()
    b.call("manual/teacher/0", {"name": "Renamed Demo"}, method="PATCH")
    with a.page.expect_response("**/api/data") as refreshed:
        back.click()
    assert refreshed.value.ok
    a.page.locator('[data-lesson-id="0"]').filter(has_text="Renamed Demo").first.wait_for()
    mark("T15-T16")
    locked = a.call("manual/section/0/chot", {})
    assert locked["classes"][0]["sectionChot"]
    a.call("move-lesson", {"sectionId": 0, "slot": 6}, status=409)

    def fail(*args):
        if "DELETE FROM schedules" in args[2]:
            raise RuntimeError("M4 write failure")

    event.listen(engine, "before_cursor_execute", fail)
    try:
        assert a.call("manual/hoan-tac", {}, status=500)["code"] == "PERSIST_FAILED"
    finally:
        event.remove(engine, "before_cursor_execute", fail)
    assert a.call("data")["classes"][0]["sectionChot"]
    # A new interpreter must read both the committed lock and the pre-lock checkpoint.
    subprocess.run([sys.executable, "-c", """
from app import STATE
from database import get_engine
import sys
assert get_engine().dialect.name == sys.argv[1]
section = STATE['data']['sections'][0]
checkpoint = STATE['moc_hoan_tac']['data']['sections'][0]
assert section['chot'] and not checkpoint.get('chot')
assert section['original_slot'] == checkpoint['original_slot'] == int(sys.argv[2])
""", engine.dialect.name, str(target)], cwd=ROOT / "webapp", check=True)
    restored = a.call("manual/hoan-tac", {})
    assert not restored["classes"][0]["sectionChot"] and signature(restored) == checkpoint_grid
    mark("E05")
    started, resume = Event(), Event()
    actual = solve.plan_automatic_schedule

    def pause(*args):
        started.set()
        assert resume.wait(20)
        return actual(*args)

    # Use a separate HTTP client in the worker, Playwright objects stay on the main thread.
    from urllib.request import Request, urlopen
    from urllib.error import HTTPError
    import json
    cookies = "; ".join(c["name"] + "=" + c["value"] for c in a.page.context.cookies())
    req = Request(url + "/api/solve-automatic", b"{}", {"Cookie": cookies,
                  "X-CSRF-Token": a.token, "Content-Type": "application/json"})
    private = a.call("solve-automatic", {})["plan"]
    with patch.object(solve, "plan_automatic_schedule", pause), ThreadPoolExecutor(1) as pool:
        future = pool.submit(urlopen, req, timeout=35)
        assert started.wait(10)
        try:
            b.call("manual/teacher/1", {"availability": [11, 12]}, method="PATCH")
        finally:
            resume.set()
        error = future.exception()
        assert isinstance(error, HTTPError) and error.code == 409 and json.load(error)["code"] == "STALE_REVISION"
    assert a.call("manual/save-schedule", {}, plan=private, status=409)["code"] == "STALE_REVISION"
    assert b.call("data")["teachers"][1]["availabilitySlots"] == [11, 12]
    mark("E06")
    viewer.call("results", plan=private, status=403)
    viewer.call("manual/init", {}, status=403)
    viewer.call("solve-automatic", {}, status=403)
    # M5: publish through the UI before exercising the viewer and round trip.
    viewer.call("manual/export", status=400)
    trial = director.call("solve-automatic", {})["plan"]
    path = "plans/" + trial["planId"]
    assistant_id = a.call("plans")["userId"]

    def history(profile):
        page = profile.page
        page.goto(url + "/#p=history&s=saved")
        page.reload()
        page.get_by_role("button", name=trial["name"], exact=True).click()
        return page

    def submit():
        page = history(director)
        page.get_by_label("Trợ lý khoa", exact=True).select_option(str(assistant_id))
        page.get_by_role("button", name="Gửi duyệt", exact=True).click()
        page.get_by_text("Đã gửi duyệt.", exact=False).wait_for()

    submit()
    reviewer = history(a)
    reviewer.get_by_label("Lý do trả lại").fill("Xác nhận lại giờ")
    reviewer.get_by_role("button", name="Trả lại", exact=True).click()
    reviewer.get_by_text("Đã trả lại cho GĐCT", exact=False).wait_for()
    history(director).get_by_text("Xác nhận lại giờ", exact=True).wait_for()
    current = director.call(path)["plan"]
    director.call("solve-automatic", {}, plan=current)
    submit()
    reviewer = history(a)
    reviewer.get_by_role("button", name="Duyệt", exact=True).click()
    publish = reviewer.get_by_role("button", name="Công bố", exact=True)
    publish.wait_for()
    viewer.call("data", status=400)
    reviewer.once("dialog", lambda dialog: dialog.accept())
    with reviewer.expect_response("**/publish") as publication:
        publish.click()
    assert publication.value.ok
    assert viewer.call("data")["publishedPlanId"] == trial["planId"]
    assert [e["action"] for e in director.call(path)["events"]] == [
        "submit", "return", "submit", "approve", "publish"]
    mark("T11")
    blob = viewer.call("manual/export")
    assert load_workbook(BytesIO(blob)).sheetnames
    mark("E07")
    page = viewer.page
    page.goto(url + "/#p=schedule&programs=CT")
    page.reload()
    with page.expect_download() as download:
        page.get_by_role("button", name="Xuất lưới", exact=True).click()
    book = load_workbook(BytesIO(download.value.path().read_bytes()))
    values = " ".join(str(c.value) for row in book.active for c in row if c.value)
    assert "DEMO0" in values and "DEMO1" in values and "DEMO2" not in values
    before = signature(a.call("data"))
    for code, teacher, day, start, end in before[:2]:
        cell, = [c for row in book.active for c in row if code in str(c.value)]
        assert teacher in cell.value and f"{end - start + 1} tiết" in cell.value
        assert cell.row == 4 + start and book.active.cell(4, cell.column).value == f"Thứ {day + 2}"
    a.call("manual/init", {})
    assert not a.call("data")["classes"]
    assert not a.call("manual/hoan-tac", {})["classes"]
    after = signature(a.upload("roundtrip.xlsx", blob, "replace"))
    assert before == after, (before, after)
    assert viewer.call("data")["publishedPlanId"] == trial["planId"]
    assert not any(p.errors for p in (a, b, dp, director, gv, viewer))
    mark("E08", len(after))
    seed(a)
    gv.call("manual/teacher/1", {"availability": [4, 5]}, method="PATCH", status=403)
    a.call("manual/teacher/1", {"availability": [4, 5]}, method="PATCH")
    other = Profile(browser, url, "test-other", "gdct", program="OTHER")
    incomplete = director.call("solve-guest", {})["plan"]
    director.call("plans/" + incomplete["planId"] + "/submit", {"assistantId": assistant_id},
                  plan=incomplete, status=409)
    approved = []
    for owner in (director, other):
        plan = owner.call("solve-automatic", {})["plan"]
        route = "plans/" + plan["planId"]
        sent = owner.call(route + "/submit", {"assistantId": assistant_id}, plan=plan)["plan"]
        approved.append((route, a.call(route + "/approve", {}, plan=sent)["plan"]))
    for route, plan in approved:
        a.call(route + "/publish", {}, plan=plan)
    assert all(row[2] is not None for row in signature(viewer.call("data")))
    mark("T13-T14-T17")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("fate", type=Path)
    parser.add_argument("--mysql-port", type=int)
    parser.add_argument("--chromium-path", type=Path, help="Alternate local Chromium browser executable")
    args = parser.parse_args()
    if not __debug__:
        raise RuntimeError("Requires Python assertions")
    folder = Path(tempfile.mkdtemp(prefix="vju-m4-"))
    db = folder / "test.db"
    schema = "m4_" + uuid4().hex
    url = f"mysql+mysqlconnector://root@127.0.0.1:{args.mysql_port}/{schema}" if args.mysql_port else ""
    os.environ.update(VJU_DATABASE_PATH=str(db), DATABASE_URL=url, DB_HOST="", VJU_JSON_BACKUP="false",
                      SNAPSHOT_PATH=str(folder / "missing.json"), VJU_BOOTSTRAP_ADMIN_USER="",
                      VJU_PERSIST_CONFIG_FILE="false", VJU_SECRET_KEY=secrets.token_hex(32), VJU_COOKIE_SECURE="false")
    from app import app
    from database import get_engine
    engine = get_engine()
    assert engine.url.database == (schema if url else db.as_posix())
    print("DB", engine.dialect.name, folder, engine.url.database, flush=True)
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    server = make_server("127.0.0.1", 0, app, threaded=True)
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as pw:
            launch = {"executable_path": args.chromium_path} if args.chromium_path else {"channel": "msedge"}
            browser = pw.chromium.launch(headless=True, **launch)
            print("Chromium", browser.version, flush=True)
            exercise(browser, f"http://127.0.0.1:{server.server_port}", args.fate.read_bytes(), engine)
            browser.close()
    finally:
        server.shutdown()
        engine.dispose()


if __name__ == "__main__":
    main()
