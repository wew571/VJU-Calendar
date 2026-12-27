"""Bounded local improvement after coverage, preserving expertise tier and assigned teams."""
from collections import Counter, defaultdict
from time import monotonic


def _day_cost(bits):
    if not bits:
        return 0
    span = bits.bit_length() - (bits & -bits).bit_length() + 1
    return 3 + span - bits.bit_count()  # one teacher-day costs three idle periods


def _gaps(bits):
    return _day_cost(bits) - 3 if bits else 0


def improve(problem, chosen, deadline, *, near_excel=False, quality=None):
    """Coordinate descent within the solver's filtered domains. Never add a move."""
    result = dict(chosen)
    spd = problem.spd
    rooms = problem.room_load.copy()
    busy = defaultdict(int)
    campus = Counter()
    masks = {}
    for (teacher, slot), count in problem.fixed_teachers.items():
        if count:
            day, pos = divmod(slot, spd)
            busy[teacher, day] |= 1 << pos

    loads = Counter()
    for (teacher, day), bits in busy.items():
        loads[teacher] += bits.bit_count()

    # Parallel sections may occupy the same cohort period. Only clear the last copy.
    students = defaultdict(int)
    counts = Counter()
    groups = {i: set().union(*(problem.cohorts[j] for j in s.members))
              for i, s in problem.sessions.items()}

    def occupy(cohorts, slot, duration, sign):
        day, p = divmod(slot, spd)
        for group in cohorts:
            for z in range(p, p + duration):
                counts[group, day, z] += sign
                if counts[group, day, z]:
                    students[group, day] |= 1 << z
                else:
                    students[group, day] &= ~(1 << z)

    for sid, (slot, length) in problem.fixed_times.items():
        occupy(problem.cohorts[sid], slot, length, 1)

    def measure():
        return dict(weekTypes=problem.week_count, maxLoad=max(loads.values(), default=0),
                    teacherDays=sum(bool(v) for v in busy.values()),
                    teacherGaps=sum(map(_gaps, busy.values())),
                    studentGaps=sum(map(_gaps, students.values())))

    def reserve(i, option, sign):
        s = problem.sessions[i]
        day, p = divmod(option.slot, spd)
        bits = ((1 << s.duration) - 1) << p
        masks[i] = bits << (day * spd) if sign > 0 else 0
        occupy(groups[i], option.slot, s.duration, sign)
        for t in option.resources:
            loads[t] += sign * s.duration
            busy[t, day] ^= bits  # accepted choices never overlap
            if s.campus:
                campus[t, day, s.campus] += sign
                campus[t, day] += sign
        for room in s.rooms:
            for z in range(option.slot, option.slot + s.duration):
                rooms[room, z] += sign

    for i, opt in result.items():
        reserve(i, opt, 1)
    if quality is not None:
        quality["before"] = measure()
    for _ in range(2):
        changed = False
        for i in sorted(result):
            if monotonic() >= deadline:
                break
            s = problem.sessions[i]
            sid = s.members[0]
            old = result[i]
            origin = problem.visible[sid] if sid in problem.movable else None
            if len(s.options) == 1 or old.slot == origin or (near_excel and origin is None):
                continue
            reserve(i, old, -1)
            clashes = 0
            for j in problem.students[i]:
                clashes |= masks.get(j, 0)
            best = old
            best_key = None
            for opt in s.options:
                if opt.tier != old.tier or (near_excel and opt.teachers != old.teachers):
                    continue
                q = opt.slot
                day, p = divmod(q, spd)
                bits = ((1 << s.duration) - 1) << p
                if clashes & (bits << (day * spd)):
                    continue
                if any(busy[t, day] & bits for t in opt.resources):
                    continue
                if s.campus and any(campus[t, day] > campus[t, day, s.campus] for t in opt.resources):
                    continue
                if any(rooms[room, z] >= problem.capacity[room]
                       for room in s.rooms for z in range(q, q + s.duration)):
                    continue
                delta = sum(_day_cost(busy[t, day] | bits) - _day_cost(busy[t, day]) for t in opt.resources)
                gaps = sum(_gaps(students[g, day] | bits) - _gaps(students[g, day])
                           for g in groups[i])
                # Marginal squared teaching load, omitting the constant duration².
                load = sum(loads[t] * s.duration for t in opt.resources)
                timing = 12 * (day >= 5) + 6 * (p + s.duration >= 10)
                penalty = 4 * (delta + problem.week_count * timing) + 2 * gaps + load
                distance = abs(q - origin) if origin is not None else 0
                key = (bool(distance), distance if near_excel else 0, penalty, distance, opt != old)
                if best_key is None or key < best_key:
                    best, best_key = opt, key
            reserve(i, best, 1)
            result[i] = best
            changed |= best != old
        if not changed:
            break
    if quality is not None:
        quality["after"] = measure()
    return result
