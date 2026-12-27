"""Charts for event reports. Every number names its base, and small bases get no percentage."""

from collections import Counter

import insights
from common import check, count, digest, loads, read, stamp

# Below this many cases one more or one less moves a percentage by over five points.
ENOUGH = 20
REASONS = {
    "turns_linked": ("Linked to a request", "Ligados a um pedido"),
    "turns_without_branch": ("No branch recorded", "Sem branch registrada"),
    "turns_in_several_repositories": (
        "Several repositories in one turn",
        "Vários repositórios no mesmo turno",
    ),
    "turns_on_several_branches": (
        "Several requests in one turn",
        "Vários pedidos no mesmo turno",
    ),
    "turns_on_base": ("On the delivery branch", "Na branch de entrega"),
    "turns_on_excluded_branches": (
        "On branches excluded by a rule",
        "Em branches excluídas por regra",
    ),
    "turns_after_delivery": (
        "After the last delivery",
        "Depois da última entrega",
    ),
    "turns_of_items_started_before_window": (
        "Request began before the window",
        "Pedido anterior ao período",
    ),
    "turns_of_items_without_proof_of_outcome": (
        "Outcome not proven",
        "Desfecho sem prova",
    ),
}
OTHERS = {"turns_without_identity", "turns_with_invalid_times"}
EVENTS = {
    "opened": ("opening", "abertura"),
    "turn": ("an agent turn", "um turno de agente"),
    "wait": ("a recorded wait", "uma espera registrada"),
    "review": ("a review", "uma revisão"),
    "approved": ("approval", "aprovação"),
    "published": ("delivery", "entrega"),
    "reopened": ("reopening", "reabertura"),
    "verify": ("a later check", "conferência posterior"),
    "reverted": ("a revert", "reversão"),
    "held": ("a hold", "suspensão"),
    "abstained": ("a decision to stop", "decisão de não fazer"),
    "discarded": ("closing without delivery", "encerramento sem entrega"),
    "cutoff": ("the cutoff", "o corte"),
}
PAIRS = {
    ("turn", "turn"): ("Between agent turns", "Entre turnos de agente"),
    ("turn", "published"): (
        "From the last turn to delivery",
        "Do último turno à entrega",
    ),
    ("turn", "cutoff"): ("Since the last turn", "Desde o último turno"),
    ("opened", "turn"): ("Before the first turn", "Antes do primeiro turno"),
    ("wait", "wait"): ("Between recorded waits", "Entre esperas registradas"),
    ("approved", "published"): ("From approval to delivery", "Da aprovação à entrega"),
}


def collection(path, raw, cut, scopes):
    """The coverage written with these exact events, or why it cannot be used."""
    beside = path.with_name("coverage.json")
    if not beside.is_file():
        return None
    try:
        c = loads(read(beside))
        check(c["schema"] == "flow.collection/v1", "Unknown coverage")
        # Counts taken after this cutoff include turns the report leaves out.
        if c["events_sha256"] != digest(raw) or stamp(c["cut"]) > cut:
            return dict(matches=False)
        # The coverage and the events must describe the same requests.
        states = sum((Counter(s["states"]) for s in scopes.values()), Counter())
        told = {k: count(v) for k, v in c["items"].items() if k != "total"}
        check(Counter(told) == states, "The coverage counts other requests")
        shape = c["grouping"]
        check(shape["by"] in ("branch", "pattern"), "Unknown grouping")
        found = dict(
            matches=True,
            since=stamp(c["since"]).isoformat(),
            by=shape["by"],
            branches=count(shape["branches"]),
            numbered={k: count(shape["numbered"][k]) for k in ("branches", "numbers")},
            merges={k: count(c["merges_in_window"][k]) for k in ("linked", "total")},
            open=sum(count(c["items"].get(k, 0)) for k in ("open", "approved")),
            counts={k: count(v) for k, v in c["counts"].items()},
        )
    except (AttributeError, KeyError, OverflowError, TypeError, ValueError):
        return dict(matches=False)
    placed = sum(
        n
        for k, n in found["counts"].items()
        if k in REASONS or k.startswith("turns_of_items_") or k in OTHERS
    )
    counts, merges = found["counts"], found["merges"]
    started = counts.get("turns_started")
    fits = (
        started
        and placed == started
        and merges["linked"] <= merges["total"]
        and counts.get("open_without_own_commits", 0) <= found["open"]
        and counts.get("waits_used", 0) <= counts.get("waits_read", 0)
    )
    return found if fits else dict(matches=False)


