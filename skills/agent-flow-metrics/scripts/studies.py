"""Descriptive, paired analyses with explicit limits on economic claims."""

import math
from collections import Counter, defaultdict
from statistics import mean, median

from reach import review_orders
from common import check, count, number, share, stamp, subtotal, tag


def wilson(k, n):
    if not n:
        return None
    z = 1.959963984540054
    p = k / n
    center = (p + z * z / (2 * n)) / (1 + z * z / n)
    radius = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [max(0, center - radius), min(1, center + radius)]


def reviews(rows):
    seen = set()
    known = {}
    stats = Counter()
    cluster = defaultdict(list)
    for r in rows:
        check(
            {"base", "case", "rep", "truth", "first", "second"}
            <= set(r)
            <= {
                "base",
                "case",
                "rep",
                "truth",
                "first",
                "second",
                "first_seconds",
                "second_seconds",
                "first_tokens",
                "second_tokens",
            },
            "Review columns differ from contract",
        )
        key = (tag(r["base"]), tag(r["case"]), count(r["rep"]))
        check(key not in seen and key[2] > 0, "Duplicate or invalid repeat")
        seen.add(key)
        truth = r["truth"]
        check(truth in ("clean", "defect", "unknown"), "Unsupported label")
        if truth != "unknown":
            check(
                known.setdefault(key[:2], truth) == truth,
                "Conflicting truth on same version",
            )
        a, b = r["first"], r["second"]
        for ans in [a, b]:
            check(
                ans in ("hit", "other", "flag", "pass", "missing"),
                "Unsupported reviewer action",
            )
            check(
                ans not in ("hit", "other") or truth == "defect",
                "A diagnostic claim needs independent confirmation",
            )
        if "missing" in (a, b):
            continue
        stats["pairs"] += 1
        stats["agree"] += (a == "pass") == (b == "pass")
        if truth == "clean":
            stats["controls"] += 1
            stats["alarms"] += (a, b) != ("pass", "pass")
            stats["added_alarms"] += a == "pass" and b != "pass"
            cluster["controls"].append((r["base"], (a, b) != ("pass", "pass")))
        if truth != "defect":
            continue
        stats["defects"] += 1
        stats["blocked"] += (a, b) != ("pass", "pass")
        if "flag" in (a, b):
            continue
        stats["verified"] += 1
        stats["first"] += a == "hit"
        stats["second"] += b == "hit"
        stats["overlap"] += a == b == "hit"
        stats["added"] += a != "hit" and b == "hit"
        stats["veto"] += a == "pass" and b == "hit"
        cluster["added"].append((r["base"], a != "hit" and b == "hit"))
    check(seen, "No decisions")
    out = {}
    for field, pairs in cluster.items():
        by = defaultdict(list)
        for k, v in pairs:
            by[k].append(v)
        # Separate estimand: did at least one observed variant trigger per base?
        k = sum(any(v) for v in by.values())
        out[field] = {"any_per_base": share(k, len(by)), "wilson95": wilson(k, len(by))}
    v = stats["verified"]
    return dict(
        raw=len(seen),
        base_count=len({k[0] for k in seen}),
        unpaired=len(seen) - stats["pairs"],
        agreement=share(stats["agree"], stats["pairs"]),
        blocked=share(stats["blocked"], stats["defects"]),
        reasons_missing=stats["defects"] - v,
        first=share(stats["first"], v),
        second=share(stats["second"], v),
        both=share(stats["overlap"], v),
        either=share(stats["first"] + stats["added"], v),
        extra_diagnoses=share(stats["added"], v),
        extra_correct_veto=share(stats["veto"], v),
        any_alarm=share(stats["alarms"], stats["controls"]),
        extra_alarms=share(stats["added_alarms"], stats["controls"]),
        grouped=out,
        order=review_orders(rows),
    )


def ranks(values):
    order = sorted(range(len(values)), key=values.__getitem__)
    a = [None] * len(order)
    i = 0
    while i < len(order):
        j = i + 1
        while j < len(order) and values[order[i]] == values[order[j]]:
            j += 1
        for k in order[i:j]:
            a[k] = (i + j + 1) / 2
        i = j
    return a


