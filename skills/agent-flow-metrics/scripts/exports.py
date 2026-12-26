"""Explicit mappings for optional sections of a versioned offline dashboard."""

from collections import defaultdict
from statistics import median
from common import check, count, number
from contrasts import ARMS, experiment, audit, stages, blockers, unique, flag, tally
from reach import review_orders


def costs(q):
    tokens = (
        count(q["tokensNovos"]) + count(q["tokensSaida"])
        if q.get("tokensLidos") is True
        else None
    )
    return dict(seconds=q.get("segundos"), tokens=tokens)


def trials(records):
    selected = defaultdict(list)
    raw = defaultdict(list)
    for r in records:
        code = r["experimento"].partition("-")[0]
        raw[code, r.get("config")].append(r)
        if flag(r["valida"]):
            selected[code].append(r)
    out = {}
    families = {
        config.removesuffix("-medium")
        for code, config in raw
        if code == "E1" and isinstance(config, str) and config.endswith("-medium")
    }
    check(len(families) <= 1, "Cannot pool effort settings across model families")
    family = next(iter(families), "")
    studies = [
        ("rules", "A1", "sem-regras", "A1", "com-regras"),
        ("medium-high", "E1", family + "-medium", "E1", family + "-high"),
        ("medium-low", "E1", family + "-medium", "E4", family + "-low"),
        ("medium-repeat", "E1", family + "-medium", "E10", family + "-medium"),
        ("short-guide", "E3", "guia-original", "E3", "guia-curto"),
        ("no-guide", "E3", "guia-original", "E3", "guia-sem"),
        ("check-criteria", "E7", "pedido-atual", "E7", "pedido-confere"),
        ("challenge", "S1c", "atual", "S1c", "saida"),
    ]
    retests = unique(selected["N5"], lambda q: q["tarefa"]) if selected["N5"] else {}
    consumed = set()
    for name, e, left, f, right in studies:
        inputs = [
            [q for q in selected[k] if q["config"] == c]
            for k, c in [(e, left), (f, right)]
        ]
        buckets = [raw[e, left], raw[f, right]]
        if not any(buckets):
            continue
        coverage = [
            dict(
                attempts=len(values),
                excluded=sum(not x["valida"] for x in values),
                **tally([costs(x) for x in values]),
            )
            for values in buckets
        ]
        if not all(inputs) or not set(
            (x["tarefa"], x["rep"]) for x in inputs[0]
        ).intersection((x["tarefa"], x["rep"]) for x in inputs[1]):
            out[name] = dict(coverage=coverage, pairs=0)
            continue
        rows = []
        for arm, seq in zip(ARMS, inputs):
            for q in seq:
                row = dict(
                    arm=arm,
                    case=q["tarefa"],
                    rep=q["rep"],
                    base=q["tarefaBase"],
                    passed=q["resolveu"],
                    **costs(q),
                )
                if e == "A1" and q["execucao"] in retests:
                    key = q["execucao"]
                    v = retests[key]
                    check(
                        v["antes"] is q["resolveu"]
                        and v["tarefaBase"] == row["base"]
                        and v["de"] == q["experimento"] + "|" + q["config"]
                        and v["resolveu"] is (not v["incidentes"]),
                        "Original and independent results disagree",
                    )
                    consumed.add(key)
                    row.update(
                        artifact=key,
                        recheck=dict(
                            artifact=key,
                            suite="N5",
                            independent=True,
                            failed=[s.split()[0] for s in v["incidentes"]],
                        ),
                    )
                rows.append(row)
        out[name] = dict(experiment(rows), coverage=coverage)
    check(consumed == retests.keys(), "Orphaned recheck")
    return out, selected


def clocks(trails):
    complete = [r for r in trails if r["desfecho"] == "concluido"]
    groups = defaultdict(list)
    for q in complete:
        k = q["item"]
        groups[
            "test"
            if k.startswith("teste-")
            else "product"
            if k.startswith("obra-")
            else "unclassified"
        ].append(q["minutos"])
    result = {}
    for k, seq in groups.items():
        fields = ("pessoa", "github", "escrever", "revisar", "conferir", "parado")
        for v in seq:
            check(
                abs(sum(number(v[f]) for f in fields) - number(v["total"])) <= 0.36,
                "Inconsistent time partition",
            )
        sums = [round(sum(number(q[f]) for q in seq), 3) for f in fields]
        h, ci, *_ = sums
        worst = max(seq, key=lambda v: v["pessoa"])
        result[k] = dict(
            n=len(seq),
            elapsed_min=round(sum(q["total"] for q in seq), 3),
            person_min=h,
            external_min=ci,
            work_min=round(sum(sums[2:5]), 3),
            other_min=sums[-1],
            median_min=median(q["total"] for q in seq),
            longest_person_min=worst["pessoa"],
            excluding_longest=dict(
                elapsed_min=round(sum(q["total"] for q in seq) - worst["total"], 3),
                person_min=round(h - worst["pessoa"], 3),
            )
            if len(seq) > 1
            else None,
        )
    return result


