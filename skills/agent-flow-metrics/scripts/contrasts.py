"""Paired trials, incomplete accounting, and descriptive sensitivity checks."""

from collections import Counter, defaultdict
from fractions import Fraction
from math import ceil
from statistics import median

from common import check, count, number, tag, subtotal, stamp, label as safe_label

ARMS = ("reference", "candidate")


def flag(value):
    check(type(value) is bool, "Expected a measured boolean")
    return value


def unique(rows, key):
    check(isinstance(rows, list) and rows, "Expected a nonempty array")
    result = {key(v): v for v in rows}
    check(len(result) == len(rows), "Duplicate observation")
    return result


def tally(rows):
    return {k: subtotal([v.get(k) for v in rows]) for k in ("seconds", "tokens")}


def costs(v):
    return {
        k: f(v[k])
        for k, f in (("seconds", number), ("tokens", count))
        if v.get(k) is not None
    }


def audit(rows):
    """Keep every attempt. Simulate the loss caused by two common filters."""
    by = defaultdict(list)
    unique(rows, lambda r: tag(r["attempt"]))
    for r in rows:
        by[tag(r["execution"])].append((stamp(r["at"]), r))
    early = []
    for seq in by.values():
        check(len(set(t for t, _ in seq)) == len(seq), "Ambiguous attempt order")
        early.extend(v for _, v in sorted(seq)[:-1])

    def total(a):
        return dict(n=len(a), **tally([costs(v) for v in a]))

    return dict(
        attempts=total(rows),
        executions=len(by),
        reused=sum(len(s) > 1 for s in by.values()),
        lost_if_valid_only=total([r for r in rows if not flag(r["valid"])]),
        lost_if_last_only=total(early),
    )


def differences(pairs, field):
    covered = [
        (a, b)
        for a, b in pairs
        if a.get(field) is not None and b.get(field) is not None
    ]
    if not covered:
        return {"n": 0, "total_pairs": len(pairs)}
    diff = [b[field] - a[field] for a, b in covered]
    groups = Counter()
    for (a, _), value in zip(covered, diff):
        groups[a["base"]] += value
    net = sum(diff)
    others = [net - v for v in groups.values()] if len(groups) > 1 else []
    return dict(
        n=len(diff),
        total_pairs=len(pairs),
        bases=len(groups),
        reference=sum(a[field] for a, _ in covered),
        candidate=sum(b[field] for _, b in covered),
        net=net,
        median=median(diff),
        higher=sum(x > 0 for x in diff),
        lower=sum(x < 0 for x in diff),
        ties=diff.count(0),
        excluding_one_base=dict(
            min=min(others),
            max=max(others),
            sign_flips=sum(x * net < 0 for x in others),
            hits_zero=others.count(0),
        )
        if others
        else None,
    )


def experiment(rows):
    """Rows are accepted observations. Failed or excluded attempts belong in audit."""
    arms = {k: {} for k in ARMS}
    versions = set()
    for r in rows:
        check(
            r.keys()
            <= {
                "arm",
                "base",
                "case",
                "rep",
                "seconds",
                "tokens",
                "passed",
                "artifact",
                "recheck",
            },
            "Unknown trial field",
        )
        arm = r["arm"]
        key = tag(r["case"]), count(r["rep"])
        check(
            arm in arms and key[1] > 0 and key not in arms[arm],
            "Duplicate pair key or invalid arm",
        )
        row = dict(base=tag(r["base"]), **costs(r))
        if r.get("passed") is not None:
            row["passed"] = flag(r["passed"])
        if "artifact" in r:
            art = tag(r["artifact"])
            check(art not in versions, "Repeated trial artifact")
            versions.add(art)
        if "recheck" in r:
            art = tag(r["artifact"])
            v = r["recheck"]
            check(
                tag(v["artifact"]) == art,
                "Recheck requires the original unique artifact",
            )
            check(
                set(v) == {"artifact", "suite", "failed", "independent"}
                and flag(v["independent"])
                and "passed" in row,
                "Separate recheck and original result required",
            )
            failed = v["failed"]
            check(
                isinstance(failed, list) and len(set(map(tag, failed))) == len(failed),
                "Expected distinct failed checks",
            )
            row.update(suite=tag(v["suite"]), failed=set(failed))
        check(len(row) > 1, "No observed trial measure")
        arms[arm][key] = row
    left, right = arms.values()
    keys = sorted(left.keys() & right.keys())
    check(left and right and keys, "No shared task and repetition")
    pairs = [(left[k], right[k]) for k in keys]
    check(all(a["base"] == b["base"] for a, b in pairs), "Mismatched task bases")
    summary = dict(
        pairs=len(pairs),
        bases=len({a["base"] for a, b in pairs}),
        variants=len({k for k, _ in keys}),
        unmatched=[len(d) - len(keys) for d in (left, right)],
        **{f: differences(pairs, f) for f in ("seconds", "tokens", "passed")},
    )
    tested = [(a, b) for a, b in pairs if "failed" in a and "failed" in b]
    if tested:
        check(
            all(a["suite"] == b["suite"] for a, b in tested),
            "Recheck suites differ within pair",
        )
        summary["recheck"] = dict(
            n=len(tested),
            bases=len({a["base"] for a, b in tested}),
            original=[sum(side[i]["passed"] for side in tested) for i in (0, 1)],
            independent=[sum(not side[i]["failed"] for side in tested) for i in (0, 1)],
            shared=sum(len(a["failed"] & b["failed"]) for a, b in tested),
            reference_only=sum(len(a["failed"] - b["failed"]) for a, b in tested),
            candidate_only=sum(len(b["failed"] - a["failed"]) for a, b in tested),
            changed=sum(a["failed"] != b["failed"] for a, b in tested),
        )
    return summary


