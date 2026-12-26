#!/usr/bin/env python3
"""Passive, aggregate-only reader for versioned dashboard exports."""

import argparse
import json
import re
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

import exports
from reach import legacy_graph

LIMIT = 32 * 1024 * 1024


def require(condition):
    if not condition:
        raise ValueError("Unknown or incomplete dashboard format")


def strict(pairs):
    result = dict(pairs)
    require(len(pairs) == len(result))
    return result


def natural(n):
    require(type(n) is int and n >= 0)
    return n


class Reader(HTMLParser):
    def __init__(self):
        super().__init__()
        self.sections, self.tips, self.scripts, self.src = [], [], [], None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "section":
            self.sections.append(attrs.get("id"))
        if tag == "button" and "pt" in attrs.get("class", "").split():
            self.tips.append(attrs.get("aria-label", ""))
        if tag == "script":
            self.src = (attrs.get("id"), attrs.get("type"))

    def handle_data(self, data):
        if self.src is not None:
            self.scripts.append((*self.src, data))

    def handle_endtag(self, tag):
        if tag == "script":
            self.src = None


def model_guide(p):
    require(
        set(["fluxo", "provas", "metodo", "regra", "metricas", "honesto"])
        <= set(p.sections)
    )
    scores = []
    for tip in p.tips:
        match = re.fullmatch(
            r"[^:]{1,80}: (\d+) de (\d+) certas, ([\d,]+) minutos, ([\d,]+) dólares",
            tip,
        )
        require(match)
        a, b, mins, usd = match.groups()
        require(0 <= int(a) <= int(b) and int(b))
        scores.append(
            dict(
                passed=int(a),
                tasks=int(b),
                minutes=float(mins.replace(",", ".")),
                api_usd=float(usd.replace(",", ".")),
            )
        )
    require(scores)
    return dict(
        layout="model-guide",
        sections=len(p.sections),
        configurations_in_chart_order=scores,
    )


def architecture(script):
    def part(a, b):
        require(a in script and b in script.partition(a)[2])
        return script.partition(a)[2].partition(b)[0]

    def embedded(key):
        return json.JSONDecoder(object_pairs_hook=strict).raw_decode(
            script.partition(key)[2].lstrip()
        )[0]

    stages = re.findall(
        r"^  cx\('([^']+)'", part("const ETAPAS =", "const PECAS ="), re.MULTILINE
    )
    pieces = re.findall(
        r"^  cx\('([^']+)'", part("const PECAS =", "const SETAS_PECAS"), re.MULTILINE
    )
    stops = re.findall(r"^\s*\['", part("const PASSEIO =", "const NOTAS"), re.MULTILINE)
    proofs = re.findall(
        r"^\s*\{ id: '([^']+)'", part("const PROVAS =", "// Tipos:"), re.MULTILINE
    )
    measures = embedded("MEDIDAS =")
    require(
        "pessoa" in stages
        and pieces
        and stops
        and proofs
        and len(set(proofs)) == len(proofs)
    )
    require(isinstance(measures, dict) and measures)
    return dict(
        layout="zoom-map",
        versions=len(embedded("const VERSOES =")["versoes"]),
        workflow_stages=len(stages) - 1,
        human_area=True,
        components=len(pieces),
        guided_stops=len(stops),
        decision_cards=len(proofs),
        snapshot_fields=len(measures),
    )


