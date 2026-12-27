"""Bounded local improvement after coverage, keeping each teaching team intact."""
from collections import Counter, defaultdict
from time import monotonic


def _day_cost(bits):
    if not bits:
        return 0
    span = bits.bit_length() - (bits & -bits).bit_length() + 1
    return 3 + span - bits.bit_count()  # one teacher-day costs three idle periods


def improve(problem, chosen, deadline, *, near_excel=False):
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

    def reserve(i, option, sign):
        s = problem.sessions[i]
        day, p = divmod(option.slot, spd)
        bits = ((1 << s.duration) - 1) << p
        masks[i] = bits << (day * spd) if sign > 0 else 0
        for t in option.resources:
            busy[t, day] ^= bits  # accepted choices never overlap
            if s.campus:
                campus[t, day, s.campus] += sign
                campus[t, day] += sign
        for room in s.rooms:
            for z in range(option.slot, option.slot + s.duration):
                rooms[room, z] += sign

    for i, opt in result.items():
        reserve(i, opt, 1)
    for _ in range(2):
        changed = False
        for i in sorted(result):
            if monotonic() >= deadline:
                return result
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
                if opt.teachers != old.teachers or opt.tier != old.tier:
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
                penalty = delta + 12 * (day >= 5) + 6 * (p + s.duration >= 10)
                distance = abs(q - origin) if origin is not None else 0
                key = (bool(distance), distance if near_excel else 0, penalty, distance, q != old.slot)
                if best_key is None or key < best_key:
                    best, best_key = opt, key
            reserve(i, best, 1)
            result[i] = best
            changed |= best != old
        if not changed:
            break
    return result