def rate(k, n, f, digits=1):
    """A share of a stated total. A part never reads as nothing, nor as the whole."""
    x, step = 100 * k / n, 10**-digits
    if 0 < x < step:
        return f"<{f(step, digits)}%"
    if 100 - step < x < 100:
        return f">{f(100 - step, digits)}%"
    return f(x, digits) + "%"


def portion(k, n, t, f):
    """k of n. The percentage appears only when the base can carry it."""
    text = f(k) + t(" of ", " de ") + f(n)
    if n < ENOUGH:
        return text
    return f"{text} · {rate(k, n, f, 0)}"


def span(seconds, f):
    if seconds >= 7200:
        return f(seconds / 3600) + " h"
    if 0 < seconds < 60:
        return f(seconds) + " s" if seconds >= 1 else "<1 s"
    return f(seconds / 60) + " min"


def held(seconds, requests, t, f):
    noun = t("request", "pedido") if requests == 1 else t("requests", "pedidos")
    return f"{span(seconds, f)} · {f(requests)} {noun}"


def strip(parts, total, f):
    """Parts of one total, in a fixed order and colour."""
    return [
        [name, 100 * v / total, rate(v, total, f), span(v, f), color]
        for name, v, color in parts
        if v
    ]


def covered(c, t, f):
    counts = c["counts"]
    started = counts["turns_started"]
    year, month, day = c["since"][:10].split("-")
    rows = [
        [t(*REASONS[k]), counts[k]]
        for k in REASONS
        if counts.get(k) and k != "turns_linked"
    ]
    rows.sort(key=lambda r: -r[1])
    rest = started - counts.get("turns_linked", 0) - sum(n for _, n in rows)
    if rest:
        rows.append([t("Other reasons", "Outros motivos"), rest])
    rows.insert(0, [t(*REASONS["turns_linked"]), counts.get("turns_linked", 0)])
    notes = [
        t(
            "These counts come from the collector, which is experimental. Check the deliveries and tokens of the requests that matter before deciding. The skill lists its known limits.",
            "Estas contagens vêm do coletor, que é experimental. Confira as entregas e os tokens dos pedidos importantes antes de decidir. A skill lista os limites conhecidos.",
        ),
        t(
            f"Merges tied to a request · {portion(c['merges']['linked'], c['merges']['total'], t, f)}.",
            f"Merges ligados a um pedido · {portion(c['merges']['linked'], c['merges']['total'], t, f)}.",
        ),
    ]
    if counts.get("waits_read"):
        used = portion(counts.get("waits_used", 0), counts["waits_read"], t, f)
        notes.append(
            t(
                f"Recorded waits that fall inside a request in this report · {used}.",
                f"Esperas registradas que caem dentro de um pedido deste relatório · {used}.",
            )
        )
    if 2 * counts.get("turns_linked", 0) < started:
        notes.append(
            t(
                "Most turns could not be tied to a request, for the reasons in the chart. This counts turns, not hours or tokens.",
                "A maioria dos turnos não pôde ser ligada a um pedido, pelos motivos do gráfico. Isto conta turnos, não horas nem tokens.",
            )
        )
        habits = "turns_on_base", "turns_without_branch", "turns_on_several_branches"
        if 2 * sum(counts.get(k, 0) for k in habits) > started - counts.get(
            "turns_linked", 0
        ):
            notes.append(
                t(
                    "Most of them could not be matched to the branch of one request. A turn belongs to the branch open in the folder where the agent works. If work happens on the base or requests share a branch, a branch of its own for each request, opened before the first change, avoids this. The skill has a short guide.",
                    "A maior parte deles não pôde ser associada à branch de um só pedido. Um turno pertence à branch aberta na pasta onde o agente trabalha. Se o trabalho acontece na base ou se pedidos dividem uma branch, uma branch própria para cada pedido, aberta antes da primeira mudança, evita isso. A skill tem um guia curto.",
                )
            )
    if counts.get("open_without_own_commits"):
        bare = portion(counts["open_without_own_commits"], c["open"], t, f)
        notes.append(
            t(
                f"Open requests whose branches have no commit outside the base · {bare}. The work may have stopped there or moved to another branch, so their age may not be a delay.",
                f"Pedidos abertos cujas branches não têm commit fora da base · {bare}. O trabalho pode ter parado ali ou seguido em outra branch, então a idade deles pode não ser atraso.",
            )
        )
    numbered = c["numbered"]
    if c["by"] == "pattern":
        notes.append(
            t(
                f"{f(c['branches'])} branches were grouped into requests by a rule over their names.",
                f"{f(c['branches'])} branches foram agrupadas em pedidos por uma regra sobre os nomes.",
            )
        )
    elif numbered["branches"] > numbered["numbers"]:
        notes.append(
            t(
                f"Each branch counts as one request. {f(numbered['branches'])} branches carry only {f(numbered['numbers'])} different numbers, so requests may be overcounted. Collect again with --item.",
                f"Cada branch conta como um pedido. {f(numbered['branches'])} branches trazem só {f(numbered['numbers'])} números diferentes, então pode haver pedidos contados a mais. Refaça a coleta com --item.",
            )
        )
    else:
        notes.append(
            t("Each branch counts as one request.", "Cada branch conta como um pedido.")
        )
    return dict(
        title=t("What entered this report?", "O que entrou neste relatório?"),
        base=t(
            f"{f(started)} agent turns started in this repository since {year}-{month}-{day}. Each one has a single destination.",
            f"{f(started)} turnos de agente começaram neste repositório desde {day}/{month}/{year}. Cada um tem um só destino.",
        ),
        bars=[[name, n, portion(n, started, t, f)] for name, n in rows],
        scale=started,
        notes=notes,
    )


