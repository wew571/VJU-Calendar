"""Plan the combined manual-entry operation without changing the input snapshot."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from time import monotonic

from ortools.sat.python import cp_model

import scheduler_core as sc
from domain.nhom_sinh_vien import cac_cap_can_ne, nhom_cua_lop, hoc_truc_tuyen
from domain.schedule_repair_scope import repair_candidates
from domain.schedule_quality import improve
from domain.teaching_weeks import patterns, active as in_week
from domain.teacher_assignment import _candidate_tiers, unassigned_sections
from domain.teacher_replacement import teacher_ids
from domain.time_auto_schedule import (
    _build_fixed_resources, _candidate_slots_for_section, _format_time_label,
    _is_movable_auto, unscheduled_sections,
)


@dataclass(frozen=True)
class Choice:
    slot: int
    teachers: tuple
    tier: int
    resources: tuple


@dataclass
class Session:
    members: tuple
    duration: int
    campus: str | None
    rooms: tuple
    options: list


class Problem:
    """One vertex per physical meeting, including one vertex for a shared lesson."""

    def __init__(self, data, visible, targets, tiers, pairs, mode, movable, metrics=None):
        self.metrics = metrics if metrics is not None else Counter()
        self.seed = data["params"].get("seed") or 0
        self.sections = sections = data["sections"]
        self.spd = data["params"]["slotsPerDay"]
        weeks = patterns(data)
        self.capacity = {(r, w): data["params"][key] for w in weeks
                         for r, key in (("LT", "ltPool"), ("LAB", "labPool"))}
        self.movable = movable
        self.visible = visible
        self.reasons = {}
        self.sessions = {}
        self.students = defaultdict(set)
        variable_times = targets | movable
        active = variable_times | tiers.keys()
        reps = sc.dai_dien_hoc_chung(data)
        self.fixed_teachers, self.room_load = Counter(), Counter()
        campuses = defaultdict(set)
        held, teaching, fixed = set(), set(), {}
        for w in weeks:
            excluded = variable_times | {i for i, x in sections.items() if not in_week(x, w)}
            gv, places, load, lessons, teams, times = _build_fixed_resources(data, visible, excluded)
            self.fixed_teachers.update({((t, w), q): n for (t, q), n in gv.items()})
            campuses.update({((t, w), day): locs for (t, day), locs in places.items()})
            self.room_load.update({((r, w), q): n for (r, q), n in load.items()})
            held.update(lessons)
            teaching.update(teams)
            fixed.update(times)
        self.fixed_times = fixed
        self.week_count = len(weeks)
        self.cohorts = {
            i: {(group, w) for group in nhom_cua_lop(data, x) for w in weeks if in_week(x, w)}
            if not hoc_truc_tuyen(x) else set()
            for i, x in sections.items()
        }
        blocked = defaultdict(set)
        for a, b in pairs:
            for i, j in ((a, b), (b, a)):
                if i not in variable_times:
                    continue
                if j in fixed:
                    start, length = fixed[j]
                    blocked[i].update(range(start, start + length))
                elif j in variable_times:
                    self.students[reps.get(i, i)].add(reps.get(j, j))

        groups = defaultdict(list)
        for sid in sections:
            groups[reps.get(sid, sid)].append(sid)
        for rep, group in groups.items():
            members = tuple(i for i in group if i in active)
            if not members:
                continue
            sid = members[0]
            section = sections[sid]
            duration = section["duration"]
            locs = {sc.khu_vuc(sections[i]) for i in group} - {None, ""}
            anchors = {fixed[i][0] for i in group if i in fixed}
            campus = next(iter(locs), None)
            anchor = next(iter(anchors), None)
            # A fixed unstaffed lesson already occupies its room and student periods.
            meeting_weeks = [w for w in weeks if in_week(section, w)]
            rooms = () if (rep, anchor) in held else tuple((section["room_type"], w) for w in meeting_weeks)
            if any(i in targets and sections[i].get("chot") for i in members):
                self.reasons.update(dict.fromkeys(members, "LOCKED_WITHOUT_TIME"))
                continue
            if (len(locs) > 1 or len(anchors) > 1
                    or len({tuple(w for w in weeks if in_week(sections[i], w)) for i in group}) > 1
                    or any(i not in active and i not in fixed for i in group)
                    or any(sections[i]["duration"] != duration for i in group)
                    or (len(group) > 1 and any(i in tiers for i in members))):
                # Same eligibility policy as the standalone lecturer assignment.
                self.reasons.update(dict.fromkeys(members, "HOC_CHUNG"))
                continue

            forbidden = set().union(*(blocked[i] for i in members))
            exempt = {tid for i in group if i in fixed for tid in teacher_ids(sections[i])
                      if ((rep, anchor), tid) in teaching}
            if sid in tiers and sid not in targets and anchor is None:
                self.reasons[sid] = "NO_VALID_WINDOW"
                continue
            if sid in tiers:
                teams = [((t,), tier) for t, tier in sorted(tiers[sid].items(), key=lambda x: (x[1], x[0]))]
                failure = "NO_AVAILABLE_CANDIDATE" if teams else "NO_ELIGIBLE_TEACHER"
            else:
                team = tuple(sorted({t for i in members for t in teacher_ids(sections[i])}))
                teams = [(team, 0)]
                failure = "CONFLICT_OR_TIMEOUT"
            options = []
            for team, tier in teams:
                candidate = dict(section, teacher_ids=team, teacher_id=team[0])
                starts, reason = _candidate_slots_for_section(
                    data, candidate, mode, anchor_slot=anchor, exempt_teachers=exempt,
                    enforce_blocks_on_anchor=sid in tiers)
                for peer in members[1:]:
                    peer_starts, _ = _candidate_slots_for_section(
                        data, sections[peer], mode, anchor_slot=anchor, exempt_teachers=exempt)
                    starts.intersection_update(peer_starts)
                if sid in movable:
                    starts.add(visible[sid])
                if not starts and sid not in tiers:
                    failure = reason or "NO_VALID_WINDOW"
                need = tuple(t for t in team if t not in exempt)
                resources = tuple((t, w) for t in need for w in meeting_weeks)
                team_weeks = [(t, w) for t in team for w in meeting_weeks]
                self.metrics["candidateStarts"] += len(starts)
                for q in sorted(starts):
                    periods = range(q, q + duration)
                    if not forbidden.isdisjoint(periods):
                        continue
                    if any(self.fixed_teachers[t, z] > int(t[0] in exempt) for t in team_weeks for z in periods):
                        continue
                    if campus and any(campuses[t, q // self.spd] - {campus} for t in team_weeks):
                        continue
                    if any(self.room_load[r, z] >= self.capacity[r] for r in rooms for z in periods):
                        continue
                    options.append(Choice(q, need, tier, resources))
            self.metrics["feasibleStarts"] += len(options)
            if not options:
                self.reasons.update(dict.fromkeys(members, failure))
            self.sessions[rep] = Session(members, duration, campus, rooms, options)

    def dsatur(self):
        """Saturation counts distinct start times. Feasibility uses every occupied period."""
        todo = {i for i, s in self.sessions.items() if s.options}
        teachers = {i: {t for o in self.sessions[i].options for t in o.resources} for i in todo}
        neighbors = {i: {j for j in todo if j != i and
                         (j in self.students[i] or teachers[i] & teachers[j])} for i in todo}
        used = defaultdict(set)
        busy = defaultdict(int)
        days = {}
        rooms = self.room_load.copy()
        chosen = {}
        occupied = {}
        while todo:
            i = max(todo, key=lambda k: (len(used[k]), len(neighbors[k]),
                                         -len(self.sessions[k].options), -k))
            todo.remove(i)
            s = self.sessions[i]
            clashes = 0
            for j in self.students[i]:
                clashes |= occupied.get(j, 0)
            for opt in s.options:
                q = opt.slot
                mask = ((1 << s.duration) - 1) << q
                periods = range(q, q + s.duration)
                day = q // self.spd
                if mask & clashes or any(busy[t] & mask for t in opt.resources):
                    continue
                if s.campus and any(days.get((t, day), s.campus) != s.campus for t in opt.resources):
                    continue
                if any(rooms[r, z] >= self.capacity[r] for r in s.rooms for z in periods):
                    continue
                chosen[i] = opt
                occupied[i] = mask
                for j in neighbors[i]:
                    used[j].add(q)
                for t in opt.resources:
                    busy[t] |= mask
                    if s.campus:
                        days[t, day] = s.campus
                rooms.update((r, z) for r in s.rooms for z in periods)
                break
        return chosen

    def score(self, chosen):
        placed = moves = cost = 0
        for i, opt in chosen.items():
            members = self.sessions[i].members
            if members[0] in self.movable:
                moves += len(members) * (opt.slot != self.visible[members[0]])
            else:
                placed += len(members)
            cost += opt.tier
        return placed, -moves, -cost

    def solve(self, hint, deadline, *, repair_staff=None):
        """Optimize coverage first, then moves and candidate tier. Keep the caller's incumbent."""
        building = monotonic()
        model = cp_model.CpModel()
        teachers, rooms, campus = defaultdict(list), defaultdict(list), defaultdict(list)
        students = defaultdict(lambda: defaultdict(list))
        decisions, objective, moves = [], [], []
        closer = repair_staff is not None
        move_weight = 2 * len(self.sessions) + 1
        count_weight = (len(self.movable) + 1) * move_weight
        for i, s in self.sessions.items():
            if closer and i not in hint:
                continue
            if monotonic() >= deadline:
                return None, "UNKNOWN"
            sid = s.members[0]
            required = sid in self.movable
            flags, starts = [], defaultdict(list)
            for opt in s.options:
                if closer and (opt.teachers != hint[i].teachers
                               or (sid in repair_staff and opt != hint[i])):
                    continue
                q = opt.slot
                flag = model.NewBoolVar("")
                flags.append(flag)
                starts[q].append(flag)
                decisions.append((flag, i, opt))
                model.AddHint(flag, int(opt == hint.get(i)))
                weight = -move_weight * (q != self.visible[sid]) if required else count_weight
                if not closer:
                    objective.append((len(s.members) * weight - opt.tier) * flag)
                elif required and q != self.visible[sid]:
                    moves.append(len(s.members) * flag)
                    objective.append(-(len(hint) + 1) * len(s.members) * abs(q - self.visible[sid]) * flag)
                elif not required and opt != hint[i]:
                    objective.append(-flag)
                for t in opt.resources:
                    for z in range(q, q + s.duration):
                        teachers[t, z].append(flag)
                    if s.campus:
                        campus[t, q // self.spd, s.campus].append(flag)
            if required or closer:
                model.AddExactlyOne(flags)
            else:
                model.AddAtMostOne(flags)
            for q, choices in starts.items():
                active = choices[0]
                if len(choices) > 1:
                    active = model.NewBoolVar("")
                    model.Add(sum(choices) == active)
                    model.AddHint(active, int(i in hint and hint[i].slot == q))
                for z in range(q, q + s.duration):
                    for r in s.rooms:
                        rooms[r, z].append(active)
                    students[i][z].append(active)

        for flags in teachers.values():
            if len(flags) > 1:
                model.AddAtMostOne(flags)
        for key, flags in rooms.items():
            limit = self.capacity[key[0]] - self.room_load[key]
            if len(flags) > limit:
                model.Add(sum(flags) <= limit)
        for i, others in self.students.items():
            for j in others:
                if j <= i:
                    continue
                for z in students[i].keys() & students[j].keys():
                    model.AddAtMostOne(students[i][z] + students[j][z])
        by_day = defaultdict(list)
        for (t, day, location), flags in campus.items():
            by_day[t, day].append(flags)
        for lists in by_day.values():
            if len(lists) < 2:
                continue
            used = []
            for flags in lists:
                flag = model.NewBoolVar("")
                model.AddMaxEquality(flag, flags)
                used.append(flag)
            model.AddAtMostOne(used)
        if closer:
            model.Add(sum(moves) <= -self.score(hint)[1])
        model.Maximize(sum(objective))
        solver = cp_model.CpSolver()
        solver.parameters.num_search_workers = 4
        solver.parameters.random_seed = self.seed
        solver.parameters.cp_model_presolve = False
        solver.parameters.linearization_level = 0
        remaining = deadline - monotonic()
        if remaining <= 0:
            return None, "UNKNOWN"
        solver.parameters.max_time_in_seconds = remaining
        self.metrics["variables"] += len(model.Proto().variables)
        self.metrics["constraints"] += len(model.Proto().constraints)
        solving = monotonic()
        self.metrics["modelSeconds"] += solving - building
        status = solver.Solve(model)
        self.metrics["solveSeconds"] += monotonic() - solving
        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return None, solver.StatusName(status)
        return {i: opt for flag, i, opt in decisions if solver.Value(flag)}, solver.StatusName(status)


def _test_context(data, visible, scope):
    """Use a unique adjacent Excel row as a hint, never merge or edit records."""
    sections = data["sections"]
    inferred = {}
    for sid in unassigned_sections(data):
        x = sections[sid]
        src = x.get("excel_time_info") or {}
        if (sid not in scope or not src.get("missingClassAndProgram")
                or x.get("program_raw") != "Chung" or not x.get("class_code")
                or x.get("course_id") is None or not src.get("row")
                or visible.get(sid) is None or visible[sid] != x.get("original_slot")):
            continue
        matches = []
        for i, peer in sections.items():
            info = peer.get("excel_time_info") or {}
            if (i in scope and info.get("sheet") == src.get("sheet")
                    and info.get("row") == src["row"] - 1
                    and peer.get("class_code") == x["class_code"]
                    and peer.get("course_id") == x["course_id"]
                    and peer["duration"] == x["duration"]
                    and visible.get(i) == peer.get("original_slot") == visible[sid]
                    and peer.get("teaching_mode") == x.get("teaching_mode")
                    and (not x.get("location") or sc.khu_vuc(x) == sc.khu_vuc(peer))
                    and peer.get("program_raw") not in (None, "", "Chung")):
                matches.append(peer)
        if len(matches) == 1:
            peer = matches[0]
            inferred[sid] = dict(x, program=peer["program"], program_ids=sc.section_program_ids(peer),
                                 location=x.get("location") or peer.get("location"))
    return dict(data, sections=sections | inferred), inferred


def plan_joint(data, visible_slots, *, mode="test", overrides=None, section_ids=None,
               allow_excel_moves=False, time_limit=10, assign_teachers=True, allow_rearrange=True):
    """Return the two existing API reports from one consistent set of choices."""
    start = monotonic()
    deadline = start + time_limit
    if mode not in ("test", "confirmed"):
        raise ValueError("Unknown scheduling mode")
    sections = data["sections"]
    scope = set(sections) if section_ids is None else set(section_ids) & sections.keys()
    targets = set(unscheduled_sections(data, overrides, scope))
    pairs = cac_cap_can_ne(data)
    visible = dict(visible_slots)
    for i, section in sections.items():
        override = (overrides or {}).get(i) or {}
        if override.get("slot") is not None:
            visible[i] = override["slot"]
        elif i in targets:
            visible[i] = None
        elif visible.get(i) is None and not section.get("time_assumed"):
            visible[i] = section.get("original_slot")
    inferred = {}
    if mode == "test" and assign_teachers:
        data, inferred = _test_context(data, visible, scope)
    tiers = {i: pool for i, pool in _candidate_tiers(data, mode).items() if i in scope and assign_teachers}
    metrics = Counter(variables=0, constraints=0, solveSeconds=0, modelSeconds=0, candidateStarts=0, feasibleStarts=0)
    problem = Problem(data, visible, targets, tiers, pairs, mode, set(), metrics)
    best = problem.dsatur()
    initial = problem.score(best)[0]
    calls = []
    if any(s.options and i not in best for i, s in problem.sessions.items()):
        limit = start + time_limit * .55 if allow_excel_moves else deadline
        proposal, status = problem.solve(best, limit)
        calls.append(status)
        if proposal is not None and problem.score(proposal) > problem.score(best):
            best = proposal

    score = problem.score(best)
    selected_status = calls[0] if calls else "DSATUR"
    base_count = score[0]
    done = {sid for i in best for sid in problem.sessions[i].members}
    blocked = targets - done
    opened = 0
    if blocked and (allow_rearrange or allow_excel_moves) and monotonic() < deadline:
        if allow_excel_moves:
            neighborhoods = repair_candidates(data, blocked, scope, overrides, visible)
        else:
            auto = {i for i in scope if _is_movable_auto(data, i, overrides, visible)}
            for group in sc.cac_nhom_hoc_chung(data):
                if not auto.issuperset(group) or len({visible[i] for i in group}) != 1:
                    auto.difference_update(group)
            neighborhoods = [auto]
        seen = set()
        for movable in neighborhoods:
            if monotonic() >= deadline:
                break
            if not movable or frozenset(movable) in seen:
                continue
            seen.add(frozenset(movable))
            trial = Problem(data, visible, targets, tiers, pairs, mode, movable, metrics)
            if movable.intersection(trial.reasons):
                continue  # Every reopened lesson must remain scheduled.
            # No search can place a session with an empty domain. Skip scopes
            # that cannot rescue another lesson over the original solution.
            upper = sum(len(s.members) for s in trial.sessions.values()
                        if s.options and s.members[0] not in movable)
            if upper <= base_count:
                continue
            hint = dict(best)
            for i, session in trial.sessions.items():
                sid = session.members[0]
                if sid in movable:
                    hint[i] = next((o for o in session.options if o.slot == visible[sid]), None)
            # Try rescheduling with the incumbent lecturers first. This keeps
            # the repair small even for courses with many eligible lecturers.
            pinned = {i: ({best[i].teachers[0]: best[i].tier} if i in best else pool)
                      for i, pool in tiers.items()}
            if pinned != tiers:
                small = Problem(data, visible, targets, pinned, pairs, mode, movable, metrics)
                candidate, status = small.solve(hint, min(deadline, monotonic() + 1.0))
                calls.append(status)
                if candidate is not None and small.score(candidate) > score and small.score(candidate)[0] > base_count:
                    problem, best, score = small, candidate, small.score(candidate)
                    selected_status = status
                    opened = len(movable)
                    if score[0] == len(targets | tiers.keys()):
                        break
                    if score[0] == upper:
                        continue
            candidate, status = trial.solve(hint, deadline)
            calls.append(status)
            if candidate is None or trial.score(candidate)[0] <= base_count:
                continue
            if trial.score(candidate) > score:
                problem, best, score = trial, candidate, trial.score(candidate)
                selected_status = status
                opened = len(movable)
                if score[0] == len(targets | tiers.keys()) and score[1] == -1:
                    break

    quality = {}
    polished = improve(problem, best, deadline, quality=quality)
    metrics["qualityChanges"] = sum(best[i] != opt for i, opt in polished.items())
    def describe(best, quality):
        chosen = {sid: opt for i, opt in best.items() for sid in problem.sessions[i].members}
        scheduled, moved, assignments = [], [], []

        def label(sid):
            section = sections[sid]
            return {"sectionId": sid, "classCode": section.get("class_code"),
                    "courseName": section.get("course_name")}

        def waiting(ids):
            return [dict(label(i), reason=problem.reasons.get(i, "CONFLICT_OR_TIMEOUT"))
                    for i in sorted(ids - chosen.keys())]

        for i, opt in sorted(chosen.items()):
            if i in tiers:
                tid = opt.teachers[0]
                assignments.append(dict(label(i), teacherId=tid, teacherName=data["teachers"][tid]["name"],
                                        slot=opt.slot, tier=opt.tier, needsExpertiseReview=opt.tier == 2,
                                        fixed=i not in targets))
                if i in inferred:
                    assignments[-1].update(programHint=sc.section_program_names(data, inferred[i]),
                                           programSourceRow=sections[i]["excel_time_info"]["row"] - 1,
                                           needsExpertiseReview=True)
            if i not in targets and (i not in problem.movable or visible[i] == opt.slot):
                continue
            duration = sections[i]["duration"]
            day, first, last, text = _format_time_label(opt.slot, duration, problem.spd)
            item = dict(label(i), day=day, periodStart=first, periodEnd=last, slot=opt.slot, timeLabel=text)
            if i in problem.movable:
                item.update(oldSlot=visible[i], oldTimeLabel=_format_time_label(visible[i], duration, problem.spd)[3])
                moved.append(item)
            else:
                scheduled.append(item)

        status = "COMPLETE" if score[0] == len(targets | tiers.keys()) else "PARTIAL"
        report = dict(mode=mode, status=status, total=len(targets), scheduled=scheduled,
                      quality=quality,
                      scheduledCount=len(scheduled), rearranged=moved, rearrangedCount=len(moved),
                      unresolved=waiting(targets))
        if allow_excel_moves:
            report.update(openedCount=opened, additionalCount=score[0] - base_count, blockedIds=sorted(blocked))
        return {
            "autoAssignment": dict(mode=mode, status=status, total=len(tiers), assignments=assignments,
                                   assignedCount=len(assignments), unresolved=waiting(tiers.keys())),
            "autoSchedule": report,
            "jointStats": dict(dsaturPlaced=initial, completed=score[0], total=len(targets | tiers.keys()),
                               solverStatus=selected_status, cpCalls=len(calls), cpStatuses=calls,
                               elapsedSeconds=round(monotonic() - start, 4), **metrics),
        }

    result = describe(polished, quality)
    if allow_excel_moves and result["autoSchedule"]["rearranged"] and monotonic() < deadline:
        # Reopen times only. The secondary solve must preserve all placements,
        # staff assignments and the upper bound on changed Excel rows.
        alternative, status = problem.solve(polished, min(deadline, monotonic() + 1.2), repair_staff=tiers)
        calls.append(status)
        closer_quality = {}
        closer = improve(problem, alternative or polished, deadline, near_excel=True, quality=closer_quality)
        def displacement(selection):
            return sum(abs(opt.slot - visible[sid]) for i, opt in selection.items()
                       for sid in problem.sessions[i].members if sid in problem.movable)

        if (problem.score(closer) >= problem.score(polished)
                and displacement(closer) < displacement(polished)):
            result["alternative"] = describe(closer, closer_quality)
        for variant in [result] + ([result["alternative"]] if "alternative" in result else []):
            moves = variant["autoSchedule"]["rearranged"]
            variant["autoSchedule"]["impact"] = dict(
                dayChanges=sum(m["day"] != m["oldSlot"] // problem.spd for m in moves),
                distance=sum(abs(m["slot"] - m["oldSlot"]) for m in moves),
                late=sum(m["periodEnd"] >= 10 for m in moves),
                weekends=sum(m["day"] >= 5 for m in moves))
    result["jointStats"].update(metrics, cpCalls=len(calls), elapsedSeconds=round(monotonic() - start, 4))
    return result
