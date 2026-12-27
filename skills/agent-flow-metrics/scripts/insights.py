"""Reconcile time, missingness and follow-up in ordinary event reports."""

from common import check, number

REASONS = {
    "person": ("Person", "Pessoa"),
    "other": ("Other wait", "Outra espera"),
    "closed_between_cycles": ("Closed until reopened", "Fechado até reabrir"),
    "active": ("Agent activity", "Agentes em execução"),
    "capacity": ("Capacity", "Capacidade"),
    "ci": ("Integration checks", "Integração"),
    "queue": ("Queue", "Fila"),
    "provider": ("Provider", "Fornecedor"),
    "multiple": ("Concurrent waits", "Esperas simultâneas"),
    "unknown": ("Unexplained", "Sem explicação"),
}


def language(b):
    pt = b["lang"].lower().split("-")[0] == "pt"

    def t(en, br):
        return br if pt else en

    def f(x, digits=1):
        if x is None:
            return None
        s = f"{x:,.{digits}f}"
        if digits:
            s = s.rstrip("0").rstrip(".")
        return s.translate(str.maketrans(",.", ".,")) if pt else s

    return t, f


def partition(g, b, title, omit=None, aliases=None):
    """Remove only a documented subset of one bucket, keeping all requests."""
    t, f = language(b)
    z = g["seconds"]
    rows = [(k, z[k]) for k in REASONS if z[k]]
    rows.sort(key=lambda r: -r[1])
    total = z["elapsed"]
    check(
        total > 0 and abs(sum(x for _, x in rows) - total) < 0.001,
        "Time partition mismatch",
    )
    base = t(
        f"{g['timed']} of {g['items']} timed requests. Request-minutes, rounded after summation.",
        f"{g['timed']} de {g['items']} pedidos com horários. Minutos acumulados por pedido, arredondados depois da soma.",
    )
    aliases = aliases or {}
    if not omit:
        return dict(
            title=title,
            base=base,
            bars=[
                [aliases.get(k, t(*REASONS[k])), v, f(v / 60) + " min"] for k, v in rows
            ],
        )
    key = omit["reason"]
    delta = number(omit["seconds"])
    check(
        key in REASONS
        and key not in {"active", "closed_between_cycles", "unknown"}
        and 0 < delta <= z[key]
        and total > delta,
        "Unsupported sensitivity interval",
    )
    base += " " + omit["caption"]
    data = []
    for k, v in rows + [("all", total)]:
        d = v - delta if k in (key, "all") else v
        name = t("Total", "Total") if k == "all" else aliases.get(k, t(*REASONS[k]))
        data.append(
            [
                name,
                f(v / 60),
                f(v * 100 / total) + "%",
                f(d / 60),
                f(d * 100 / (total - delta)) + "%",
            ]
        )
    return dict(
        title=title,
        base=base,
        columns=[
            t("Component", "Parcela"),
            t("All · min", "Tudo · min"),
            t("Share", "Parcela do total"),
            t("Adjusted · min", "Sem a espera · min"),
            t("New share", "Parcela ajustada"),
        ],
        rows=data,
    )


def coverage(group, b, names=None):
    t, f = language(b)
    rows = []
    names = names or {}
    ordered = sorted(group.items(), key=lambda row: -row[1]["attempts"])
    for key, a in ordered[:15]:
        v = a["tokens"]
        rows.append(
            [
                names.get(key, key),
                f(a["attempts"]),
                f(a["failed"]),
                f(a["cancelled"]),
                f(v["observed"]) + t(" of ", " de ") + f(a["attempts"]),
            ]
        )
    notes = []
    if len(ordered) > 15:
        notes.append(
            t(
                "Largest 15 groups shown. Totals include all groups.",
                "A tabela exibe os 15 maiores grupos. Os totais incluem todos.",
            )
        )
    missed = [a for _, a in ordered if not a["tokens"]["observed"]]
    if missed:
        n = sum(a["attempts"] for a in missed)
        failures = sum(a["failed"] for a in missed)
        total = sum(a["failed"] for _, a in ordered)
        notes.append(
            t(
                f"Groups without any token counts contain {n} calls and {failures} of {total} failures. Extrapolating a cost from the rest would change the mix of work."
                if total
                else f"{n} calls belong to groups with no token counts.",
                f"Grupos sem medição de tokens somam {n} chamadas e {failures} de {total} falhas. Estimar o custo a partir do restante mudaria a composição do trabalho."
                if total
                else f"{n} chamadas pertencem a grupos sem medição de tokens.",
            )
        )
    return dict(
        columns=[
            t("Task class", "Tipo de tarefa"),
            t("Calls", "Chamadas"),
            t("Failed", "Falhas"),
            t("Canceled", "Canceladas"),
            t("With tokens", "Com tokens"),
        ],
        rows=rows,
        notes=notes,
    )