def stages(rows):
    """Matched setup and downstream work. Never sum overlapping parents and children."""
    idx = unique(
        rows, lambda r: (tag(r["base"]), tag(r["phase"]), tag(r["slot"]), tag(r["arm"]))
    )
    check(
        all(k[1] in ("setup", "build") and k[-1] in ARMS for k in idx),
        "Unknown arm or phase",
    )
    bases = {k[0] for k in idx}
    phases = defaultdict(set)
    for base, phase, slot, arm in idx:
        phases[base].add(phase)
        check(
            all((base, phase, slot, x) in idx for x in ARMS),
            "Missing stage counterpart",
        )
    check(all(len(x) == 2 for x in phases.values()), "Missing setup or build phase")
    result = dict(bases=len(bases))
    for phase in ("setup", "build"):
        totals = []
        for arm in ARMS:
            seq = [v for k, v in idx.items() if k[1] == phase and k[3] == arm]
            passed = [
                int(flag(q["passed"])) if q.get("passed") is not None else None
                for q in seq
            ]
            totals.append(
                dict(
                    n=len(seq),
                    **tally([costs(v) for v in seq]),
                    passes=subtotal(passed),
                )
            )
        result[phase] = totals
    for field in ("tokens", "seconds"):
        r = [v[field] for stage in ("setup", "build") for v in result[stage]]
        if all(v["observed"] == v["total"] for v in r):
            a, b, c, d = (v["known_sum"] for v in r)
            result[field] = dict(
                setup_change=b - a,
                build_change=d - c,
                net=(b - a) + (d - c),
                batches_to_cover_setup=ceil((b - a) / (c - d))
                if b > a and c > d
                else None,
            )
        else:
            result[field] = None
    return result


def break_even(total, baseline, accepted, n):
    """Minimum integer accepts needed at fixed total work. Never infer cash."""
    if total is None or baseline is None or not accepted or not baseline:
        return None
    number(total)
    number(baseline)
    target = max(1, ceil(Fraction(str(total)) * accepted / Fraction(str(baseline))))
    return dict(required=target, feasible=target <= n)


def effort_budget(src, arms):
    a, b = arms["off"], arms["on"]
    n = a["n"]
    out = dict(
        time=break_even(b["seconds"], a["seconds"], a["k"], n),
        estimated_price=break_even(
            src["on"].get("usd"), src["off"].get("usd"), a["k"], n
        )
        if a["priced"] == b["priced"] == n
        else None,
    )
    if "unaccepted" in src:
        parts = src["unaccepted"]
        check(isinstance(parts, list), "Expected rejected work by project")
        if parts:
            unique(parts, lambda v: (tag(v["arm"]), tag(v["project"])))
        check(all(v["arm"] in ("on", "off") for v in parts), "Unexpected arm")
        for label, x in (("off", a), ("on", b)):
            selected = [v for v in parts if v["arm"] == label]
            sec = sum(number(v["seconds"]) for v in selected)
            check(
                sum(count(v["count"]) for v in selected) == n - x["k"]
                and sec <= x["seconds"]
                and all(count(v["count"]) or not v["seconds"] for v in selected),
                "Rejected totals disagree",
            )
            out[label] = dict(rejected_s=sec, accepted_s=x["seconds"] - sec)
        out["rejected_change_s"] = out["on"]["rejected_s"] - out["off"]["rejected_s"]
        out["accepted_change_s"] = out["on"]["accepted_s"] - out["off"]["accepted_s"]
    return out


def blockers(rows):
    seen = set()
    result = []
    for r in rows:
        label = safe_label(r["group"])
        k, n, h = count(r["approved"]), count(r["observations"]), number(r["hours"])
        check(0 <= k <= n and n and label not in seen, "Invalid open issue group")
        seen.add(label)
        result.append(
            dict(
                group=label,
                approvals=k,
                n=n,
                hours=h,
                hours_per_approval=h / k if k else None,
            )
        )
    check(result, "No blocker counts")
    return result


def actors(rows):
    unique(rows, lambda r: tag(r["decision"]))
    c = Counter(tag(r["actor"]) for r in rows)
    check(
        c.keys() <= {"human", "delegated", "automatic", "unknown"}, "Unrecognized actor"
    )
    return dict(
        n=len(rows), **{k: c[k] for k in ("human", "delegated", "automatic", "unknown")}
    )


def study(data):
    fields = {
        "experiments": None,
        "stages": stages,
        "attempts": audit,
        "blockers": blockers,
        "decisions": actors,
    }
    check(
        data.get("schema") == "flow.study/v1"
        and data.keys() <= fields.keys() | {"schema"}
        and len(data) > 1,
        "Unknown or empty study",
    )
    result = {}
    for key, fn in fields.items():
        if key not in data:
            continue
        if key == "experiments":
            experiments = data[key]
            check(
                isinstance(experiments, dict) and 0 < len(experiments) <= 32,
                "Expected one to 32 experiments",
            )
            result[key] = {safe_label(k): experiment(v) for k, v in experiments.items()}
        else:
            result[key] = fn(data[key])
    return dict(layout="study", insights=result)