def within(rows, items, t, f):
    return dict(
        title=t(
            "How many were delivered, and how soon?",
            "Quantos foram entregues, e em quanto tempo?",
        ),
        base=t(
            f"Observed requests · {f(items)}. Each line counts those opened at least that long before the cutoff, including open and stopped ones. Requests missing from the records stay out.",
            f"Pedidos observados · {f(items)}. Cada linha conta os que abriram pelo menos esse tempo antes do corte, incluindo os abertos e os encerrados. Pedidos fora dos registros não entram.",
        ),
        bars=[
            [
                t("Within ", "Em até ")
                + (
                    f"{r['hours']} h"
                    if r["hours"] < 72
                    else f"{r['hours'] // 24} " + t("days", "dias")
                ),
                100 * r["k"] / r["n"],
                portion(r["k"], r["n"], t, f),
            ]
            for r in rows
        ],
        scale=100,
    )


ENDS = (
    ("delivered", "Delivered", "Entregues", "azul"),
    (
        "undone",
        "Reverted or failed a later check",
        "Revertidos ou reprovados depois",
        "claro",
    ),
    ("stopped", "Ended without delivery", "Encerrados sem entrega", "grafite"),
    ("open", "Still open", "Ainda abertos", "resto"),
)


def yielded(groups, t, f):
    """An efficiency ratio. It says nothing about whether the delivery was any use."""
    total = sum(g["tokens"] or 0 for g in groups.values())
    counted, calls = (
        sum(g[k] for g in groups.values()) for k in ("observed", "attempts")
    )
    lost = [groups[k] for k in ("undone", "stopped") if groups[k]["items"]]
    notes = [
        t(
            "This is efficiency, not outcome. It rises when only easy requests are taken, so read it next to the deliveries that still held after the follow-up window.",
            "Isto é eficiência, não resultado. Sobe quando só entra pedido fácil, então leia ao lado das entregas que continuaram de pé depois do prazo de acompanhamento.",
        )
    ]
    top = max(g["largest"] or 0 for g in groups.values())
    if sum(g["items"] for g in groups.values()) > 1:
        notes.append(
            t(
                f"A single request holds {f(top)} of the {f(total)} tokens. The larger that part, the more this split depends on it.",
                f"Um só pedido tem {f(top)} dos {f(total)} tokens. Quanto maior essa parte, mais a divisão depende dele.",
            )
        )
    if lost:
        kept = groups["delivered"]
        ended = kept["items"] + sum(g["items"] for g in lost)
        both = [kept, *lost]
        seen, made = (sum(g[k] for g in both) for k in ("observed", "attempts"))
        measured = f"{f(seen)}{t(' of ', ' de ')}{f(made)}"
        gone = sum(g["tokens"] or 0 for g in lost)
        spent = (kept["tokens"] or 0) + gone
        if any(g["tokens"] is None for g in both) or not spent:
            # One side without any record would read as if it had cost nothing.
            notes.append(
                t(
                    f"Requests that ended · {f(ended)}. Attempts with recorded tokens · {measured}. That is not enough to split them by outcome.",
                    f"Pedidos encerrados · {f(ended)}. Tentativas com tokens registrados · {measured}. Não basta para dividir por desfecho.",
                )
            )
        else:
            share = f"{f(kept['tokens'])}{t(' of ', ' de ')}{f(spent)}"
            if ended >= ENOUGH:
                share += f" · {rate(kept['tokens'], spent, f, 0)}"
            notes.append(
                t(
                    f"Requests that ended · {f(ended)}. Tokens in those still delivered · {share}. Attempts with recorded tokens · {measured}.",
                    f"Pedidos encerrados · {f(ended)}. Tokens nos que seguem entregues · {share}. Tentativas com tokens registrados · {measured}.",
                )
            )
        largest = max(g["largest"] or 0 for g in lost)
        if largest:
            many = sum(g["items"] for g in lost)
            notes.append(
                t(
                    f"Requests ended without a standing delivery · {f(many)}. The largest holds {f(largest)} of their {f(gone)} tokens. Stopping can be right, and work redone under another request counts here as lost.",
                    f"Pedidos encerrados sem entrega de pé · {f(many)}. O maior tem {f(largest)} dos {f(gone)} tokens deles. Parar pode ser o certo, e trabalho refeito em outro pedido aparece aqui como perdido.",
                )
            )
    elif groups["open"]["items"]:
        notes.append(
            t(
                "No request is recorded as ended without delivery. Dropped work may still sit among the open ones.",
                "Nenhum pedido consta como encerrado sem entrega. Trabalho largado pode estar entre os abertos.",
            )
        )
    return dict(
        title=t("Where did the tokens go?", "Para onde foram os tokens?"),
        base=t(
            f"{f(total)} tokens recorded in {f(counted)} of {f(calls)} attempts, by where each request stands now. Permission checks and cache reads stay out.",
            f"{f(total)} tokens registrados em {f(counted)} de {f(calls)} tentativas, pela situação atual de cada pedido. Checagens de permissão e leituras de cache ficam fora.",
        ),
        strip=[
            [
                t(en, br),
                100 * groups[k]["tokens"] / total,
                rate(groups[k]["tokens"], total, f),
                f"{f(groups[k]['tokens'])} tokens · {f(groups[k]['items'])} "
                + (
                    t("request", "pedido")
                    if groups[k]["items"] == 1
                    else t("requests", "pedidos")
                ),
                color,
            ]
            for k, en, br, color in ENDS
            if groups[k]["tokens"]
        ],
        notes=notes,
    )