def panel(data):
    exp = data["exp"]
    records = exp["execucoes"]
    out = {}
    studies, selected = trials(records)
    if studies:
        out["experiments"] = studies
    attempts = [
        dict(
            attempt=str(i),
            execution=r["execucao"],
            at=r["quando"],
            valid=r["valida"],
            **costs(r),
        )
        for i, r in enumerate(records)
        if r.get("execucao") and r.get("quando")
    ]
    if attempts and len(attempts) == sum(bool(q.get("execucao")) for q in records):
        out["attempts"] = audit(attempts)
    if selected["A6"] and selected["A6b"]:
        out["stages"] = stages(
            [
                dict(
                    arm={"atual": "reference", "decide": "candidate"}[q["config"]],
                    phase=phase,
                    slot=q["tarefa"] + "." + str(q["rep"]),
                    base=q["tarefaBase"],
                    passed=q.get("resolveu") if phase == "build" else None,
                    **costs(q),
                )
                for k, phase in (("A6", "setup"), ("A6b", "build"))
                for q in selected[k]
            ]
        )
    rev = exp["revisor"]
    known = set(rev["julgado"]["lista"])
    rows = []
    models = defaultdict(list)
    reads = [
        unique(selected[k], lambda q: q["tarefa"]) if selected[k] else {}
        for k in ("R5b", "R5c")
    ]
    for q in rev["porCodigo"]:
        key = q["codigo"]
        r = dict(truth="defect" if key in known else "unknown")
        for i, field in enumerate(("first", "second")):
            blocked = q.get("leitura" + str(i + 1))
            r[field] = (
                "missing" if blocked is None else "flag" if flag(blocked) else "pass"
            )
            if reads[i] and blocked is not None:
                row = reads[i][key]
                check(row["barrou"] is blocked, "Review evidence mismatch")
                for name, v in costs(row).items():
                    r[field + "_" + name] = v
        rows.append(r)
        if ":" in key:
            models[key.rsplit(":", 1)[1]].append(r)
    out["review_order"] = review_orders(rows)
    out["order_by_author_group"] = [
        review_orders(group) for _, group in sorted(models.items())
    ]
    for obj in data.get("base", {}).values():
        if isinstance(obj, dict) and obj.get("porAberto"):
            groups = {"1": "1", "2": "2", "3 ou mais": "3+"}
            out["blockers"] = blockers(
                [
                    dict(
                        group=groups[x["abertos"]],
                        approved=x["k"],
                        observations=x["n"],
                        hours=x["horas"],
                    )
                    for x in obj["porAberto"]
                ]
            )
    if data.get("conc", {}).get("trilhas"):
        trails = data["conc"]["trilhas"]
        out["clocks"] = clocks(trails)
        out["clock_coverage"] = dict(
            n=len(trails), excluded=sum(v["desfecho"] != "concluido" for v in trails)
        )
    return out


def periods(src):
    out = {}
    for key, q in src["janelas"].items():
        metrics = q["medidas"]
        m = {}
        for name, v in metrics.items():
            if name not in {
                "itensNoAr",
                "aprov1",
                "vazao",
                "lead",
                "cortes",
                "trensAr",
                "trensPar",
                "tremDur",
                "cpuMed",
                "cpuP90",
                "loadMed",
                "loadP90",
                "custoItem",
                "minModelo",
            }:
                continue
            m[name] = [
                {
                    k: number(v[s][k]) if v.get(s, {}).get(k) is not None else None
                    for k in ("v", "n")
                }
                for s in ("b", "c")
            ]
        bucket = {"metrics": m}
        if "minModelo" in m:
            old, new = [v["v"] for v in m["itensNoAr"]]
            before, after = [v["v"] for v in m["minModelo"]]
            if before and after and old and new:
                a = old * (1 - after / before)
                b = new * (before / after - 1)
                bucket.update(
                    minutes_per_item=[before / old, after / new],
                    volume_change=old - new,
                    minute_component_range=sorted([a, b]),
                    rate_component_range=sorted([old - new - a, old - new - b]),
                )
        out[key] = bucket
    return out


def visible_stages(text):
    """Read only the known stage block and require its coverage footnote."""
    import re

    text = re.sub(
        r"(?is)<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1\s*>", "", text
    )
    prefix = '<h3 id="etapas">'
    if prefix not in text:
        return None
    check(text.count(prefix) == 1, "Repeated stage block")
    section = text.partition(prefix)[2].partition("<h3")[0]
    section = " ".join(re.sub(r"<[^>]+>", " ", section).split())
    if "Da primeira execução até o ar" not in section:
        return None
    sample = re.search(r"(\d+) antes, (\d+) agora", section)
    proof = re.search(r"registro completo:\s*(\d+) de (\d+)", section)
    reported = re.search(
        r"até o ar, (\d+)% do tempo é espera. Na semana anterior eram (\d+)%", section
    )
    if not (sample and proof and reported):
        return None
    n = [count(x) for x in sample.groups()]
    k, m = map(count, proof.groups())
    check(k <= m and m == n[1] and min(n) > 0, "Stage cohorts do not reconcile")
    time = r"(\d+(?:,\d+)?) (h|min|s)"
    val = time + " típico " + time

    def pair(label):
        found = re.findall(re.escape(label) + " " + val + " " + val, section)
        check(len(found) == 1, "Missing or ambiguous stage")
        raw = found[0]
        v = [
            number(a.replace(",", ".")) * {"h": 60, "min": 1, "s": 1 / 60}[unit]
            for a, unit in zip(raw[::2], raw[1::2])
        ]
        return dict(mean_min=v[::2], median_min=v[1::2])

    columns = {
        "total": "Total por item",
        "check": "Conferência",
        "run": "Execução",
        "proof": "Prova registrada",
        "review": "Revisão",
        "package": "Pacote",
        "before_run": "Entre conferência e execução",
        "before_review": "Entre código e revisão",
        "after_review": "Depois da revisão",
        "before_package": "Aprovado, sem pacote",
        "offline": "Mac desligado",
    }
    stages = {key: pair(label) for key, label in columns.items()}
    pct = list(map(count, reported.groups()))[::-1]
    check(max(pct) <= 100, "Invalid share")
    return dict(
        items=n,
        proof_coverage=[k, m],
        reported_wait_pct=pct,
        stages=stages,
        wait_identified=False,
    )
