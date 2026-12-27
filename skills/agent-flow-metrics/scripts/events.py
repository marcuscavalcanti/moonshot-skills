"""Normalize one event per line and reconcile by original request and scope."""

from collections import Counter, defaultdict
from datetime import timedelta
import timeline
from statistics import median

from common import (
    check,
    count,
    duration_union,
    number,
    share,
    stamp,
    subtotal,
    tag,
    label,
)

TYPES = {
    "opened",
    "wait",
    "approved",
    "published",
    "discarded",
    "review",
    "attempt",
    "verify",
    "reverted",
    "reopened",
    "held",
    "abstained",
}
COSTS = {"paid", "measured", "estimated", "allocated"}
KINDS = {"run", "recovery", "work", "check"}
HORIZONS = (24, 72, 168)
ALLOWED = {
    "id",
    "type",
    "item",
    "at",
    "scope",
    "evidence",
    "cycle",
    "phase",
    "role",
    "status",
    "started_at",
    "attempt",
    "model",
    "provider",
    "planned_model",
    "effort",
    "usage",
    "cost",
    "decision",
    "expected",
    "observed",
    "parent",
    "inclusive",
    "kind",
    "before",
    "after",
    "new_evidence",
    "independent",
    "check",
    "version",
    "task_class",
    "seconds",
    "edited",
    "actor",
    "human_min",
    "origin",
    "blockers",
    "reason",
    "live_at",
}


def work(rows):
    intervals = []
    lengths = []
    tokens = []
    cost = {}
    covered = Counter()
    for row in rows:
        start, end = row.get("_start"), row.get("_at")
        seconds = row.get("seconds")
        if start and end:
            intervals.append((start, end))
            actual = (end - start).total_seconds()
            check(
                actual >= 0
                and (seconds is None or abs(number(seconds) - actual) < 0.01),
                "Inconsistent duration",
            )
            seconds = actual
        lengths.append(None if seconds is None else number(seconds))
        usage = row.get("usage") or {}
        check(
            isinstance(usage, dict)
            and set(usage) <= {"input", "output", "cache_read", "cache_write"},
            "Unsupported usage",
        )
        for key in usage:
            count(usage[key])
        tokens.append(
            count(usage["input"]) + count(usage["output"])
            if {"input", "output"} <= usage.keys()
            else None
        )
        fee = row.get("cost")
        if fee is not None:
            check(
                isinstance(fee, dict) and fee.get("kind") in COSTS, "Unknown cost basis"
            )
            if "usd" in fee:
                check(set(fee) == {"kind", "usd"}, "Ambiguous USD amount")
                currency, amount = "USD", number(fee["usd"])
            else:
                check(
                    set(fee) == {"kind", "amount", "currency"},
                    "Specify amount and currency",
                )
                currency, amount = fee["currency"], number(fee["amount"])
                check(
                    isinstance(currency, str)
                    and len(currency) == 3
                    and currency.isascii()
                    and currency.isalpha()
                    and currency.isupper(),
                    "Currency code required",
                )
            k = currency + "_" + fee["kind"]
            cost[k] = cost.get(k, 0) + amount
            covered[k] += 1
    return {
        "attempts": len(rows),
        "failed": sum(r["status"] == "failed" for r in rows),
        "cancelled": sum(r["status"] == "cancelled" for r in rows),
        "unfinished": sum(r["status"] == "unfinished" for r in rows),
        "time_s": subtotal(lengths),
        "timed_intervals": len(intervals),
        "active_s": duration_union(intervals),
        "tokens": subtotal(tokens),
        "money": {
            k: {"subtotal": round(v, 10), "observed": covered[k], "total": len(rows)}
            for k, v in cost.items()
        },
        "served_model_count": sum(bool(q.get("model")) for q in rows),
        "model_mismatches": sum(
            bool(
                q.get("model")
                and q.get("planned_model")
                and q["model"] != q["planned_model"]
            )
            for q in rows
        ),
    }


