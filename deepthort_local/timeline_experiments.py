"""Deterministic comparison of predeclared day-cycle hypotheses, not evidence of causation."""
from dataclasses import dataclass
from fractions import Fraction

MAX_POINTS = 256


@dataclass(frozen=True)
class Observation:
    day: int
    source: str


@dataclass(frozen=True)
class Cycle:
    name: str
    period: int
    anchor: int


def _schedule(cycle, start, stop):
    first = start + (cycle.anchor - start) % cycle.period
    count = (stop - 1 - first) // cycle.period + 1
    if count > MAX_POINTS:
        raise ValueError("Too many predictions; shorten the study windows")
    return tuple(range(first, stop, cycle.period))


def _pair(predictions, observed, tolerance):
    """Maximize ordered one-to-one matches, then minimize total day error."""
    p, o = len(predictions), len(observed)
    scores = [[(0, 0)] * (o + 1) for _ in range(p + 1)]
    moves = [bytearray(o) for _ in range(p)]
    for i in range(p - 1, -1, -1):
        for j in range(o - 1, -1, -1):
            best, move = scores[i + 1][j], 1
            if scores[i][j + 1] > best:
                best, move = scores[i][j + 1], 2
            gap = abs(predictions[i] - observed[j].day)
            if gap <= tolerance:
                count, cost = scores[i + 1][j + 1]
                if (count + 1, cost - gap) >= best:
                    best, move = (count + 1, cost - gap), 3
            scores[i][j], moves[i][j] = best, move
    i = j = 0
    matches = []
    while i < p and j < o:
        move = moves[i][j]
        if move == 3:
            matches.append((i, j))
        i += move in (1, 3)
        j += move in (2, 3)
    return matches


def _result(cycle, observations, start, stop, tolerance):
    days = _schedule(cycle, start, stop)
    events = tuple(o for o in observations if start <= o.day < stop)
    matches = _pair(days, events, tolerance)
    pred_hit, event_hit = ({i for i, j in matches}, {j for i, j in matches})
    found = len(matches)
    ratio = lambda n, d: str(Fraction(n, d)) if d else None
    return dict(
        predictions=len(days), observations=len(events), hits=found,
        precision=ratio(found, len(days)), recall=ratio(found, len(events)),
        matches=[{"predicted": days[i], "observed": events[j].day, "source": events[j].source}
                 for i, j in matches],
        false_alarms=[day for i, day in enumerate(days) if i not in pred_hit],
        misses=[{"day": event.day, "source": event.source}
                for j, event in enumerate(events) if j not in event_hit],
    )


def compare(observations, candidate, controls, *, calendar, start, split, stop, tolerance):
    """Apply identical predeclared schedules to disjoint [start, split), [split, stop)."""
    if not isinstance(calendar, str) or not calendar.strip() or len(calendar) > 200:
        raise ValueError("Specify the already chosen whole-day calendar")
    if (any(type(x) is not int for x in (start, split, stop, tolerance))
            or not start < split < stop or not 0 <= tolerance <= 366):
        raise ValueError("Invalid timeline windows or day tolerance")
    if not isinstance(controls, (tuple, list)) or not 1 <= len(controls) <= 8:
        raise ValueError("Specify one to eight predeclared control schedules")
    cycles = (candidate, *controls)
    for cycle in cycles:
        if (not isinstance(cycle, Cycle) or not isinstance(cycle.name, str)
                or not cycle.name.strip() or len(cycle.name) > 80
                or type(cycle.period) is not int or cycle.period < 1 or type(cycle.anchor) is not int):
            raise ValueError("Invalid whole-day cycle")
    if (len({c.name for c in cycles}) != len(cycles)
            or len({(c.period, c.anchor % c.period) for c in cycles}) != len(cycles)):
        raise ValueError("Use distinct control schedules and names")
    if not isinstance(observations, (tuple, list)) or not 1 <= len(observations) <= MAX_POINTS:
        raise ValueError("An explicit bounded observation list is required")
    for event in observations:
        if (not isinstance(event, Observation) or type(event.day) is not int
                or not start <= event.day < stop or not isinstance(event.source, str)
                or not event.source.strip() or len(event.source) > 500):
            raise ValueError("Every dated observation needs a source and must be inside the study")
    if len({e.day for e in observations}) != len(observations):
        raise ValueError("Consolidate same-day evidence as one observation before fitting")
    events = sorted(observations, key=lambda e: e.day)
    return dict(calendar=calendar, windows=[start, split, stop], tolerance_days=tolerance,
                verifies_history_or_causation=False,
                schedules=[dict(name=cycle.name, period=cycle.period, anchor=cycle.anchor,
                    early=_result(cycle, events, start, split, tolerance),
                    held_out=_result(cycle, events, split, stop, tolerance))
                    for cycle in cycles])