def gaps(found, total, t, f):
    """Where the unexplained time falls. The events on each side are facts, a cause is not."""
    rows = []
    for g in found[:5]:
        pair = g["after"], g["before"]
        if pair in PAIRS:
            name = t(*PAIRS[pair])
        else:
            a, b = (t(*EVENTS.get(k, (k, k))) for k in pair)
            name = t(f"From {a} to {b}", f"De {a} até {b}")
        rows.append([name, g["seconds"], held(g["seconds"], g["requests"], t, f)])
    rest = sum(g["seconds"] for g in found[5:])
    if rest:
        rows.append([t("Other gaps", "Outros intervalos"), rest, span(rest, f)])
    return dict(
        base=t(
            f"{span(total, f)} without recorded work or wait, split by the events on each side. The records do not say what happened in between.",
            f"{span(total, f)} sem trabalho nem espera registrados, divididos pelos eventos de cada lado. Os registros não dizem o que houve no meio.",
        ),
        bars=rows,
    )


def quiet(r, t, f):
    known, day, three = r["known"], r["over_24h"], r["over_72h"]
    left = r["open"] - known
    return dict(
        title=t(
            "How long have open requests been quiet?",
            "Há quanto tempo os abertos estão parados?",
        ),
        base=t(
            f"Time since the last recorded agent turn, for {f(known)} of {f(r['open'])} open requests. Quiet is not abandoned: people may be working outside the records.",
            f"Tempo desde o último turno de agente registrado, em {f(known)} de {f(r['open'])} pedidos abertos. Parado não é abandonado: pode haver trabalho fora dos registros.",
        ),
        bars=[
            [t("Under 24 h", "Menos de 24 h"), known - day, f(known - day)],
            [
                t("24 h to under 72 h", "De 24 h a menos de 72 h"),
                day - three,
                f(day - three),
            ],
            [t("72 h or more", "72 h ou mais"), three, f(three)],
        ],
        scale=known,
        notes=[
            t(
                f"Open requests without a recorded end for every turn, or without turns · {f(left)}. How long they have been quiet is unknown.",
                f"Pedidos abertos sem turno, ou com turno sem fim registrado · {f(left)}. O tempo parado deles é desconhecido.",
            )
        ]
        if left
        else [],
    )