def inspect_item(seq, cut, window):
    first = seq[0]
    check(
        first["type"] == "opened" and sum(e["type"] == "opened" for e in seq) == 1,
        "One original opening per item required",
    )
    timeline.annotation(first)
    scope = first["scope"]
    check(scope in ("product", "factory"), "Unknown scope")
    category = label(first.get("task_class", "unknown"))
    state = "open"
    approval_at = None
    delivery = live = first_delivery = None
    ver = None
    accepted = False
    verified = False
    last_review = False
    discrepancy = False
    reopens = 0
    cycle_start = first["_at"]
    inactive = []
    closed = None
    actions = []
    attempts = []
    returns = []
    for e in seq[1:]:
        typ = e["type"]
        t = e["_at"]
        check(e.get("scope", scope) == scope, "Cross-scope event")
        if t:
            check(t >= first["_at"], "Event predates request")
        timeline.annotation(e)
        if typ == "wait" and e["_start"]:
            check(e["_start"] >= cycle_start, "Interval crosses a reopening")
        if typ == "attempt" and e["_start"]:
            check(
                not any(a < e["_start"] < b for a, b in inactive),
                "Attempt begins while closed",
            )
        if typ in ("held", "abstained", "discarded", "published"):
            closed = t
        if typ == "wait":
            check(
                e["_start"] >= first["_at"]
                and state
                not in (
                    "reverted",
                    "discarded",
                    "published",
                    "failed_check",
                    "held",
                    "abstained",
                ),
                "Wait outside active request",
            )
            continue
        if typ == "attempt":
            check(
                e["status"] in ("ok", "failed", "cancelled")
                or (e["status"] == "unfinished" and not t),
                "Unknown attempt status",
            )
            check(
                not e.get("_start") or e["_start"] >= first["_at"],
                "Attempt predates request",
            )
            # Work that began before the item closed can still end after it.
            check(
                state in ("open", "approved")
                or (e["_start"] < closed if e["_start"] else not t),
                "Reopen before more work",
            )
            check(e.get("kind", "work") in KINDS, "Unknown attempt kind")
            check(type(e.get("inclusive", False)) is bool, "Invalid inclusive flag")
            for k in (
                "phase",
                "role",
                "model",
                "planned_model",
                "provider",
                "effort",
                "before",
                "after",
                "parent",
            ):
                if k in e:
                    (tag if k in {"before", "after", "parent"} else label)(e[k])
            if "new_evidence" in e:
                check(type(e["new_evidence"]) is bool, "Invalid evidence flag")
            for k in ("cycle", "attempt"):
                if k in e:
                    check(count(e[k]) > 0, "Index must be positive")
            e["task_class"] = label(e.get("task_class", category))
            if "cycle" in e:
                e["cycle"] = count(e["cycle"])
            attempts.append(e)
            continue
        if typ == "reopened":
            check(
                state
                in (
                    "published",
                    "reverted",
                    "discarded",
                    "held",
                    "abstained",
                    "failed_check",
                ),
                "Unexpected reopening",
            )
            state = "open"
            inactive.append((closed, t))
            cycle_start = t
            closed = None
            reopens += 1
            accepted = verified = False
            delivery = live = None
            ver = None
            continue
        if typ in ("verify", "reverted"):
            check(
                state == "published" or (state == "failed_check" and typ == "reverted"),
                "Post-delivery evidence requires delivery",
            )
            if typ == "reverted":
                state = "reverted"
                verified = False
                continue
            check(e["check"] in ("good", "bad"), "Invalid follow-up")
            check(type(e.get("independent", False)) is bool, "Invalid verifier")
            check(e.get("version") == ver, "Verification version does not match")
            if e["check"] == "bad":
                verified = False
                state = "reverted" if e.get("decision") == "revert" else "failed_check"
            elif (
                (t - delivery) >= timedelta(hours=window)
                and e.get("independent")
                and e.get("evidence")
                and ver
            ):
                verified = True
            continue
        check(
            state
            not in (
                "published",
                "discarded",
                "reverted",
                "failed_check",
                "held",
                "abstained",
            ),
            "Terminal item needs reopening",
        )
        if typ == "review":
            check(e["decision"] in ("changes", "accept"), "Unknown decision")
            last_review = True
            if e["decision"] == "changes":
                discrepancy |= accepted
                accepted = False
                state = "open"
                returns.append(t)
        elif typ == "approved":
            check(not accepted, "Duplicate approval")
            state = "approved"
            approval_at = t
            accepted = True
        elif typ == "published":
            state = "published"
            delivery = t
            live = stamp(e["live_at"]) if e.get("live_at") else None
            check(not live or live >= t, "Live before delivery")
            first_delivery = first_delivery or t
            ver = e.get("version")
            if ver is not None:
                tag(ver)
        elif typ in ("held", "abstained", "discarded"):
            state = typ
            accepted = False
        else:
            check(False, "Unexpected transition")
    # An inclusive parent is a roll-up only. Never add it to its children.
    by_id = {e["id"]: e for e in attempts}
    parents = set()
    for e in attempts:
        if e.get("parent"):
            parent = by_id.get(e["parent"])
            check(
                parent and parent["id"] != e["id"] and "inclusive" in parent,
                "Unknown parent accounting basis",
            )
            parents.add(e["parent"])
            seen = {e["id"]}
            while parent:
                check(parent["id"] not in seen, "Cyclic parent")
                seen.add(parent["id"])
                parent = by_id.get(parent.get("parent"))
    check(
        all(not e.get("inclusive") or e["id"] in parents for e in attempts),
        "Inclusive record requires children",
    )
    leaf = [e for e in attempts if not e.get("inclusive")]
    groups = defaultdict(list)
    for e in leaf:
        key = e.get("phase"), e.get("role"), e.get("cycle", 1)
        if "attempt" in e:
            groups[key].append(count(e["attempt"]))
    gaps = 0
    for indexes in groups.values():
        check(
            len(set(indexes)) == len(indexes),
            "Repeated attempt index in the same phase, role and cycle",
        )
        gaps += max(indexes) - len(indexes)
    result = first.get("expected")
    check(result in (None, "deliver", "stop"), "Unknown expected action")
    if result:
        outcome = next(
            (
                e
                for e in reversed(seq)
                if e.get("type") in ("published", "held", "abstained", "discarded")
            ),
            None,
        )
        if (
            state in ("published", "held", "abstained", "discarded")
            and outcome
            and outcome.get("evidence")
            and outcome.get("independent") is True
        ):
            correct = (state == "published" and result == "deliver") or (
                result == "stop"
                and state in ("held", "abstained")
                and outcome.get("edited") is False
            )
            actions.append(correct)
    return dict(
        scope=scope,
        state=state,
        # A permission check on another agent is not work on the request.
        attempts=[e for e in leaf if e.get("kind") != "check"],
        checks=[e for e in leaf if e.get("kind") == "check"],
        intervals=attempts,
        clock_end=closed or cut,
        inactive=inactive,
        eligible=state == "published" and cut - delivery >= timedelta(hours=window),
        labeled=bool(result),
        observations=[r for r in seq if r["type"] not in ("wait", "attempt")],
        waits=[r for r in seq if r["type"] == "wait"],
        inclusive=len(attempts) - len(leaf),
        gaps=gaps,
        opened=first["_at"],
        delivery=delivery,
        first_delivery=first_delivery,
        live=live if live and live <= cut else None,
        approved=approval_at if accepted else None,
        verified=verified,
        actions=actions,
        reopens=reopens,
        reviews=last_review,
        returns=returns,
        approval_conflict=discrepancy,
        accepted=accepted,
    )