def expand(d, b):
    t, f = language(b)
    chapters = b.setdefault("chapters", [])
    # Replace the old five-column table which silently omitted closed time.
    b.pop("table", None)
    for scope, v in d["scopes"].items():
        area = (
            t("Product", "Produto") if scope == "product" else t("Process", "Processo")
        )
        q = v["timeline"]
        timed = [
            (t(*label), q["cohorts"][kind])
            for kind, label in [
                ("delivered", ("Delivered", "Entregues")),
                ("open", ("Open", "Abertos")),
                ("stopped", ("Stopped", "Encerrados")),
            ]
            if q["cohorts"][kind]["items"]
        ]
        data = []
        for key, en, br in [
            ("active", "Work", "Execução"),
            ("wait", "Wait", "Espera"),
            ("closed_between_cycles", "Closed until reopened", "Fechado até reabrir"),
            ("unknown", "Unexplained", "Sem explicação"),
            ("elapsed", "Total", "Prazo total"),
        ]:
            data.append(
                [
                    t(en, br),
                    *[
                        f(g["seconds"][key] / 60, 2) if g["timed"] else None
                        for _, g in timed
                    ],
                ]
            )
        if data and timed:
            chapters.append(
                dict(
                    title=area
                    + t(" · Where did the time go?", " · Como se divide o prazo?"),
                    base=t(
                        "Request-minutes. Counts show timed requests over total. Open items run to cutoff. Parallel work counts once per request.",
                        "Minutos por grupo. Cada coluna indica pedidos com horários sobre o total. Abertos contam até o corte. Execuções simultâneas contam uma vez por pedido.",
                    ),
                    columns=[t("Minutes", "Minutos")]
                    + [f"{label} · {g['timed']}/{g['items']}" for label, g in timed],
                    rows=data,
                )
            )
        c = q.get("concurrency")
        if c and c["request_s"] - c["wall_union_s"] > 0.001:
            a, u, o, gap = [
                f(c[k] / 60, 2)
                for k in (
                    "request_s",
                    "wall_union_s",
                    "closed_with_other_open_s",
                    "closed_request_s",
                )
            ]
            notes = (
                [
                    t(
                        f"Of {gap} closed request-minutes, {o} overlapped another open request in this group. An open request can itself be waiting.",
                        f"Dos {gap} min entre ciclos, {o} coincidiram com outro pedido aberto neste grupo. Esse pedido também podia estar em espera.",
                    )
                ]
                if c["closed_request_s"]
                else []
            )
            chapters.append(
                dict(
                    title=area
                    + t(
                        " · Overlap across deliveries",
                        " · Quanto tempo coincidiu entre entregas?",
                    ),
                    base=t(
                        f"All {q['deliveries']} deliveries add up to {a} request-minutes. Counting overlapping lifecycle intervals only once gives {u} minutes. Neither measures utilization.",
                        f"Os prazos das {q['deliveries']} entregas somam {a} min. Contando uma vez cada minuto com pelo menos um pedido em curso, são {u} min. A ocupação dos agentes exige outra medida.",
                    ),
                    notes=notes,
                )
            )
        for label, g in timed:
            if not g["timed"] or not g["seconds"]["elapsed"]:
                continue
            x = g.get("largest_person_per_request_s")
            omit = None
            if x and x < g["seconds"]["elapsed"] and g["timed"] >= 2:
                omit = dict(
                    reason="person",
                    seconds=x,
                    caption=t(
                        f"Remove only {f(x / 60)} min of waits for a person on the single request with the largest such total. This is a sensitivity check, not a forecast.",
                        f"A segunda conta desconta só os {f(x / 60)} min de espera por pessoa do pedido com a maior soma nessa categoria. O restante do pedido continua na conta. É um teste de sensibilidade.",
                    ),
                )
            kind = next(k for k, h in q["cohorts"].items() if h is g)
            chapters.append(
                dict(
                    partition(g, b, area + " · " + label, omit),
                    partition_for=[scope, kind],
                )
            )
        a = v["attempts"]
        if a["attempts"] and v["by"]["task_class"]:
            tokens = a["tokens"]
            read = t("Calls with token counts", "Chamadas com contagem de tokens")
            base = f"{read} · {tokens['observed']}/{a['attempts']}."
            if tokens["observed"]:
                base += (
                    t(" Known subtotal", " Soma conhecida")
                    + " · "
                    + f(tokens["known_sum"])
                    + " tokens."
                )
            chapters.append(
                dict(
                    title=area
                    + t(
                        " · Which work is missing from token totals?",
                        " · Que trabalho ficou fora da conta de tokens?",
                    ),
                    base=base,
                    coverage_for=scope,
                    **coverage(v["by"]["task_class"], b),
                )
            )
        if a["failed"] and v["failed_work"]["tokens"]["observed"] < a["failed"]:
            n = a["failed"]
            covered = v["failed_work"]["tokens"]["observed"]
            b.setdefault("checks", []).append(
                [
                    area + t(" · Token coverage for failures", " · Tokens das falhas"),
                    t(
                        f"Only {covered} of {n} failures have token counts. Record failed calls before retrying and reconcile the next export by outcome.",
                        f"Há contagem de tokens em {covered} de {n} falhas. Registre a chamada que falhou antes da próxima tentativa e confira a cobertura por desfecho na nova exportação.",
                    ),
                ]
            )
        if v["too_recent"]:
            early = v["too_recent"]
            eligible = v["eligible_after_window"]
            b["limits"].append(
                area
                + t(
                    f" · {early} deliveries still inside the {d['window_h']}-hour window. Eligible for follow-up · {eligible}.",
                    f" · {early} entregas ainda dentro da janela de {d['window_h']} horas. Entregas que já podem ser conferidas · {eligible}.",
                )
            )
