"""Elapsed time partition per request. Silence in a trace is never labeled waiting."""

from collections import Counter, defaultdict
from statistics import median
from common import check, count, number, stamp, tag, label

REASONS = {
    "person",
    "queue",
    "provider",
    "ci",
    "capacity",
    "paused",
    "next_step",
    "other",
}
CAUSES = {"request", "evaluation", "tool", "context", "model", "environment", "unknown"}
ACTORS = {"human", "automatic", "delegated", "unknown"}


def annotation(e):
    t = e["type"]
    if t == "wait":
        check(
            e["_start"]
            and e["_at"]
            and e["_start"] < e["_at"]
            and e.get("evidence")
            and e.get("reason") in REASONS,
            "Wait needs an evidenced interval and cause",
        )
    if "origin" in e:
        check(
            t in ("attempt", "review")
            and e["origin"] in CAUSES
            and e.get("evidence")
            and (
                e.get("status") == "failed"
                if t == "attempt"
                else e.get("decision") == "changes"
            ),
            "Failure attribution needs evidence",
        )
    if "blockers" in e:
        b = e["blockers"]
        check(
            t == "review"
            and isinstance(b, list)
            and len(set(map(tag, b))) == len(b)
            and e.get("evidence")
            and (not b or e["decision"] == "changes"),
            "Invalid blocker snapshot",
        )
    if "actor" in e or "human_min" in e:
        check(
            t in ("review", "approved", "published", "held", "discarded", "abstained")
            and e["actor"] in ACTORS
            and e.get("evidence"),
            "Invalid actor evidence",
        )
        if "human_min" in e:
            check(e["actor"] == "human", "Human minutes require human actor")
            number(e["human_min"])


def partition(item):
    start, end = item["opened"], item["clock_end"]
    attempts = item["intervals"]
    # An absent start could conceal work anywhere. Do not impute its length.
    if item["gaps"] or any(not r["_start"] or not r["_at"] for r in attempts):
        return None
    # Work can outlast the delivery it began before. Only the open part counts here.
    closings = sorted([a for a, _ in item["inactive"]] + [end])
    work = [
        dict(e, _at=min([e["_at"], *(c for c in closings if c > e["_start"])]))
        for e in attempts
    ]
    earliest = min((r["_start"] for r in work), default=end)
    latest = max((r["_at"] for r in work), default=end)
    boundaries = defaultdict(Counter)
    boundaries[start]
    boundaries[end]
    # What stands on each side of a gap: the last event before it, the first after it.
    names, first, last = {}, {}, {}
    for e in work + item["waits"]:
        names[e["_start"]] = names[e["_at"]] = (
            "turn" if e["type"] == "attempt" else "wait"
        )
    for e in item["observations"]:
        if e["_at"] <= end:
            boundaries[e["_at"]]
            first.setdefault(e["_at"], e["type"])
            last[e["_at"]] = e["type"]
    first, last = {end: "cutoff"} | first | names, last | names
    for e in work + item["waits"]:
        a, b = e["_start"], e["_at"]
        check(start <= a <= b <= end, "Interval outside delivery")
        label = "active" if e["type"] == "attempt" else e["reason"]
        boundaries[a][label] += 1
        boundaries[b][label] -= 1
    for a, b in item["inactive"]:
        boundaries[a]["closed"] += 1
        boundaries[b]["closed"] -= 1
    if item["approved"]:
        boundaries[item["approved"]]
    running = Counter()
    previous = start
    sums = Counter()
    for at, events in sorted(boundaries.items()):
        length = (at - previous).total_seconds()
        kinds = {k for k, v in running.items() if v > 0}
        handoff = (
            "before_work"
            if previous < earliest
            else "after_work"
            if previous >= latest
            else "between"
        )
        if "closed" in kinds:
            check(kinds == {"closed"}, "Interval overlaps closed request")
            sums["closed_between_cycles"] += length
        elif "active" in kinds:
            sums["active"] += length
            if len(kinds) > 1:
                sums["work_wait_overlap"] += length
        elif kinds:
            sums["wait"] += length
            sums["wait_" + handoff] += length
            sums[next(iter(kinds)) if len(kinds) == 1 else "multiple"] += length
        else:
            sums["unknown"] += length
            sums["unknown_" + handoff] += length
            sums[last[previous], first[at]] += length
            if item["approved"] and previous >= item["approved"]:
                sums["unknown_after_approval"] += length
        running.update(events)
        previous = at
    sums["elapsed"] = (end - start).total_seconds()
    check(
        abs(
            sums["elapsed"]
            - sums["active"]
            - sums["wait"]
            - sums["unknown"]
            - sums["closed_between_cycles"]
        )
        < 0.001,
        "Time partition mismatch",
    )
    return sums