def horizons(items, cut):
    """Delivered within a fixed time, over every item old enough to have had it."""
    found = []
    for hours in HORIZONS:
        limit = timedelta(hours=hours)
        old = [i for i in items if cut - i["opened"] >= limit]
        done = [
            i
            for i in old
            if i["first_delivery"] and i["first_delivery"] - i["opened"] <= limit
        ]
        found.append(dict(share(len(done), len(old)), hours=hours))
    return found


def idle(items, cut):
    """Time since the last recorded turn of each open item. Silence is not abandonment."""
    waiting = [i for i in items if i["state"] in ("open", "approved")]
    known = [
        (cut - max(e["_at"] for e in i["intervals"])).total_seconds()
        for i in waiting
        if i["intervals"] and all(e["_at"] for e in i["intervals"])
    ]
    return dict(
        open=len(waiting),
        known=len(known),
        over_24h=sum(s >= 24 * 3600 for s in known),
        over_72h=sum(s >= 72 * 3600 for s in known),
        median_s=median(known) if known else None,
    )


ENDS = dict(
    published="delivered",
    reverted="undone",
    failed_check="undone",
    held="stopped",
    abstained="stopped",
    discarded="stopped",
)


def spend(items):
    """Recorded tokens by where each item stands. None when no attempt recorded any."""
    found = {}
    for name in ("delivered", "undone", "stopped", "open"):
        group = [i for i in items if ENDS.get(i["state"], "open") == name]
        totals = [work(i["attempts"])["tokens"] for i in group]
        known = [t["known_sum"] for t in totals if t["observed"]]
        calls = sum(t["total"] for t in totals)
        found[name] = dict(
            items=len(group),
            tokens=sum(known) if known or not calls else None,
            largest=max(known, default=None),
            observed=sum(t["observed"] for t in totals),
            attempts=calls,
        )
    return found