def shipped(r, t, f):
    before, after = r["before_s"], r["total_s"]
    return dict(
        title=t("How long from merge to live?", "Quanto tempo do merge até o ar?"),
        base=t(
            f"{portion(r['k'], r['n'], t, f)} deliveries have a release record. Median {span(r['median_s'], f)}, longest {span(r['longest_s'], f)}.",
            f"{portion(r['k'], r['n'], t, f)} entregas têm registro de publicação. Mediana de {span(r['median_s'], f)}, maior de {span(r['longest_s'], f)}.",
        ),
        strip=strip(
            [
                (t("Opening to merge", "Da abertura ao merge"), before, "azul"),
                (t("Merge to live", "Do merge ao ar"), after, "grafite"),
            ],
            before + after,
            f,
        ),
    )


def checking(checks, work, t, f):
    k, n = checks["attempts"], checks["attempts"] + work["attempts"]
    rows = [[t("Turns", "Turnos"), 100 * k / n, portion(k, n, t, f)]]
    for name, key, shown in (
        (t("Agent time", "Tempo de agente"), "time_s", lambda x: span(x, f)),
        ("Tokens", "tokens", f),
    ):
        a, b = checks[key]["known_sum"], work[key]["known_sum"]
        # Without other attempts the checks are the whole. Without a record they are not.
        if b is None and not work["attempts"]:
            b = 0
        if a is not None and b is not None and a + b:
            total = a + b
            rows.append(
                [
                    name,
                    100 * (a / total),
                    f"{shown(a)}{t(' of ', ' de ')}{shown(total)} · {rate(a, total, f)}",
                ]
            )
    return dict(
        title=t(
            "How much is automatic permission checking?",
            "Quanto é checagem automática de permissão?",
        ),
        base=t(
            f"{f(k)} of {f(n)} linked turns are one agent checking whether to allow what another wants to run. They stay out of every count of attempts below. Time and tokens cover the turns that recorded them.",
            f"{f(k)} de {f(n)} turnos ligados são um agente conferindo se libera o que outro quer executar. Eles ficam fora das contagens de tentativas abaixo. Tempo e tokens cobrem os turnos que têm registro.",
        ),
        bars=rows,
        scale=100,
    )