def association(rows):
    groups = defaultdict(list)
    seen = set()
    for r in rows:
        check(
            set(r) == {"team", "segment", "signal", "delivery"},
            "Expected one fixed period and a row per team",
        )
        check(tag(r["team"]) not in seen, "Repeated team")
        seen.add(r["team"])
        groups[tag(r["segment"])].append((number(r["signal"]), number(r["delivery"])))

    def rank_corr(pairs):
        n = len(pairs)
        ans = {"n": n, "rho": None, "small": n < 10}
        if n < 4:
            return ans
        x, y = (ranks(v) for v in zip(*pairs))
        c = (n + 1) / 2
        norm = math.sqrt(sum((u - c) ** 2 for u in x) * sum((u - c) ** 2 for u in y))
        ans["rho"] = (
            sum((u - c) * (v - c) for u, v in zip(x, y)) / norm if norm else None
        )
        return ans

    overall = rank_corr([p for group in groups.values() for p in group])
    parts = {k: rank_corr(v) for k, v in sorted(groups.items())}
    reversal = bool(overall["rho"]) and all(
        r["rho"] and r["rho"] * overall["rho"] < 0 for r in parts.values()
    )
    return dict(overall=overall, segments=parts, reversal=reversal)


def count_summary(rs):
    timed = [
        r["elapsed_min"]
        for r in rs
        if r["state"] == "delivered" and r["elapsed_min"] is not None
    ]
    verified = [r for r in rs if r["qualified"]]
    acted = [r for r in rs if r["correct"] is not None]
    total = sum(r["state"] == "delivered" for r in rs)
    first = [r["first_pass"] for r in rs if r["first_pass"] is not None]
    tests = [r for r in rs if r["failures"] is not None]
    cost_groups = defaultdict(list)
    for r in rs:
        if r["cost"] is not None:
            cost_groups[
                (r["currency"] or "unknown") + "_" + (r["cost_kind"] or "unknown")
            ].append(r["cost"])
    progress = [r for r in rs if r["stalls"] is not None and r.get("progress_ref")]
    return dict(
        n=len(rs),
        open_issues={
            str(k): dict(
                cases=len(v),
                delivered=sum(r["state"] == "delivered" for r in v),
                elapsed_min=subtotal([r["elapsed_min"] for r in v]),
            )
            for k in (0, 1, 2, "3+", "unknown")
            if (
                v := [
                    r
                    for r in rs
                    if (
                        "unknown"
                        if r["open_issues"] is None
                        else "3+"
                        if r["open_issues"] >= 3
                        else r["open_issues"]
                    )
                    == k
                ]
            )
        },
        delivered=total,
        states=dict(Counter(r["state"] for r in rs)),
        qualified=len(verified),
        good=sum(r["check"] == "good" for r in verified),
        first_pass=share(sum(first), len(first)),
        failures=share(
            sum(r["failures"] for r in tests), sum(r["tests"] for r in tests)
        ),
        test_coverage=len(tests),
        decision=share(sum(r["correct"] for r in acted), len(acted)),
        median_elapsed_min=median(timed) if timed else None,
        timed_deliveries=len(timed),
        progress_coverage=len(progress),
        transitions_checked=sum(max(0, r["rounds"] - 1) for r in progress)
        if progress
        else None,
        reported_stalls=sum(r["stalls"] for r in progress) if progress else None,
        human_minutes=subtotal([r["human_min"] for r in rs]),
        tokens=subtotal([r["tokens"] for r in rs]),
        cost={
            k: dict(subtotal=round(math.fsum(v), 8), coverage=len(v), n=len(rs))
            for k, v in cost_groups.items()
        },
        repeat_cases=[
            {"case": r["case"], "stalls": r["stalls"], "kind": r["kind"]}
            for r in sorted(progress, key=lambda x: (-x["stalls"], x["case"]))[:5]
            if r["stalls"]
        ],
    )