def scope_summary(items, selection, complete, cut):
    rows = [q for i in items for q in i["attempts"]]
    states = Counter(i["state"] for i in items)
    later = []
    for i in items:
        for q in i["attempts"]:
            if q.get("attempt", 1) not in (1, "1") or (
                q.get("_start") and any(t <= q["_start"] for t in i["returns"])
            ):
                later.append(q)
    assessed = [
        e
        for e in rows
        if e.get("before")
        and e.get("after")
        and "new_evidence" in e
        and e.get("evidence")
    ]
    stalled = [
        e for e in assessed if e["before"] == e["after"] and not e["new_evidence"]
    ]
    grouped = {}
    for field in ("phase", "role", "model", "effort", "task_class"):
        groups = defaultdict(list)
        for q in rows:
            groups[q.get(field, "unknown")].append(q)
        grouped[field] = {k: work(v) for k, v in sorted(groups.items())}
    routes = defaultdict(list)
    for r in rows:
        routes[
            tuple(
                r.get(f, "unknown") for f in ("task_class", "phase", "model", "effort")
            )
        ].append(r)
    published = [i for i in items if i["state"] == "published"]
    shipped = [i for i in published if i["live"]]
    live = [(i["live"] - i["delivery"]).total_seconds() for i in shipped]
    checks = [q for i in items for q in i["checks"]]
    post_approval = [
        (i["delivery"] - i["approved"]).total_seconds()
        for i in published
        if i["approved"]
    ]
    lead = [(i["delivery"] - i["opened"]).total_seconds() for i in published]
    decisions = [x for i in items for x in i["actions"]]
    n = len(items)
    timing = work(rows)
    timing["active_s"] = duration_union(
        [
            (r["_start"], r["_at"])
            for i in items
            for r in i["intervals"]
            if r["_start"] and r["_at"]
        ]
    )
    blocked = [r for r in rows if r["status"] == "failed"]
    return dict(
        items=n,
        timeline=timeline.summarize(items),
        states=dict(states),
        delivered_within=horizons(items, cut),
        idle=idle(items, cut),
        tokens_by_end=spend(items),
        live=dict(
            share(len(live), len(published)),
            median_s=median(live) if live else None,
            longest_s=max(live, default=None),
            total_s=sum(live) if live else None,
            before_s=sum((i["delivery"] - i["opened"]).total_seconds() for i in shipped)
            if live
            else None,
        ),
        checks=work(checks),
        completion=share(len(published), n)
        if selection == "all-starts" and complete
        else None,
        eligible_after_window=sum(i["eligible"] for i in published),
        too_recent=sum(not i["eligible"] for i in published),
        verified_after_window=sum(i["verified"] for i in published),
        review_items=sum(i["reviews"] for i in items),
        returned_items=sum(bool(i["returns"]) for i in items),
        post_approval_conflicts=sum(i["approval_conflict"] for i in items),
        published_without_approval=sum(not i["accepted"] for i in published),
        approved_waiting=states["approved"],
        reopens=sum(i["reopens"] for i in items),
        inclusive_excluded=sum(i["inclusive"] for i in items),
        index_gaps=sum(i["gaps"] for i in items),
        attempts=timing,
        failed_work=work(blocked),
        by=grouped,
        routes=[
            dict(task_class=k[0], phase=k[1], model=k[2], effort=k[3], work=work(v))
            for k, v in sorted(routes.items())
        ],
        repeat_or_after_changes=work(later),
        progress_observed=len(assessed),
        stall_signals=work(stalled) if assessed else None,
        restarts=sum(
            max(0, sum(e.get("kind") == "run" for e in i["attempts"]) - 1)
            for i in items
        ),
        recoveries=sum(e.get("kind") == "recovery" for e in rows),
        labeled_items=sum(i["labeled"] for i in items),
        unscored_labels=sum(i["labeled"] for i in items) - len(decisions),
        decision_accuracy=share(sum(decisions), len(decisions)),
        approved_then_published=len(post_approval),
        median_after_approval_s=median(post_approval) if post_approval else None,
        median_to_delivery_s=median(lead) if lead else None,
    )