def concurrent_time(items):
    """Keep additive request time distinct from the union of lifecycle intervals."""
    edges = defaultdict(Counter)
    for item in items:
        edges[item["opened"]]["span"] += 1
        edges[item["clock_end"]]["span"] -= 1
        for a, b in item["inactive"]:
            edges[a]["closed"] += 1
            edges[b]["closed"] -= 1
    span = closed = 0
    total = union = overlap = gaps = 0.0
    last = None
    for at, delta in sorted(edges.items()):
        if last is not None:
            seconds = (at - last).total_seconds()
            total += span * seconds
            union += seconds if span else 0
            gaps += closed * seconds
            if span > closed:
                overlap += closed * seconds
        span += delta["span"]
        closed += delta["closed"]
        check(0 <= closed <= span, "Invalid lifecycle overlap")
        last = at
    return dict(
        request_s=total,
        wall_union_s=union,
        closed_request_s=gaps,
        closed_with_other_open_s=overlap,
    )


def recorded(group):
    """Whether anyone recorded a wait for these requests. Zero alone proves nothing."""
    if "with_waits" in group:
        return bool(group["with_waits"])
    # Metrics from an earlier version. Only a positive interval shows a record.
    z = group["seconds"]
    return bool(z.get("wait") or z.get("work_wait_overlap"))


def neighbours(clocks):
    """Unexplained time by the events on each side, with how many requests have it."""
    seconds, requests = Counter(), Counter()
    for clock in clocks:
        for pair in [k for k in clock if isinstance(k, tuple) and clock[k]]:
            seconds[pair] += clock[pair]
            requests[pair] += 1
    return [
        dict(after=a, before=b, seconds=s, requests=requests[a, b])
        for (a, b), s in sorted(seconds.items(), key=lambda g: (-g[1], g[0]))
    ]


def summarize(items):
    delivered = [i for i in items if i["state"] == "published"]
    clocks = {"delivered": [], "open": [], "stopped": []}
    counts, noted, untimed = Counter(), Counter(), Counter()
    for item in items:
        group = (
            "delivered"
            if item["state"] == "published"
            else "open"
            if item["state"] in ("open", "approved")
            else "stopped"
        )
        counts[group] += 1
        p = partition(item)
        if p is not None:
            clocks[group].append(p)
            noted[group] += bool(item["waits"])
        else:
            untimed[group] += bool(item["waits"])
    keys = sorted(
        REASONS
        | {
            "active",
            "closed_between_cycles",
            "wait",
            "elapsed",
            "unknown",
            "multiple",
            "unknown_after_approval",
            "unknown_before_work",
            "unknown_between",
            "unknown_after_work",
            "wait_before_work",
            "wait_between",
            "wait_after_work",
            "work_wait_overlap",
        }
    )
    cohorts = {
        k: dict(
            items=counts[k],
            timed=len(values),
            gaps=neighbours(values),
            with_waits=noted[k],
            with_waits_untimed=untimed[k],
            wait_requests={
                name: sum(p[name] > 0 for p in values)
                for name in sorted(REASONS | {"multiple"})
                if any(p[name] for p in values)
            },
            largest_person_per_request_s=max(
                (p["person"] for p in values), default=None
            ),
            seconds={
                name: sum(p[name] for p in values) if values else None for name in keys
            },
        )
        for k, values in clocks.items()
    }
    clocks = clocks["delivered"]
    totals = cohorts["delivered"]["seconds"]
    seq = [e for item in items for e in item["observations"]]
    actors = Counter(
        e.get("actor", "unknown")
        for e in seq
        if e["type"]
        in ("review", "approved", "published", "held", "discarded", "abstained")
    )
    mins = [number(e["human_min"]) for e in seq if "human_min" in e]
    causes = Counter(
        e.get("origin", "unknown")
        for item in items
        for e in item["attempts"] + item["observations"]
        if (e["type"] == "review" and e["decision"] == "changes")
        or (e["type"] == "attempt" and e["status"] == "failed")
    )
    changes = Counter()
    for item in items:
        prev = None
        for e in item["observations"]:
            if e["type"] == "reopened":
                prev = None
            if e["type"] != "review":
                continue
            if "blockers" not in e:
                prev = None
                changes["unknown"] += 1
                continue
            new = set(e["blockers"])
            # Two reviews without blockers have nothing to compare.
            if prev or (prev is not None and new):
                changes["comparisons"] += 1
                changes["retained"] += len(prev & new)
                changes["introduced"] += len(new - prev)
                changes["cleared"] += len(prev - new)
                if prev == new:
                    changes["identical"] += 1
                elif len(new) == len(prev):
                    changes["churn"] += 1
                elif len(new) < len(prev):
                    changes["shrinking"] += 1
                else:
                    changes["growing"] += 1
            prev = new
    return dict(
        concurrency=concurrent_time(delivered) if delivered else None,
        cohorts=cohorts,
        deliveries=len(delivered),
        timed=len(clocks),
        seconds=totals,
        median_elapsed_s=median(q["elapsed"] for q in clocks) if clocks else None,
        actors={k: actors[k] for k in sorted(ACTORS)},
        human_min=sum(mins) if mins else None,
        timed_human_actions=len(mins),
        failure_origins=dict(causes),
        blockers=dict(changes),
    )