def parse_cases(rows, cut, window):
    fields = {"case", "flow", "kind", "state"}
    numeric = {"elapsed_min", "human_min", "cost", "stall_cost"}
    counts = {
        "rounds",
        "stalls",
        "tests",
        "failures",
        "tokens",
        "open_issues",
        "first_pass",
    }
    optional = {
        "check",
        "delivery_at",
        "checked_at",
        "check_ref",
        "verifier",
        "progress_ref",
        "expected",
        "observed",
        "decision_ref",
        "currency",
        "cost_kind",
        "cost_ref",
        "reviewer",
        "cohort",
        "base",
        "edited",
    }
    seen = set()
    for raw in rows:
        check(
            fields <= set(raw) <= fields | numeric | counts | optional,
            "Unexpected or missing case column",
        )
        r = {k: raw.get(k) or None for k in fields | optional | numeric | counts}
        for k in fields | optional - {"delivery_at", "checked_at"}:
            if r[k] is not None:
                tag(r[k])
        check(all(r[k] for k in fields), "Missing case identifier")
        key = r["flow"], r["case"]
        check(key not in seen, "Duplicate case in flow")
        seen.add(key)
        check(
            r["state"]
            in ("open", "dropped", "held", "delivered", "reverted", "abstained"),
            "Unknown case state",
        )
        check(r["check"] in (None, "good", "bad", "unknown"), "Unknown quality label")
        check(
            r["cost_kind"] in (None, "measured", "paid", "estimated", "allocated"),
            "Unknown cost basis",
        )
        if r["currency"]:
            check(
                len(r["currency"]) == 3
                and r["currency"].isupper()
                and r["currency"].isalpha(),
                "Expected currency code",
            )
        for k in numeric | counts:
            if r[k] is not None:
                r[k] = (number if k in numeric else count)(r[k])
        for part, whole in [
            ("stalls", "rounds"),
            ("failures", "tests"),
            ("stall_cost", "cost"),
        ]:
            if r[part] is not None:
                check(
                    r[whole] is not None and r[part] <= r[whole], "Inconsistent parts"
                )
        check(
            r["stalls"] is None or r["stalls"] <= max(0, r["rounds"] - 1),
            "Too many stalls",
        )
        check(r["first_pass"] in (None, 0, 1), "Invalid first-pass outcome")
        for k in ["expected", "observed"]:
            check(r[k] in (None, "deliver", "stop"), "Unknown decision")
        check(r["edited"] in (None, "yes", "no"), "Unknown edit flag")
        r["correct"] = None
        if (
            r["expected"]
            and r["observed"]
            and r["decision_ref"]
            and r["verifier"] == "independent"
        ):
            if r["expected"] != r["observed"]:
                r["correct"] = False
            elif r["observed"] == "stop":
                if r["edited"] is not None:
                    r["correct"] = r["edited"] == "no" and r["state"] in (
                        "abstained",
                        "held",
                    )
            else:
                r["correct"] = r["state"] == "delivered"
        r["qualified"] = False
        d = stamp(r["delivery_at"]) if r["delivery_at"] else None
        v = stamp(r["checked_at"]) if r["checked_at"] else None
        check(not d or d <= cut, "Delivery beyond cutoff")
        check(not v or (d and d <= v <= cut), "Check outside observation period")
        if d and v and r["state"] == "delivered" and r["check"] in ("good", "bad"):
            r["qualified"] = bool(
                r["check_ref"]
                and r["verifier"] == "independent"
                and (r["check"] == "bad" or (v - d).total_seconds() >= 3600 * window)
            )
        r["base"] = r["base"] or r["case"]
        yield r


