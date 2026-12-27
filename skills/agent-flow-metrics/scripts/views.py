"""Default decision briefs. No model calls. Custom localization is an optional final pass."""

import re

import timeline
from common import check

WORDS = {
    "nav": ("Sections", "Seções"),
    "overview": ("Overview", "Resumo"),
    "evidence": ("Evidence", "Evidências"),
    "decision": ("Decision", "Decisão"),
    "limits": ("Limits", "Limites"),
    "missing": ("No data", "Sem dado"),
    "next": ("What needs a decision", "O que falta decidir"),
    "inspect": ("Inspect", "Ver"),
    "findings": ("What the records show", "O que os registros mostram"),
    "trial": ("How to test the change", "Como testar a mudança"),
    "boundary": ("What remains unknown", "O que falta medir"),
    "change": ("Change", "Mudança"),
    "hypothesis": ("Hypothesis", "Hipótese"),
    "measure": ("Measure", "Medição"),
    "guardrail": ("Protect", "Preservar"),
    "stop": ("Stop if", "Parar se"),
    "rollback": ("Undo", "Reverter"),
    "records": ("Other records", "Outros registros"),
    "left": (
        "Sections that are only in the HTML report",
        "Seções que estão só no relatório em HTML",
    ),
}


def build(mode, d, lang, product, when):
    pt = lang.lower().split("-")[0] == "pt"

    def t(a, b):
        return b if pt else a

    def ratio(k, n):
        return f"{k} de {n}" if pt and n else f"{k} of {n}" if n else None

    def val(x):
        return ratio(x["k"], x["n"])

    def fmt(x):
        if x is None:
            return None
        return f"{x:.2f}".replace(".", ",") if pt else f"{x:.2f}"

    def whole(x):
        value = f"{int(x):,}"
        return value.replace(",", ".") if pt else value

    def minutes(x):
        if x is None:
            return None
        m, s = divmod(round(x), 60)
        return f"{m} min {s} s" if m else f"{s} s"

    labels = {k: t(*v) for k, v in WORDS.items()}
    miss = labels["missing"]
    b = dict(
        labels=labels,
        lang=lang,
        product=product,
        time=when,
        label=t("Agent workflows", "Fluxos de agentes"),
        source=t(
            "Local snapshot. Source fingerprints and counts are in metrics.json.",
            "Recorte local. O arquivo metrics.json identifica as fontes e as contagens.",
        ),
        excluded=t(
            "No extrapolation beyond the sample.", "Os resultados valem para a amostra."
        ),
    )
    cards = []
    details = []
    limits = []

    def card(name, n, note):
        cards.append([name, n, note])

    def detail(*parts):
        details.append(list(parts))

    def act(*parts):
        b["action"] = dict(
            zip(
                ("change", "hypothesis", "measure", "guardrail", "stop", "rollback"),
                parts,
                strict=True,
            )
        )

    def head(title, sit):
        b.update(title=title, situation=sit)

    def generic():
        act(
            t("Link requests to outcomes", "Ligar pedidos aos resultados"),
            t(
                "Matching the same work can isolate where the process changes.",
                "Seguir os mesmos pedidos pode revelar onde o processo muda.",
            ),
            t(
                "Replay the same inputs with one change at a time.",
                "Repetir os mesmos casos mudando uma variável por vez.",
            ),
            t(
                "Keep the independent final check.",
                "Manter a verificação final independente.",
            ),
            t(
                "A new failure appears or a case drops out.",
                "Aparecer uma nova falha ou faltar um caso.",
            ),
            t("Return to the original process.", "Retomar o processo anterior."),
        )

    generic()
    if mode in ("sessions", "trends", "study", "graph"):
        pass
    elif mode in ("repo", "inventory"):
        c = d["signals"]
        head(
            t(
                "The files show what to check next. Adoption is still unknown.",
                "Os arquivos dão pistas. Falta confirmar o uso.",
            ),
            t("Repository inventory", "Inventário do repositório"),
        )
        card(
            t("Matching paths", "Arquivos com sinais"),
            ratio(d["matched"], d["scanned"]),
            t("Each path counted once.", "Cada caminho conta uma vez."),
        )
        card(
            t("Evaluation files", "Avaliações"),
            c["evaluations"],
            t(
                "Names matching evaluation patterns.",
                "Nomes compatíveis com avaliações.",
            ),
        )
        card(
            t("Confirmed use", "Uso confirmado"),
            None,
            t("Requires a record for each request.", "Exige registro por pedido."),
        )
        detail(
            t("Instructions", "Instruções"),
            t(
                "Check which version agents received.",
                "Confira a versão que chegou aos agentes.",
            ),
            t(
                "Matching files for instructions and routines",
                "Arquivos com orientações e rotinas",
            )
            + f" · {c['instructions']} / {c['routines']}",
        )
        detail(
            t("Delivery", "Entrega"),
            t(
                "Trace the release to a test result.",
                "Ligue a entrega ao resultado do teste.",
            ),
            t(
                "Test, integration and review files",
                "Arquivos de teste, integração e revisão",
            )
            + f" · {c['tests']} / {c['integration']} / {c['review']}",
        )
        names = t(
            [
                "Instructions",
                "Routines",
                "Evaluations",
                "Tests",
                "Integration",
                "Review",
                "Telemetry",
            ],
            [
                "Instruções",
                "Rotinas",
                "Avaliações",
                "Testes",
                "Integração",
                "Revisão",
                "Medição",
            ],
        )
        b["table"] = [
            t("Where to look", "Onde procurar"),
            t(
                "A path may match several rules.",
                "Um arquivo pode atender a mais de uma regra.",
            ),
            [t("Practice", "Prática"), t("Matches", "Arquivos")],
            list(map(list, zip(names, c.values()))),
        ]
        limits.append(
            t(
                "External tools, actual use and delivery speed need operational data.",
                "Ferramentas externas, uso e prazo de entrega exigem dados da operação.",
            )
        )
    elif mode == "teams":
        g = d["overall"]
        seg = d["segments"]
        head(
            t(
                "The relationship reverses inside each group.",
                "A relação se inverte dentro de cada grupo.",
            )
            if d["reversal"]
            else t(
                "Team comparisons alone cannot establish an effect.",
                "A comparação entre equipes deixa a causa em aberto.",
            ),
            t("One observation per team", "Uma observação por equipe"),
        )
        card(
            t("Teams", "Equipes"),
            g["n"],
            t("Each team has equal weight.", "Cada equipe tem o mesmo peso."),
        )
        card(
            t("Rank correlation", "Correlação por postos"),
            fmt(g["rho"]),
            t("Spearman, with ties averaged.", "Spearman com média nos empates."),
        )
        card(
            t("Groups", "Grupos"),
            len(seg),
            t("Compare similar work first.", "Compare trabalhos semelhantes."),
        )
        outcome = d.get("outcome")
        unit = d.get("unit") or {
            "throughput": t("Output", "Volume entregue"),
            "lead-time": t("Lead time", "Prazo de entrega"),
        }.get(outcome, t("Delivery", "Entrega"))
        direction = {
            "throughput": t(
                "Higher values mean more output.",
                "Valores maiores indicam mais entregas.",
            ),
            "lead-time": t(
                "Shorter times mean faster delivery.",
                "Prazos menores indicam entregas mais rápidas.",
            ),
        }.get(
            outcome,
            t(
                "Define the unit and direction before interpreting the sign.",
                "Defina a unidade e a direção antes de interpretar o sinal.",
            ),
        )
        b["situation"] += " · " + unit
        detail(
            t("Direction", "Direção"),
            direction,
            t(
                "The overall pattern changes sign inside every segment.",
                "Em cada grupo, a relação tem sinal contrário ao do conjunto.",
            )
            if d["reversal"]
            else t(
                "Compare like tasks before discussing adoption.",
                "Compare tarefas semelhantes antes de discutir adoção.",
            ),
        )
        detail(
            t("Precision", "Precisão"),
            t(
                "Small groups are exploratory.",
                "Grupos pequenos permitem uma leitura inicial.",
            ),
            t(
                "Below four teams or with no variation the coefficient is withheld. Under ten is a small sample.",
                "O cálculo exige quatro equipes e variação. Menos de dez é uma amostra pequena.",
            ),
        )
        b["table"] = [
            t("Within each group", "Dentro de cada grupo"),
            t("One period", "Um período"),
            [t("Group", "Grupo"), t("Teams", "Equipes"), "Spearman"],
            [[k, v["n"], fmt(v["rho"])] for k, v in list(seg.items())[:15]],
        ]
        limits.append(
            t(
                "Team size, work mix and reviewer changes could explain the association.",
                "Tamanho da equipe, tipo de trabalho e troca de revisor podem explicar a associação.",
            )
        )
        act(
            t(
                "Repeat the comparison within teams",
                "Repetir a comparação dentro de cada equipe",
            ),
            t(
                "The work mix may explain the aggregate trend.",
                "A composição do trabalho pode explicar a tendência geral.",
            ),
            t(
                f"Compare the same outcome ({unit}) within each work class before and after rollout.",
                f"Comparar a mesma medida ({unit}) em cada classe de tarefa antes e depois da adoção.",
            ),
            t(
                "Track escaped defects and work left open.",
                "Acompanhar falhas após a entrega e pedidos em aberto.",
            ),
            t(
                "The comparison loses coverage or quality falls.",
                "A comparação perder cobertura ou a qualidade cair.",
            ),
            t("Keep the previous workflow.", "Manter o fluxo anterior."),
        )
    elif mode == "reviews":
        k = d["extra_diagnoses"]["k"]
        n = d["extra_diagnoses"]["n"]
        head(
            t(
                f"A second review added {k} diagnoses in {n} checked cases.",
                f"A segunda revisão acrescentou {k} diagnósticos em {n} casos conferidos.",
            )
            if n
            else t(
                "The added value of a second review is unknown.",
                "Faltam diagnósticos confirmados para avaliar a segunda revisão.",
            ),
            t("Matched reviews of the same version", "Revisões da mesma versão"),
        )
        card(
            t("Additional diagnoses", "Novos diagnósticos"),
            val(d["extra_diagnoses"]),
            t(
                "The first reviewer missed the known defect.",
                "O primeiro revisor deixou passar o defeito conhecido.",
            ),
        )
        card(
            t("New justified blocks", "Novos vetos corretos"),
            val(d["extra_correct_veto"]),
            t("The first reviewer had approved.", "O primeiro revisor tinha aprovado."),
        )
        card(
            t("Extra false alarms", "Alarmes falsos a mais"),
            val(d["extra_alarms"]),
            t(
                "Clean controls approved by the first and blocked by the second, over all clean pairs.",
                "Controles corretos que só o segundo barrou, sobre todos os pares de controle.",
            ),
        )
        detail(
            t("Agreement", "Concordância"),
            val(d["agreement"]) or miss,
            t(
                "The same decision may hide different reasons.",
                "Os revisores podem concordar por motivos diferentes.",
            ),
        )
        detail(
            t("Both found the same defect", "Os dois acharam o defeito"),
            val(d["both"]) or miss,
            t("Pairs with missing reasons", "Pares sem motivo confirmado")
            + f" · {d['reasons_missing']}",
        )
        limits.append(
            t(
                "Repeats share a base. Inspect the grouped counts and control intervals before changing review policy.",
                "Repetições compartilham uma tarefa. Confira os intervalos por tarefa antes de alterar a revisão.",
            )
        )
    elif mode == "cases":
        s = list(d["flows"].items())
        comp = list(d["comparisons"].values())
        total = sum(r["summary"]["n"] for _, r in s)
        delivered = sum(r["summary"]["delivered"] for _, r in s)
        qualified = sum(r["summary"]["qualified"] for _, r in s)
        head(
            t(
                f"{qualified} of {delivered} deliveries have a usable quality check.",
                f"Há verificação de qualidade válida para {qualified} de {delivered} entregas.",
            )
            if delivered
            else t(
                "No deliveries were recorded. Check the expected decisions.",
                "Não há entregas registradas. Confira as decisões esperadas.",
            ),
            t("One row per case and workflow", "Uma linha por caso e fluxo"),
        )
        card(
            t("Delivered", "Entregas"),
            ratio(delivered, total),
            t("Includes all supplied flows.", "Inclui todos os fluxos enviados."),
        )
        card(
            t("Checked", "Conferidas"),
            ratio(qualified, delivered),
            t(
                "Failures count immediately. Passing requires the full window.",
                "A falha conta de imediato. O acerto exige a janela completa.",
            ),
        )
        single = comp[0] if len(comp) == 1 else {}
        card(
            t("Cash return", "Retorno em caixa"),
            fmt(single.get("cash_roi")),
            t(
                "Ratio to investment. Requires one complete financial comparison.",
                "Razão sobre o investimento. Exige uma comparação financeira completa.",
            ),
        )
        for name, r in s[:6]:
            v = r["summary"]
            tokens = v["tokens"]
            observed = tokens["observed"]
            qty = whole(tokens["known_sum"]) if observed else miss
            human = v["human_minutes"]

            def covered(x, n):
                return (
                    " · "
                    + (x or miss)
                    + " · "
                    + t("cases", "casos")
                    + " "
                    + ratio(n, v["n"])
                )

            detail(
                name,
                t(
                    "Passed independent follow-up",
                    "Passaram na verificação independente",
                )
                + " · "
                + (ratio(v["good"], v["qualified"]) or miss),
                t("First pass", "Aprovação de primeira")
                + " · "
                + (val(v["first_pass"]) or miss),
                t("Correct decisions", "Decisões corretas")
                + " · "
                + (val(v["decision"]) or miss),
                t("Median minutes to delivery", "Minutos até a entrega na mediana")
                + covered(fmt(v["median_elapsed_min"]), v["timed_deliveries"]),
                t("Human minutes", "Minutos de trabalho humano")
                + covered(fmt(human["known_sum"]), human["observed"]),
                t("Transitions without progress", "Transições sem progresso")
                + covered(
                    ratio(v["reported_stalls"], v["transitions_checked"]),
                    v["progress_coverage"],
                ),
                t("Failed tests", "Testes com falha")
                + covered(val(v["failures"]), v["test_coverage"]),
                "Tokens" + covered(qty, observed),
            )
        if len(s) > 6:
            limits.append(
                t(
                    "The first six flows are expanded here. All flows appear in metrics.json.",
                    "Há detalhes dos seis primeiros fluxos. Todos estão em metrics.json.",
                )
            )
        if single:
            losses = single["reference_only"]
            gains = single["alternative_only"]
            paired = single["quality_pairs"]
            if paired and (losses or gains):
                alternative = next(iter(d["comparisons"]))
                baseline = d["baseline"]
                if losses and gains:
                    headline = t(
                        "Each route passed cases that the other missed.",
                        "Cada fluxo passou em casos que o outro perdeu.",
                    )
                else:
                    route = baseline if losses else alternative
                    count = losses + gains
                    headline = (
                        t(
                            f"Only {route} passed the check on one matched case.",
                            f"Em um dos casos, só {route} passou na verificação.",
                        )
                        if count == 1
                        else t(
                            f"Only {route} passed the check on {count} matched cases.",
                            f"Em {count} casos, só {route} passou na verificação.",
                        )
                    )
                head(
                    headline,
                    t("Reference and alternative", "Referência e alternativa")
                    + " · "
                    + baseline
                    + " / "
                    + alternative
                    + " · "
                    + str(paired)
                    + (
                        t(" verified pairs", " pares conferidos")
                        if paired != 1
                        else t(" verified pair", " par conferido")
                    ),
                )
            if single["paired_by_kind"]:
                counts = []
                for kind, x in list(single["paired_by_kind"].items())[:8]:
                    pair_counts = ratio(x["checked"], x["matched"])
                    disagreements = (
                        (str(x["reference_only"]) + " / " + str(x["alternative_only"]))
                        if x["checked"]
                        else miss
                    )
                    counts.append(kind + " · " + pair_counts + " · " + disagreements)
                detail(
                    t(
                        "Did the result depend on the work?",
                        "O resultado muda por tipo de tarefa?",
                    ),
                    t(
                        "Checked pairs, then passes exclusive to the reference and to the alternative.",
                        "Pares conferidos, seguidos dos acertos exclusivos da referência e da alternativa.",
                    ),
                    *counts,
                )
                if len(single["paired_by_kind"]) > 8:
                    limits.append(
                        t(
                            "The first eight task classes appear here. See metrics.json for all classes.",
                            "A lista mostra as oito primeiras classes. Veja todas em metrics.json.",
                        )
                    )
            if losses:
                act(
                    t(
                        "Trace the cases that only passed on the reference",
                        "Investigar os casos que só passaram na referência",
                    ),
                    t(
                        "A faster route may hide a failure in one task class.",
                        "Uma rota mais rápida pode esconder uma falha em um tipo de tarefa.",
                    ),
                    t(
                        "Replay the same inputs by class and count independently confirmed outcomes.",
                        "Repetir os mesmos pedidos por classe e contar os resultados confirmados de forma independente.",
                    ),
                    t(
                        "Freeze the judge and follow-up window.",
                        "Manter o revisor e a janela de acompanhamento.",
                    ),
                    t(
                        "A new serious defect appears or a pair loses evidence.",
                        "surgir uma falha grave ou faltar evidência de um dos lados.",
                    ),
                    t(
                        "Retain the reference route for affected work.",
                        "Manter a referência nas tarefas afetadas.",
                    ),
                )
        if len(s) == 1:
            detail(
                t("Comparison", "Comparação"),
                t("A reference flow is missing.", "Falta o fluxo de referência."),
                t(
                    "Pair by original case and work type.",
                    "Compare o mesmo pedido e tipo de tarefa.",
                ),
            )
        b["table"] = [
            t("Follow-up by workflow", "Acompanhamento por fluxo"),
            t("Counts at the cutoff", "Contagens até o corte"),
            [
                t("Flow", "Fluxo"),
                t("Cases", "Casos"),
                t("Delivered", "Entregas"),
                t("Checked", "Conferidas"),
                t("Passed", "Passaram"),
            ],
            [
                [
                    name,
                    *[r["summary"][k] for k in ("n", "delivered", "qualified")],
                    r["summary"]["good"] if r["summary"]["qualified"] else None,
                ]
                for name, r in s[:15]
            ],
        ]
        if single:
            detail(
                t("Same cases", "Mesmos pedidos"),
                t("Matched pairs", "Pares comparáveis") + f" · {single['matched']}",
                t(
                    "Pairs with checks on both sides",
                    "Pares com os dois lados conferidos",
                )
                + f" · {single['quality_pairs']}",
                t(
                    "Only the reference passed / only the alternative passed",
                    "Só a referência passou / só a alternativa passou",
                )
                + (
                    f" · {single['reference_only']} / {single['alternative_only']}"
                    if single["quality_pairs"]
                    else " · " + miss
                ),
            )

            def measured(field):
                return fmt(single.get(field)) or miss

            detail(
                t("Time on matched work", "Tempo em pedidos comparáveis"),
                t(
                    "Pairs passing both checks with elapsed time",
                    "Pares aprovados nos dois fluxos com tempo registrado",
                )
                + f" · {single['timed_good_pairs']}",
                t(
                    "Mean minutes saved on these pairs",
                    "Minutos poupados em média nesses pares",
                )
                + " · "
                + measured("mean_minutes_saved"),
                t(
                    "Total human minutes saved across all matched cases",
                    "Minutos humanos poupados no total dos pares",
                )
                + " · "
                + measured("human_minutes_saved"),
            )
            if single.get("operating_cost"):
                currency = single["basis"][0]
                base, alt = map(fmt, single["operating_cost"])
                detail(
                    t("Cash ledger", "Conta de caixa") + " · " + currency,
                    t(
                        "Reference and alternative costs, including failures",
                        "Custos da referência e da alternativa, incluindo falhas",
                    )
                    + f" · {base} / {alt}",
                    t("Operating difference", "Diferença operacional")
                    + " · "
                    + measured("cash_delta"),
                    t(
                        "Other benefit, investment and net result",
                        "Benefício adicional, investimento e resultado líquido",
                    )
                    + " · "
                    + " / ".join(
                        measured(k) for k in ("other_benefit", "investment", "net_cash")
                    ),
                )
            if single["small_sample"] or not single["consistent_protocol"]:
                limits.append(
                    t(
                        "Small or unmatched protocol sample. Keep the decision at pilot scale.",
                        "A amostra é pequena ou falta um protocolo comum. Limite a decisão ao piloto.",
                    )
                )
        limits.append(
            t(
                "Observed differences do not isolate the workflow. Check task mix, reviewers and unpaired cases.",
                "Confira o tipo de tarefa, o revisor e os casos sem par antes de atribuir diferenças ao fluxo.",
            )
        )
    elif mode == "events":
        # Metrics saved by 0.5.0 or earlier lack these two fields.
        waited = any(
            timeline.recorded(g)
            for r in d["scopes"].values()
            for g in r["timeline"]["cohorts"].values()
        )
        # They cannot tell that nobody recorded a wait.
        d = dict(dict(provisional=None, wait_events=waited or None), **d)
        # Automatic permission checks have their own section.
        a = sum(i["attempts"]["attempts"] for i in d["scopes"].values())
        head(
            t(
                "The attempt count matches the source.",
                "A contagem de tentativas confere com a fonte.",
            )
            if d["source_reconciled"]
            else t(
                "The attempt count still needs reconciliation.",
                "Falta conciliar as tentativas com a fonte.",
            ),
            t(
                "Requests and attempts are counted separately",
                "Pedidos e tentativas têm contagens próprias",
            ),
        )
        outputs = d["scopes"]
        timed = sum(i["attempts"]["time_s"]["observed"] for i in outputs.values())
        card(
            t("Attempts", "Tentativas"),
            a,
            t(
                "Inclusive parents excluded.",
                "Totais que já incluem os filhos ficam de fora.",
            ),
        )
        card(
            t("With duration", "Com duração"),
            ratio(timed, a),
            t(
                "Untimed failures stay in the count.",
                "As falhas sem duração continuam na conta.",
            ),
        )
        card(
            t("Missing attempts", "Tentativas ausentes"),
            d["missing_attempts"],
            t(
                "Against the declared source total.",
                "Em relação ao total informado na origem.",
            ),
        )
        rows = []
        for key, r in outputs.items():
            name = (
                t("Product", "Produto")
                if key == "product"
                else t("Process", "Processo")
            )
            detail(
                name,
                t("Completion", "Conclusão")
                + " · "
                + (val(r["completion"]) if r["completion"] else miss),
                t("Median time to delivery", "Prazo mediano até a entrega")
                + " · "
                + (minutes(r["median_to_delivery_s"]) or miss),
                t(
                    "Still awaiting publication after approval",
                    "Aguardam publicação após o aceite",
                )
                + f" · {r['approved_waiting']}",
            )
            q = r["attempts"]
            tokens = q["tokens"]
            progress = r["progress_observed"]
            stalled = r["stall_signals"]
            detail(
                name + " · " + t("Capacity", "Capacidade"),
                t(
                    "Signals of no progress among checked attempts",
                    "Sinais de falta de progresso entre tentativas conferidas",
                )
                + " · "
                + (ratio(stalled["attempts"], progress) if stalled else miss),
                t(
                    "Attempts with progress evidence",
                    "Tentativas com registro de progresso",
                )
                + " · "
                + (ratio(progress, q["attempts"]) or miss),
                t("Restarts and recoveries", "Reinícios e recuperações")
                + f" · {r['restarts']} / {r['recoveries']}",
                t("Known tokens", "Tokens registrados")
                + " · "
                + (whole(tokens["known_sum"]) if tokens["observed"] else miss),
                t("Attempts with token counts", "Tentativas com contagem de tokens")
                + " · "
                + (ratio(tokens["observed"], q["attempts"]) or miss),
                t(
                    "Exclusive work summed and wall time covered across requests",
                    "Trabalho somado e tempo ativo sem duplicar pedidos em paralelo",
                )
                + " · "
                + (minutes(q["time_s"]["known_sum"]) or miss)
                + " / "
                + (minutes(q["active_s"]) or miss),
            )
            rows.append(
                [
                    name,
                    r["items"],
                    r["attempts"]["attempts"],
                    r["attempts"]["failed"],
                    r["verified_after_window"],
                ]
            )
        b["table"] = [
            t("Work by scope", "Trabalho por área"),
            t("Original requests", "Pedidos originais"),
            [
                t("Scope", "Área"),
                t("Requests", "Pedidos"),
                t("Attempts", "Tentativas"),
                t("Failures", "Falhas"),
                t("Verified", "Verificados"),
            ],
            rows,
        ]
        detail(
            t("Repetition", "Repetição"),
            t(
                "A retry may bring new evidence.",
                "Uma nova tentativa pode trazer informação.",
            ),
            t(
                "Only unchanged states with explicit evidence of no progress count as stall signals.",
                "Só conta como sinal de repetição o estado igual com registro explícito de que nada novo surgiu.",
            ),
        )
        if d["selection"] != "all-starts" or not d["source_reconciled"]:
            limits.append(
                t(
                    "Completion requires all starts and a reconciled count. A published-only sample cannot support it.",
                    "Para medir conclusão, inclua todos os pedidos iniciados e confira as tentativas na origem.",
                )
            )
    else:
        from panels import dashboard

        dashboard(d, b, head, card, act, detail, limits, t, ratio, fmt, minutes)
    if b.get("table") and len(b["table"][3]) == 15:
        limits.append(
            t(
                "The table shows up to 15 rows. See metrics.json for all groups.",
                "A tabela exibe até 15 linhas. Veja todos os grupos em metrics.json.",
            )
        )
    from decisions import enhance

    return enhance(mode, d, dict(b, cards=cards, details=details, limits=limits))


def localize(original, copy, lang):
    check(
        re.fullmatch(r"[a-zA-Z]{2,3}(?:-[a-zA-Z0-9]{2,8})*", lang),
        "Invalid language tag",
    )

    def same(a, b):
        check(type(a) is type(b), "Translation changed a type")
        if isinstance(a, dict):
            check(a.keys() == b.keys(), "Translation changed fields")
            for k in a:
                same(a[k], b[k])
        elif isinstance(a, list):
            check(len(a) == len(b), "Translation changed row counts")
            for s, t in zip(a, b):
                same(s, t)
        elif isinstance(a, str):
            check(
                b.strip() and re.findall(r"-?\d+", a) == re.findall(r"-?\d+", b),
                "Translation changed numbers or removed text",
            )
        else:
            check(a == b, "Translation changed data")

    same(original, copy)
    check(
        original["product"] == copy["product"] and original["time"] == copy["time"],
        "Keep the product and timestamp",
    )
    return dict(copy, lang=lang)