def priority(d):
    """The first check to run, and what the records suggest while they are incomplete."""
    found = finding(d)
    groups = [
        g for r in d["scopes"].values() for g in r["timeline"]["cohorts"].values()
    ]
    if not d["source_reconciled"] or d.get("missing_starts") or d["attempt_index_gaps"]:
        first = "coverage"
    elif found != "quality" and any(g["items"] > g["timed"] for g in groups):
        first = "timing"
    else:
        return found, None
    return first, None if found == "instrument" else found


def dominant(d, kind):
    """Groups of timed requests where unexplained time or waits outweigh the work."""
    found = []
    for scope, r in d["scopes"].items():
        for name, g in r["timeline"]["cohorts"].items():
            s = g["seconds"]
            if not g["timed"]:
                continue
            if kind == "wait":
                holds = s["wait"] > s["active"]
            else:
                holds = s["unknown"] and s["unknown"] >= max(s["active"], s["wait"])
            if holds:
                found.append((scope, name))
    return found


SIGNS = dict(
    quality=lambda r: r["states"].get("failed_check") or r["states"].get("reverted"),
    unexplained=None,
    wait=None,
    rework=lambda r: (
        r["timeline"]["blockers"].get("churn")
        or r["timeline"]["blockers"].get("identical")
        or (r["stall_signals"] or {}).get("attempts")
    ),
    followup=lambda r: r["eligible_after_window"] > r["verified_after_window"],
    queue=lambda r: r["approved_waiting"],
    failure=lambda r: r["attempts"]["failed"],
)


def where(d, kind):
    """Scopes, with the group for findings about time, where a finding holds."""
    if not SIGNS[kind]:
        return dominant(d, kind)
    return [(scope, None) for scope, r in d["scopes"].items() if SIGNS[kind](r)]


def finding(d):
    return next((kind for kind in SIGNS if where(d, kind)), "instrument")


def trends(rows):
    """Compare a tower only with its own previous window within the same work stratum."""
    fields = {
        "team",
        "kind",
        "from",
        "to",
        "starts",
        "covered",
        "eligible",
        "exposed",
        "delivered",
        "followed",
        "durable",
        "capacity_days",
        "human_min",
    }
    grouped = defaultdict(list)
    for r in rows:
        check(set(r) == fields, "Unexpected trend columns")
        a, b = stamp(r["from"]), stamp(r["to"])
        m = {
            k: count(r[k])
            for k in fields
            - {"team", "kind", "from", "to", "capacity_days", "human_min"}
        }
        check(
            a < b
            and m["durable"]
            <= m["followed"]
            <= m["delivered"]
            <= m["covered"]
            <= m["starts"]
            and m["exposed"] <= m["eligible"] <= m["covered"],
            "Invalid trend counts",
        )
        cap = number(r["capacity_days"])
        check(cap > 0, "Expected positive staffed days")
        complete = (
            m["starts"] == m["covered"]
            and m["delivered"] == m["followed"]
            and m["starts"] > 0
        )
        m.update(
            start=a.isoformat(),
            end=b.isoformat(),
            capacity_days=cap,
            complete=complete,
            adoption=m["exposed"] / m["eligible"] if m["eligible"] else None,
            durable_per_day=m["durable"] / cap if complete else None,
            human_min=number(r["human_min"]) if r["human_min"] != "" else None,
        )
        grouped[label(r["team"]), label(r["kind"])].append((a, b, m))
    result = []
    for (team, kind), seq in sorted(grouped.items()):
        seq.sort(key=lambda v: v[0])
        check(len(seq) >= 2, "Two windows per team and work class required")
        for (a, b, x), (c, d, y) in zip(seq, seq[1:]):
            check(
                b <= c and (b - a) == (d - c),
                "Windows must be disjoint and equal in length",
            )

            def delta(k, x=x, y=y):
                return (
                    y[k] - x[k]
                    if x[k] is not None
                    and y[k] is not None
                    and x["complete"]
                    and y["complete"]
                    else None
                )

            result.append(
                dict(
                    team=team,
                    kind=kind,
                    previous=x,
                    current=y,
                    durable_per_day_change=delta("durable_per_day"),
                    exposure_change=delta("adoption"),
                    human_min_change=delta("human_min"),
                )
            )
    check(result, "No paired windows")
    return dict(comparisons=result)