def compare(a, b, policy):
    common = sorted(a.keys() & b.keys())
    matched = [
        k
        for k in common
        if a[k]["kind"] == b[k]["kind"] and a[k]["base"] == b[k]["base"]
    ]
    result = dict(
        reference=len(a),
        alternative=len(b),
        matched=len(matched),
        excluded=len(a) + len(b) - 2 * len(matched),
        bases=len({a[k]["base"] for k in matched}),
        cash_roi=None,
        by_kind={},
        cash_delta=None,
    )

    def good(x):
        return x["qualified"] and x["check"] == "good"

    complete = [k for k in matched if all(g[k]["qualified"] for g in (a, b))]
    result["quality_pairs"] = len(complete)
    result["paired_by_kind"] = {}
    for kind in sorted({a[k]["kind"] for k in matched}):
        within = [k for k in complete if a[k]["kind"] == kind]
        result["paired_by_kind"][kind] = dict(
            matched=sum(a[k]["kind"] == kind for k in matched),
            checked=len(within),
            reference_only=sum(good(a[k]) and not good(b[k]) for k in within),
            alternative_only=sum(good(b[k]) and not good(a[k]) for k in within),
            both_good=sum(good(a[k]) and good(b[k]) for k in within),
        )
    result["reference_only"] = sum(good(a[k]) and not good(b[k]) for k in complete)
    result["alternative_only"] = sum(good(b[k]) and not good(a[k]) for k in complete)
    timed = [
        k
        for k in complete
        if all(good(g[k]) and g[k]["elapsed_min"] is not None for g in (a, b))
    ]
    result["timed_good_pairs"] = len(timed)
    result["mean_minutes_saved"] = (
        mean(a[k]["elapsed_min"] - b[k]["elapsed_min"] for k in timed)
        if timed
        else None
    )
    both = [g[k] for g in (a, b) for k in matched]
    result["human_minutes_saved"] = (
        sum(a[k]["human_min"] - b[k]["human_min"] for k in matched)
        if matched and all(x["human_min"] is not None for x in both)
        else None
    )
    basis = {(x["currency"], x["cost_kind"]) for x in both}
    comparable = (
        len(basis) == 1
        and all(next(iter(basis)))
        and all(x["cost"] is not None for x in both)
    )
    result["basis"] = list(next(iter(basis))) if comparable else None
    if comparable:
        for kind in sorted({a[k]["kind"] for k in matched}):
            keys = [k for k in matched if a[k]["kind"] == kind]
            result["by_kind"][kind] = dict(
                n=len(keys),
                saving=round(math.fsum(a[k]["cost"] - b[k]["cost"] for k in keys), 8),
            )
    unchanged = bool(matched) and all(
        a[k]["reviewer"]
        and a[k]["reviewer"] == b[k]["reviewer"]
        and a[k]["cohort"]
        and a[k]["cohort"] == b[k]["cohort"]
        for k in matched
    )
    result["consistent_protocol"] = unchanged
    result["quality_margin_pp"] = policy.get("quality_margin_pp")
    if result["quality_margin_pp"] is not None:
        check(number(result["quality_margin_pp"]) <= 100, "Invalid predeclared margin")
    result["small_sample"] = result["bases"] < 10
    result["quality_delta_pp"] = (
        (100 * (result["alternative_only"] - result["reference_only"]) / len(complete))
        if complete
        else None
    )
    result["outside_margin"] = None
    if (
        result["quality_margin_pp"] is not None
        and unchanged
        and len(complete) == len(matched)
        and not result["excluded"]
    ):
        result["outside_margin"] = result["quality_delta_pp"] < -number(
            result["quality_margin_pp"]
        )
    # A cash ledger is independent of quality qualification. Include adverse outcomes.
    sufficient = (
        comparable
        and result["basis"][1] == "paid"
        and all(x["cost_ref"] for x in both)
        and len({x["cost_ref"] for x in both}) == len(both)
        and not result["excluded"]
        and policy.get("same_horizon") is True
        and policy.get("all_cases") is True
        and result["basis"][0] == policy.get("currency")
        and policy.get("horizon")
        and policy.get("cost_scope") == "all_in"
    )
    if sufficient:
        result["operating_cost"] = [
            round(math.fsum(arm[k]["cost"] for k in matched), 8) for arm in (a, b)
        ]
        result["cash_delta"] = round(
            math.fsum(v["saving"] for v in result["by_kind"].values()), 8
        )
        if (
            policy.get("investment") is not None
            and policy.get("investment_ref")
            and policy.get("benefit_ref")
            and policy.get("net_incremental_benefit") is not None
            and len(
                {policy["investment_ref"], policy["benefit_ref"]}
                | {x["cost_ref"] for x in both}
            )
            == len(both) + 2
        ):
            tag(policy["investment_ref"])
            tag(policy["benefit_ref"])
            inv = number(policy["investment"])
            check(inv > 0, "Positive investment required")
            check(
                type(policy["net_incremental_benefit"]) in (int, float),
                "Invalid benefit",
            )
            additional = float(policy["net_incremental_benefit"])
            check(
                math.isfinite(additional) and abs(additional) <= 10**15,
                "Invalid net benefit",
            )
            result["net_cash"] = round(result["cash_delta"] + additional - inv, 8)
            result["investment"] = inv
            result["other_benefit"] = additional
            result["cash_roi"] = result["net_cash"] / inv
    result["causal_effect_established"] = False
    return result


def cases(rows, cut, window, baseline=None, policy=None):
    check(0 < window <= 87840, "Invalid follow-up window")
    data = list(parse_cases(rows, cut, window))
    flows = defaultdict(dict)
    for r in data:
        flows[r["flow"]][r["case"]] = r
    check(flows, "Empty sample")
    result = {"window_h": window, "flows": {}, "comparisons": {}}
    for name, items in sorted(flows.items()):
        seq = list(items.values())
        result["flows"][name] = dict(
            summary=count_summary(seq),
            categories={
                k: count_summary([r for r in seq if r["kind"] == k])
                for k in sorted(set(r["kind"] for r in seq))
            },
        )
    if baseline:
        check(baseline in flows and len(flows) > 1, "Baseline or alternative missing")
        result["baseline"] = baseline
        result["comparisons"] = {
            name: compare(flows[baseline], group, policy or {})
            for name, group in sorted(flows.items())
            if name != baseline
        }
    return result