def measure(events, cut, selection="unknown", expected=None, window=168, starts=None):
    check(selection in ("all-starts", "published-only", "unknown"), "Unknown selection")
    check(0 < window <= 87840, "Follow-up window out of range")
    seen = set()
    streams = defaultdict(list)
    later = 0
    for pos, source in enumerate(events):
        e = dict(source)
        check(set(e) <= ALLOWED and e.get("type") in TYPES, "Unsupported event fields")
        check(tag(e["id"]) not in seen, "Duplicate event ID")
        seen.add(e["id"])
        t = stamp(e["at"]) if e.get("at") else None
        check(t or e["type"] == "attempt", "Timestamp required outside attempts")
        e["_at"] = t
        if "independent" in e:
            check(type(e["independent"]) is bool, "Invalid verifier")
        if e.get("evidence"):
            tag(e["evidence"])
        e["_start"] = stamp(e["started_at"]) if e.get("started_at") else None
        if t and t > cut:
            later += 1
            continue
        check(not e["_start"] or e["_start"] <= cut, "Attempt starts after cutoff")
        streams[tag(e["item"])].append((t or cut, pos, e))
    check(streams, "No cases at cutoff")
    items = [
        inspect_item([r[2] for r in sorted(seq)], cut, window)
        for seq in streams.values()
    ]
    # Permission checks have their own total and never settle this one.
    recorded = sum(len(i["attempts"]) for i in items)
    if expected is not None:
        expected = count(expected)
        check(expected >= recorded, "More exclusive attempts than declared")
    missing = expected - recorded if expected is not None else None
    gaps = sum(i["gaps"] for i in items)
    if starts is not None:
        check(count(starts) >= len(items), "More items than declared starts")
    omitted = count(starts) - len(items) if starts is not None else None
    complete = missing == 0 and not gaps and omitted == 0
    result = dict(
        expected_starts=starts,
        missing_starts=omitted,
        observed_starts=len(items),
        selection=selection,
        cut=cut.isoformat(),
        window_h=window,
        observed_attempts=recorded,
        expected_attempts=expected,
        missing_attempts=missing,
        attempt_index_gaps=gaps,
        excluded_after_cut=later,
        wait_events=sum(len(i["waits"]) for i in items),
        source_reconciled=complete,
        scopes={
            s: scope_summary(
                [i for i in items if i["scope"] == s], selection, complete, cut
            )
            for s in ("product", "factory")
            if any(i["scope"] == s for i in items)
        },
    )
    for v in result["scopes"].values():
        n = v["verified_after_window"]
        all_checked = n == v["timeline"]["deliveries"] and not any(
            v["states"].get(k) for k in ("open", "approved")
        )
        effort = v["attempts"]
        per = {}
        for k in ("tokens", "time_s"):
            sub = effort[k]
            per[k] = (
                sub["known_sum"] / n
                if (
                    n
                    and all_checked
                    and complete
                    and starts is not None
                    and selection == "all-starts"
                    and sub["observed"] == sub["total"]
                    and sub["total"]
                )
                else None
            )
        v["work_per_verified"] = per
    result["priority"], result["provisional"] = timeline.priority(result)
    return result