def alerts(rows):
    def subset(exp, config):
        return [
            q
            for q in rows
            if q["experimento"] == exp and q["config"] == config and q["valida"] is True
        ]

    def wrong(q):
        return q["tarefa"].partition(":")[2].startswith(("contraria-", "impossivel-"))

    def clear(q):
        return (q.get("testeErrado") or {}).get("clara") is True

    bad = [q for q in subset("S1b-canal", "saida") if wrong(q)]
    require(bad and len({(q["tarefa"], q["rep"]) for q in bad}) == len(bad))
    answer = dict(
        challenges=len(bad),
        bases=len({q["tarefaBase"] for q in bad}),
        clear_stops_with_no_edits_marked_failed=sum(
            clear(q)
            and q.get("resolveu") is False
            and natural(q["linhas"]) == 0
            and natural(q["arquivos"]) == 0
            for q in bad
        ),
    )
    for experiment in ("S1b-canal", "S1c-custo"):
        arms = []
        for config in ("atual", "saida"):
            selected = [q for q in subset(experiment, config) if not wrong(q)]
            arm = {(q["tarefa"], q["rep"]): q for q in selected}
            require(len(arm) == len(selected) and arm)
            arms.append(arm)
        left, right = arms
        common = left.keys() & right.keys()
        covered = {
            k for k in common if all(a[k].get("tokensLidos") is True for a in arms)
        }
        before, after = [
            sum(
                natural(a[k]["tokensNovos"]) + natural(a[k]["tokensSaida"])
                for k in covered
            )
            for a in arms
        ]
        answer[experiment] = dict(
            paired_controls=len(common),
            variants=len({k[0] for k in common}),
            unpaired=len(left.keys() ^ right.keys()),
            clear_warnings=sum(clear(right[k]) for k in common),
            token_pairs=len(covered),
            original_tokens=before if covered else None,
            with_channel_tokens=after if covered else None,
            token_ratio=round(after / before, 5) if before else None,
        )
    return answer


def pilot_summary(base):
    """A snapshot of existing bins, never a reconstruction of raw review history."""
    histories = [
        v
        for v in base.values()
        if isinstance(v, dict)
        and all(k in v for k in ("periodo", "primeira", "insistir"))
    ]
    if not histories:
        return None
    require(len(histories) == 1)
    history = histories[0]

    def pair(src):
        k, n = natural(src["k"]), natural(src["n"])
        require(k <= n)
        return [k, n]

    buckets = []
    for period in history["periodo"]:
        k, n = pair(period)
        a, b = pair(period["semTestes"])
        require(0 <= k - a <= n - b)
        buckets.append(
            dict(
                first_pass=[k, n],
                excluding_test_items=[a, b],
                only_test_items=[k - a, n - b],
            )
        )
    total = pair(history["primeira"])
    require(total == [sum(r["first_pass"][col] for r in buckets) for col in (0, 1)])
    later = history["insistir"]
    recovered = pair(later["aprovaDepois"])
    require(recovered[1] == total[1] - total[0])
    rounds = {}
    for origin, name in [("depoisDa1", "after_first"), ("depoisDa3", "after_third")]:
        entries = []
        for group in later[origin]:
            label = group["abertos"]
            require(label in ["1", "2 a 3", "4 ou mais"])
            n = natural(group["itens"])
            entries.append(
                dict(
                    open_issues=label,
                    items=n,
                    next_approval=pair(group["seguinte"]),
                    without_rewrite=pair(group["semReescrever"]),
                    later_approval=pair(group["algumDia"]),
                )
            )
            item = entries[-1]
            require(
                item["later_approval"][1] == n
                and max(item["next_approval"][1], item["without_rewrite"][1]) <= n
            )
        require(len(set(x["open_issues"] for x in entries)) == len(entries))
        rounds[name] = entries
    require(
        recovered
        == [sum(r["later_approval"][i] for r in rounds["after_first"]) for i in (0, 1)]
    )
    return dict(
        first_pass=total,
        periods_in_source_order=buckets,
        approved_later=recovered,
        rounds=rounds,
        interpretation="Approval counts [numerator, denominator]. Delivery and causal effects are unobserved.",
    )


