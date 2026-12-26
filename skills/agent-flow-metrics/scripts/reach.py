"""Descriptive replay of decisions, coverage and dependency reach."""

from collections import defaultdict, Counter


from common import tag, check, number, count, subtotal, label
from contrasts import unique


def review_orders(rows):
    pairs = [q for q in rows if "missing" not in (q["first"], q["second"])]

    def direction(first, second):
        elig = [r for r in pairs if r[first] == "pass"]
        extra = [r for r in elig if r[second] != "pass"]
        return dict(
            eligible=len(elig),
            additional_blocks=len(extra),
            on_known=sum(q["truth"] == "defect" for q in extra),
            confirmed_clean=sum(r["truth"] == "clean" for r in extra),
            unknown=sum(r["truth"] == "unknown" for r in extra),
            reread_seconds=subtotal(
                [
                    number(v[second + "_seconds"])
                    if v.get(second + "_seconds") is not None
                    else None
                    for v in elig
                ]
            ),
            reread_tokens=subtotal(
                [
                    count(v[second + "_tokens"])
                    if v.get(second + "_tokens") is not None
                    else None
                    for v in elig
                ]
            ),
        )

    return dict(
        missing=len(rows) - len(pairs),
        pairs=len(pairs),
        forward=direction("first", "second"),
        reverse=direction("second", "first"),
        missed_both=sum(
            v["truth"] == "defect" and v["first"] == v["second"] == "pass"
            for v in pairs
        ),
    )


def quorum(data, gaps):
    """Remove observed roles without substituting, never infer decision quality."""
    roles = sorted({label(r["k"]) for r in data["rows"]})
    check(0 < len(roles) <= 64, "Expected at most 64 roles")
    daily = {r["day"]: set() for r in data["days"]}
    before = {d: set() for d in daily}
    present = {d: set() for d in daily}
    for r in sorted(data["rows"], key=lambda x: count(x["i"])):
        k = r["k"]
        check(k not in daily[r["day"]], "Unexpected retry after successful slot")
        present[r["day"]].add(k)
        if r["reason"] == "ok":
            check(r.get("verified") is not False, "Contradictory successful attempt")
            daily[r["day"]].add(k)
            if count(r["i"]) == 1:
                before[r["day"]].add(k)
    fixed = all(len(a) == len(roles) for a in present.values()) and not gaps

    def coverage(skip=()):
        hist = Counter(len(group.difference(skip)) for group in daily.values())
        result = {}
        n = 0
        for k in range(len(roles), 0, -1):
            n += hist[k]
            result[str(k)] = n
        return result

    counts = coverage()
    when = {k: frozenset(i for i, v in daily.items() if k in v) for k in roles}
    groups = defaultdict(list)
    for k, v in when.items():
        groups[v].append(k)
    # Coincidence does not establish a shared vendor or cause.
    return dict(
        days=len(daily),
        roles=roles,
        balanced=fixed,
        thresholds={
            k: dict(
                final=n,
                first=sum(len(v) >= int(k) for v in before.values()) if fixed else None,
            )
            for k, n in counts.items()
        },
        without={k: coverage([k]) for k in roles} if fixed else None,
        coincident=[
            dict(roles=v, days_valid=len(ds), without=coverage(v))
            for ds, v in groups.items()
            if len(v) > 1
        ]
        if fixed
        else None,
    )


def graph(data):
    """Input edges point from a feature to what it needs. Only aggregate results leave."""
    check(set(data) == {"features", "items"}, "Unexpected graph input")
    features = unique(data["features"], lambda f: tag(f["id"]))
    check(len(features) <= 2000, "At most 2000 features per graph")
    reverse = {k: set() for k in features}
    cross = 0
    for key, v in features.items():
        deps = v["depends_on"]
        tag(v["area"])
        check(
            isinstance(deps, list)
            and len(set(map(tag, deps))) == len(deps)
            and set(deps) <= features.keys(),
            "Unknown or repeated edge",
        )
        for dep in deps:
            reverse[dep].add(key)
            cross += v["area"] != features[dep]["area"]
    edges = sum(map(len, reverse.values()))
    check(edges <= 20000, "At most 20000 dependency edges")
    reach = []
    for pos, key in enumerate(features, 1):
        visited = set()
        todo = [key]
        while todo:
            current = todo.pop()
            unseen = reverse[current] - visited
            todo.extend(unseen)
            visited.update(unseen)
        loop = key in visited
        visited.discard(key)
        reach.append(
            dict(
                feature_index=pos,
                direct=len(reverse[key] - {key}),
                reachable=len(visited),
                areas=len({features[d]["area"] for d in visited}),
                cycle=loop,
            )
        )
    work = {}
    links = defaultdict(set)
    check(isinstance(data["items"], list), "Expected item list")
    for v in data["items"]:
        key = tag(v["item"])
        status = v["state"]
        check(
            status in ("live", "blocked", "pending", "unknown", "in_progress")
            and work.setdefault(key, status) == status,
            "Conflicting item state",
        )
        if v.get("feature") is not None:
            check(v["feature"] in features, "Unknown feature")
            links[key].add(v["feature"])
    return dict(
        features=len(features),
        edges=edges,
        cross_area=cross,
        cycles=sum(q["cycle"] for q in reach),
        impact=sorted(
            reach, key=lambda q: (-q["reachable"], q["direct"], q["feature_index"])
        ),
        occurrences=len(data["items"]),
        distinct=len(work),
        states=dict(Counter(work.values())),
        multi_feature=sum(len(v) > 1 for v in links.values()),
        multi_area=sum(
            len({features[x]["area"] for x in v}) > 1 for v in links.values()
        ),
    )


def legacy_graph(data):
    nodes = unique(data["N"], lambda r: tag(r["id"]))
    features = {k: q for k, q in nodes.items() if q["t"] == "func"}
    edges = [(k, t) for k, q in features.items() for t in q["i"].get("dep", [])]
    check(
        len(data["E"]) == len(edges) and set(map(tuple, data["E"])) == set(edges),
        "Map edges do not reconcile",
    )

    def area(t):
        seen = set()
        while nodes[t]["t"] != "area":
            check(t not in seen, "Cyclic navigation tree")
            seen.add(t)
            t = nodes[t]["p"]
        return t

    rows = []
    for x in nodes.values():
        if x["t"] != "item":
            continue
        v = x["i"]
        state = {
            "fazer": "pending",
            "ar": "live",
            "trav": "blocked",
            "trem": "in_progress",
        }[x["s"]]
        if v.get("status") in (None, "", "—"):
            state = "unknown"
        check(x["p"] in features or nodes[x["p"]]["t"] == "area", "Invalid item parent")
        rows.append(
            dict(
                item=v["item"],
                state=state,
                feature=x["p"] if x["p"] in features else None,
            )
        )
    return graph(
        dict(
            features=[
                dict(id=k, area=area(k), depends_on=q["i"].get("dep", []))
                for k, q in features.items()
            ],
            items=rows,
        )
    )