def chapters(d, b):
    """New sections first, in the order a reader needs them. Each split keeps its gaps."""
    t, f = insights.language(b)
    c = d.get("collection")
    found = [covered(c, t, f)] if c and c["matches"] else []
    if c and not c["matches"]:
        b["limits"].append(
            t(
                "The coverage.json beside the events describes another file or a later cutoff, or does not add up. Its counts were ignored.",
                "O coverage.json ao lado dos eventos descreve outro arquivo ou um corte posterior, ou não fecha a conta. As contagens dele foram ignoradas.",
            )
        )
    for scope, v in d["scopes"].items():
        area = (
            t("Product", "Produto") if scope == "product" else t("Process", "Processo")
        )
        rows = [r for r in v.get("delivered_within") or [] if r["n"]]
        fresh = []
        if rows:
            fresh.append(within(rows, v["items"], t, f))
        spent = v.get("tokens_by_end") or {}
        if any(g["tokens"] for g in spent.values()):
            fresh.append(yielded(spent, t, f))
        for kind, label in (
            ("delivered", t("Delivered", "Entregues")),
            ("open", t("Open", "Abertos")),
            ("stopped", t("Other outcomes", "Outros desfechos")),
        ):
            g = v["timeline"]["cohorts"][kind]
            split = [scope, kind]
            fresh += [x for x in b["chapters"] if x.get("partition_for") == split]
            if g.get("gaps"):
                title = t(
                    f"{label} · where does the unexplained time fall?",
                    f"{label} · onde cai o tempo sem explicação?",
                )
                fresh.append(
                    dict(gaps(g["gaps"], g["seconds"]["unknown"], t, f), title=title)
                )
        if (v.get("idle") or {}).get("known"):
            fresh.append(quiet(v["idle"], t, f))
        if (v.get("live") or {}).get("k"):
            fresh.append(shipped(v["live"], t, f))
        if (v.get("checks") or {}).get("attempts"):
            fresh.append(checking(v["checks"], v["attempts"], t, f))
        found += [
            x if x.get("partition_for") else dict(x, title=area + " · " + x["title"])
            for x in fresh
        ]
    return found + [x for x in b["chapters"] if x not in found]


def cards(d, b):
    """Four numbers that hold without a complete record. None when the scope is mixed."""
    t, f = insights.language(b)
    if len(d["scopes"]) != 1:
        return None
    v = next(iter(d["scopes"].values()))
    if not v.get("delivered_within"):
        return None
    n = v["items"]
    first, still = v["delivered_within"][0], v["idle"]
    c = d.get("collection") or {}
    linked = c.get("counts", {})
    timed = v["attempts"]
    return [
        [
            t("Delivered", "Entregues"),
            portion(v["states"].get("published", 0), n, t, f),
            t(
                "Observed requests, as they stand now.",
                "Pedidos observados, como estão agora.",
            ),
        ],
        [
            t("Delivered within 24 h", "Entregues em até 24 h"),
            portion(first["k"], first["n"], t, f) if first["n"] else None,
            t(
                "Requests opened at least 24 h before the cutoff.",
                "Pedidos abertos pelo menos 24 h antes do corte.",
            ),
        ],
        [
            t("Open and quiet for 24 h", "Abertos e parados há 24 h"),
            portion(still["over_24h"], still["known"], t, f)
            if still["known"]
            else None,
            t(
                "Since the last recorded agent turn.",
                "Desde o último turno de agente registrado.",
            ),
        ],
        [
            t("Agent turns linked", "Turnos de agente ligados"),
            portion(linked["turns_linked"], linked["turns_started"], t, f),
            t("The rest is explained below.", "O restante está explicado abaixo."),
        ]
        if c.get("matches") and linked.get("turns_linked")
        else [
            t("Attempts with duration", "Tentativas com duração"),
            portion(timed["time_s"]["observed"], timed["attempts"], t, f)
            if timed["attempts"]
            else None,
            t(
                "Failures without a duration still count.",
                "As falhas sem duração continuam na conta.",
            ),
        ],
    ]