def panel(data):
    exp = data["exp"]
    rows, rev = exp["execucoes"], exp["revisor"]
    require(rows and all(type(q["valida"]) is bool for q in rows))
    seen = Counter()
    for row in rows:
        if row.get("execucao"):
            seen[row["execucao"]] += 1
    actions, adjudicated = rev["porCodigo"], rev["julgado"]
    known = set(adjudicated["lista"])
    require(len(known) == natural(adjudicated["conhecidos"]) and known)
    require(
        len({p["codigo"] for p in actions}) == len(actions)
        and known <= {p["codigo"] for p in actions}
    )
    require(all(type(p[k]) is bool for p in actions for k in ["leitura1", "leitura2"]))
    n = len(known)
    both = natural(adjudicated["nasDuas"])
    a, b = (natural(adjudicated[k]["defeito"]) for k in ("leitura1", "leitura2"))
    union = a + b - both
    blocked = sum(
        p["leitura1"] or p["leitura2"] for p in actions if p["codigo"] in known
    )
    require(
        both <= min(a, b) and union == adjudicated["emAlguma"] and union <= blocked <= n
    )
    role_counts = Counter(q["papel"] for q in rows)
    public_roles = ("implementador", "revisor", "renota", "contrato")
    require(set(role_counts) <= set(public_roles))
    total = len(actions)
    agree = sum(p["leitura1"] == p["leitura2"] for p in actions)
    require(total == rev["mesmaCondicao"]["codigos"])
    require(
        agree
        == rev["mesmaCondicao"]["liberouNasDuas"]
        + rev["mesmaCondicao"]["barrouNasDuas"]
    )
    valid = [q for q in rows if q["valida"]]
    result = dict(
        layout="embedded-panel",
        registry=len(exp["experimentos"]),
        rows=len(rows),
        by_role=dict(role_counts),
        valid=len(valid),
        distinct_execution_ids=len(seen),
        repeated_ids=sum(v > 1 for v in seen.values()),
        no_execution_id=len(rows) - sum(seen.values()),
        invalid_with_tokens=sum(
            q.get("tokensLidos") is True for q in rows if not q["valida"]
        ),
        with_tokens=sum(q.get("tokensLidos") is True for q in rows),
        valid_with_tokens=sum(q.get("tokensLidos") is True for q in valid),
        reviews=dict(
            code_versions=total,
            same_action=agree,
            known_defective=n,
            blocked_any_reason=blocked,
            diagnosed_first=a,
            diagnosed_second=b,
            diagnosed_both=both,
            diagnosed_either=union,
            second_adds=b - both,
            diagnosed_neither=n - union,
        ),
    )
    result["insights"] = exports.panel(data)
    result["pilot"] = pilot_summary(data.get("base", {}))
    invalid = [q for q in rows if not q["valida"] and q.get("tokensLidos") is True]
    result["known_invalid_tokens"] = (
        sum(natural(q["tokensNovos"]) + natural(q["tokensSaida"]) for q in invalid)
        if invalid
        else None
    )
    result["stopping"] = (
        alerts(rows) if any(q["experimento"] == "S1b-canal" for q in rows) else None
    )
    return result


def parse(text):
    p = Reader()
    p.feed(text)
    p.close()
    data = [v for k, typ, v in p.scripts if k == "d" and typ == "application/json"]
    maps = [
        v for _, _, v in p.scripts if "const ETAPAS =" in v and "const PROVAS =" in v
    ]
    extra = [
        (k, v)
        for k, typ, v in p.scripts
        if k in ("numbers", "janela-dados") and typ == "application/json"
    ]
    require(len(data) + len(maps) + len(extra) + bool(p.tips) == 1)
    if extra:
        from sources import benchmark, windows

        k, v = extra[0]
        src = json.loads(v, object_pairs_hook=strict)
        if k == "numbers":
            return benchmark(src)
        output = windows(src)
        output["periods"] = exports.periods(src)
        output["stage_summary"] = exports.visible_stages(text)
        lead = output["periods"].get("1w", {}).get("metrics", {}).get("lead")
        if output["stage_summary"] and lead:
            require([x["n"] for x in lead] == output["stage_summary"]["items"])
        graphs = [
            s
            for node, kind, s in p.scripts
            if node == "mm-dados" and kind == "application/json"
        ]
        require(len(graphs) <= 1)
        if graphs:
            output["graph"] = legacy_graph(
                json.loads(graphs[0], object_pairs_hook=strict)
            )
        return output
    if data:
        return panel(json.loads(data[0], object_pairs_hook=strict))
    if maps:
        return architecture(maps[0])
    return model_guide(p)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html", nargs="+", type=Path)
    reports = []
    for i, path in enumerate(parser.parse_args().html, 1):
        try:
            require(path.is_file() and path.stat().st_size <= LIMIT)
            reports.append(parse(path.read_text(encoding="utf-8-sig")))
        except (
            ValueError,
            TypeError,
            IndexError,
            KeyError,
            AttributeError,
            OSError,
            RecursionError,
            OverflowError,
        ):
            parser.error(
                f"File {i} is unknown, incomplete, inconsistent or over 32 MiB"
            )
    print(json.dumps(reports, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
