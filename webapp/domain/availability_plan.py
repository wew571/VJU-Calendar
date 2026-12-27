"""Simulation only. Solve on a private copy before generating spare periods."""
from collections import defaultdict
import random

import scheduler_core as sc
from app_config import CONFIG
from domain.availability_generator import generate_teacher_availability
from domain.teachers import sync_teacher_sections
from domain.teacher_replacement import teacher_ids


def build_test_domains(data, fixed_slots, candidates):
    """Return possible periods. The time solver filters starts by duration and campus."""
    params = data["params"]
    spd = params["slotsPerDay"]
    busy = defaultdict(set)
    for sid, start in fixed_slots.items():
        if start is not None and data["sections"][sid].get("week_pattern") not in ("odd", "even"):
            section = data["sections"][sid]
            for tid in teacher_ids(section):
                busy[tid].update(range(start, start + section["duration"]))
    domains = {}
    for tid in candidates:
        teacher = data["teachers"][tid]
        source = teacher.get("availability_source")
        if teacher.get("placeholder") or source not in (None, "generated"):
            continue
        if source is None and data.get("manual_teacher_windows", {}).get(tid):
            continue  # unlabelled legacy declarations
        days = min(params["numDays"], sc.max_day_index(teacher["type"]) + 1)
        domains[tid] = sorted(set(range(days * spd)) - busy[tid])
    return domains


def derive_test_windows(data, assignments, seed=None):
    """Materialize coverage for new meetings, then remove occupied slots on save."""
    required = defaultdict(set)
    for sid, slot in assignments.items():
        section = data["sections"][sid]
        for tid in teacher_ids(section):
            if data["teachers"][tid].get("availability_source") == "generated":
                required[tid].update(range(slot, slot + section["duration"]))
    rng = random.Random(seed)
    windows = {}
    spd = data["params"]["slotsPerDay"]
    config = CONFIG["availabilityGenerator"]
    # Imported calendars can extend the first/last configured block (periods 1 and 13).
    configured = config["sessionBlocks"]
    first = min(configured, key=lambda k: configured[k]["startPeriod"])
    last = max(configured, key=lambda k: configured[k]["endPeriod"])
    for tid, periods in required.items():
        covered = set(periods)
        if not covered.issubset(data["manual_teacher_windows"][tid]):
            raise ValueError("Lịch vượt ngoài giờ kiểm thử cho phép.")
        blocks = defaultdict(set)

        def include(q):
            day, offset = divmod(q, spd)
            name = next((k for k, block in config["sessionBlocks"].items()
                         if block["startPeriod"] <= offset + 1 <= block["endPeriod"]),
                        first if offset + 1 < configured[first]["startPeriod"] else last)
            if name not in blocks[day] and len(blocks[day]) >= config["maxGeneratedBlocksPerDay"]:
                return False
            blocks[day].add(name)
            return True

        if not all(include(q) for q in periods):
            raise ValueError("Số ca cần dạy vượt giới hạn sinh giờ kiểm thử trong ngày.")
        for q in generate_teacher_availability(data, tid, rng=rng):
            if q in data["manual_teacher_windows"][tid] and include(q):
                covered.add(q)
        windows[tid] = sorted(covered)
    return windows


def finish_simulation(original, working, domains, changed, visible, *, seed=None):
    assignments = {sid: visible[sid] for sid in changed if visible.get(sid) is not None}
    # A new member can join an existing shared meeting. Its lecturer's
    # periods were already removed from the generated domain as occupied.
    for group in sc.cac_nhom_hoc_chung(working):
        for sid in group:
            if sid not in assignments:
                continue
            slot = assignments[sid]
            section = working["sections"][sid]
            for peer in group:
                if peer in assignments or visible.get(peer) != slot:
                    continue
                existing = teacher_ids(working["sections"][peer])
                for tid in set(teacher_ids(section)).intersection(existing, domains):
                    allowed = working["manual_teacher_windows"][tid]
                    working["manual_teacher_windows"][tid] = sorted(
                        set(allowed).union(range(slot, slot + section["duration"])))
    windows = derive_test_windows(working, assignments, seed=seed)
    for tid in domains:
        teacher = working["teachers"][tid]
        if tid in windows:
            teacher["version"] = int(teacher.get("version") or 0) + 1
            working["manual_teacher_windows"][tid] = windows[tid]
        else:
            working["teachers"][tid] = original["teachers"][tid].copy()
            if tid in original["manual_teacher_windows"]:
                working["manual_teacher_windows"][tid] = original["manual_teacher_windows"][tid]
            else:
                working["manual_teacher_windows"].pop(tid, None)
    for sid, slot in visible.items():
        if slot is None:
            continue
        section = working["sections"][sid]
        for tid in teacher_ids(section):
            if tid in windows:
                busy = range(slot, slot + section["duration"])
                working["manual_teacher_windows"][tid] = sorted(
                    set(working["manual_teacher_windows"][tid]).difference(busy))
    affected = {tid for sid in changed for tid in teacher_ids(working["sections"][sid])}
    for tid in affected.intersection(domains):
        sync_teacher_sections(working, tid)
    return len(windows)
