"""Bring paired experiments into an operations report without pooling populations."""

from insights import language


def lab(b, insights):
    t, f = language(b)
    tests = insights.get("experiments", {})
    pages = []
    rules = tests.get("rules", {})
    rec = rules.get("recheck")
    if rec and rec["n"]:
        n = rec["n"]
        base = rec["bases"]
        x, y = rec["original"]
        u, v = rec["independent"]
        same = rec["shared"]
        left = rec["reference_only"]
        right = rec["candidate_only"]
        changed = rec["changed"]
        pages.append(
            dict(
                title=t(
                    "Did the rules survive a second evaluation?",
                    "O ganho das regras se manteve com outra avaliação?",
                ),
                base=t(
                    f"Panel · A1. Same outputs, {n} pairs from {base} task families. The last row counts failed checks, not outputs.",
                    f"Painel · A1. Mesmas versões, {n} pares de {base} famílias de tarefas. A última linha conta falhas nos testes. Cada versão pode ter várias.",
                ),
                columns=[
                    t("Evaluation", "Avaliação"),
                    t("Without rules", "Sem regras"),
                    t("With rules", "Com regras"),
                ],
                rows=[
                    [
                        t("Passed originally", "Aprovações originais"),
                        f"{x}/{n}",
                        f"{y}/{n}",
                    ],
                    [
                        t("Passed independently", "Aprovações independentes"),
                        f"{u}/{n}",
                        f"{v}/{n}",
                    ],
                    [
                        t("Failed checks", "Falhas nos testes"),
                        f(same + left),
                        f(same + right),
                    ],
                ],
                notes=[
                    t(
                        f"Of the failed checks, {same} coincide, {left} appear only without rules and {right} only with them. The failure set changed in {changed} of {n} pairs. Check retained and newly introduced failures before rolling out a rule.",
                        f"Há {same} falhas em comum, {left} exclusivas da versão sem regras e {right} exclusivas da versão com regras. Em {changed} dos {n} pares mudou o conjunto de falhas. Compare o que desapareceu com o que surgiu antes de adotar uma regra.",
                    )
                ],
            )
        )

    def whole(test):
        return (
            test
            and test["pairs"]
            and not any(test["unmatched"])
            and all(
                test[k] and test[k]["n"] == test["pairs"]
                for k in ("tokens", "seconds", "passed")
            )
        )

    def row(label, test, arm):
        return [
            label,
            f"{test['passed'][arm]}/{test['pairs']}",
            f(test["seconds"][arm]),
            f(test["tokens"][arm]),
        ]

    cols = [
        t("Configuration", "Configuração"),
        t("Passed", "Aprovações"),
        t("Seconds", "Segundos"),
        "Tokens",
    ]
    medium = tests.get("medium-high")
    groups = [
        ("medium-repeat", t("Medium again", "Médio repetido")),
        ("medium-low", t("Low", "Baixo")),
        ("medium-high", t("High", "Alto")),
    ]
    if (
        all(whole(tests.get(key)) for key, _ in groups)
        and len(
            {
                (
                    tests[k]["pairs"],
                    *(
                        tests[k][m]["reference"]
                        for m in ("passed", "seconds", "tokens")
                    ),
                )
                for k, _ in groups
            }
        )
        == 1
    ):
        higher = medium["seconds"]["higher"]
        n = medium["pairs"]
        delta = f(medium["tokens"]["net"])
        pages.append(
            dict(
                title=t(
                    "How much did repeating the baseline change the result?",
                    "Quanto o resultado variou sem trocar o esforço?",
                ),
                base=t(
                    f"Panel · E1, E4 and E10. {n} paired tasks per comparison. Separate trials, outside the delivery timeline.",
                    f"Painel · E1, E4 e E10. Cada comparação usa {n} tarefas pareadas. São ensaios separados das entregas de produto.",
                ),
                columns=cols,
                rows=[row(t("Medium", "Médio"), medium, "reference")]
                + [row(name, tests[k], "candidate") for k, name in groups],
                notes=[
                    t(
                        f"High took longer on {higher} of {n} pairs. Its token difference from medium was {delta}. Use the repeat to gauge variation before attributing a score difference to effort.",
                        f"O esforço alto demorou mais em {higher} dos {n} pares. A diferença para o médio foi de {delta} tokens. A repetição do médio mostra quanto o placar pode variar mesmo sem trocar a configuração.",
                    )
                ],
            )
        )
    guides = tests.get("short-guide"), tests.get("no-guide")
    if (
        all(whole(q) for q in guides)
        and guides[0]["pairs"] == guides[1]["pairs"]
        and row("", guides[0], "reference") == row("", guides[1], "reference")
    ):
        pages.append(
            dict(
                title=t(
                    "Which instructions would you keep?",
                    "Quanto custa manter o guia no pedido?",
                ),
                base=t(
                    "Panel · E3. Compare time and tokens separately. Matching pass counts still require new tasks.",
                    "Painel · E3. Tempo e consumo podem favorecer opções diferentes. Antes de mudar o padrão, repita com pedidos inéditos.",
                ),
                columns=cols,
                rows=[
                    row(t("Full guide", "Guia original"), guides[0], "reference"),
                    row(t("Short guide", "Guia curto"), guides[0], "candidate"),
                    row(t("No guide", "Sem guia"), guides[1], "candidate"),
                ],
            )
        )
    q = insights.get("review_order")
    if q and all(q[k]["eligible"] for k in ("forward", "reverse")):
        rows = []
        for k, name in [
            ("forward", t("Recorded order", "Ordem registrada")),
            ("reverse", t("Reversed order", "Ordem inversa")),
        ]:
            v = q[k]
            s = v["reread_seconds"]
            rows.append(
                [
                    name,
                    f"{v['additional_blocks']}/{v['eligible']}",
                    f(v["on_known"]),
                    f(v["confirmed_clean"]) + " / " + f(v["unknown"]),
                    f(s["known_sum"] / 60)
                    if s["known_sum"] is not None and s["observed"] == s["total"]
                    else None,
                ]
            )
        miss = q["missed_both"]
        pages.append(
            dict(
                title=t(
                    "What did the second review catch?",
                    "O que a segunda leitura acrescentou?",
                ),
                base=t(
                    f"Panel · {q['pairs']} pairs. Reread only first approvals. The two orders reuse the same pairs.",
                    f"Painel · {q['pairs']} pares. A segunda leitura só entra na conta se a primeira passou. As duas ordens usam os mesmos pares.",
                ),
                columns=[
                    t("Order", "Ordem"),
                    t("Extra vetoes", "Vetos extras"),
                    t("Known defects", "Com defeito conhecido"),
                    t("Clean / unknown", "Limpos / sem dado"),
                    t("Minutes", "Minutos"),
                ],
                rows=rows,
                notes=[
                    t(
                        f"Both readers missed {miss} known defective versions. A veto on a defective version does not establish that the reviewer found that defect. Record which fault each review identified.",
                        f"Os dois leitores deixaram passar {miss} versões com defeito conhecido. Um veto pode ter outro motivo. Para medir o valor da segunda leitura, registre qual falha cada revisor identificou.",
                    )
                ],
            )
        )
    stage = insights.get("stages")
    if stage and stage.get("tokens") and stage.get("seconds"):
        n = stage["setup"][0]["n"]
        u = stage["build"][0]["n"]

        def diff(x):
            return ("+" if x > 0 else "") + f(x)

        rows = []
        notes = []
        for key, unit in [("tokens", "Tokens"), ("seconds", t("Seconds", "Segundos"))]:
            v = stage[key]
            rows.append(
                [unit, *[diff(v[s]) for s in ("setup_change", "build_change", "net")]]
            )
            batches = v["batches_to_cover_setup"]
            if batches:
                notes.append(
                    t(
                        f"{unit} · Recovering setup would require {batches} batches of {u} runs, assuming setup never repeats and build savings persist.",
                        f"{unit} · Recuperar a preparação exigiria {batches} lotes de {u} execuções, supondo que a preparação pudesse ser reaproveitada integralmente e a economia se repetisse.",
                    )
                )
        counts = [v["passes"] for v in stage["build"]]
        if all(v["observed"] == u for v in counts):
            a, z = (int(v["known_sum"]) for v in counts)
            if a == z:
                notes.append(
                    t(
                        f"Both configurations passed {a} of {u}. Compare elapsed time separately from token use.",
                        f"As duas configurações tiveram {a} aprovações em {u} execuções. Compare o saldo em tempo com o saldo em tokens.",
                    )
                )
            else:
                notes.append(
                    t(
                        f"Passes moved from {a} to {z} out of {u}. Compare elapsed time separately from token use.",
                        f"As aprovações passaram de {a} para {z} em {u} execuções por alternativa. Compare o saldo em tempo com o saldo em tokens.",
                    )
                )
        pages.append(
            dict(
                title=t(
                    "Do build savings cover preparation?",
                    "A economia na execução paga a preparação?",
                ),
                base=t(
                    f"Panel · A6 and A6b. Candidate minus reference across {n} preparations and {u} builds per arm.",
                    f"Painel · A6 e A6b. Diferença entre a alternativa e a referência em {n} preparações e {u} execuções por grupo.",
                ),
                columns=[
                    t("Change", "Diferença"),
                    t("Setup", "Preparação"),
                    t("Build", "Execução"),
                    t("Net", "Saldo"),
                ],
                rows=rows,
                notes=notes,
            )
        )
    challenge = tests.get("challenge", {})
    q = challenge.get("tokens") or {}
    rng = q.get("excluding_one_base") or {}
    if (
        q.get("n")
        and q["n"] == challenge["pairs"]
        and rng.get("min") is not None
        and rng.get("max") is not None
    ):
        lo, hi = f(rng["min"]), f(rng["max"])
        n, h, bases = q["n"], q["higher"], q["bases"]
        net, med = f(q["net"]), f(q["median"])
        notes = [
            t(
                f"Removing one task family at a time changes the total difference to a range from {lo} to {hi} tokens.",
                f"Excluindo uma família por vez, o saldo varia de {lo} a {hi} tokens.",
            )
        ]
        if rng["min"] < 0 < rng["max"]:
            notes.append(
                t(
                    "Even the sign changes. Check which task families occur in live work before changing the default.",
                    "Até o sinal muda. Antes de mudar o padrão, confira quais famílias representam o trabalho que realmente chega.",
                )
            )
        pages.append(
            dict(
                title=t(
                    "Does the total describe a typical task?",
                    "O saldo total representa uma tarefa típica?",
                ),
                base=t(
                    f"Panel · S1c. {n} pairs from {bases} task families. The candidate used more tokens in {h} of {n} pairs. Net difference · {net} tokens. Median difference · {med} tokens.",
                    f"Painel · S1c. São {n} pares de {bases} famílias de tarefas. A alternativa gastou mais tokens em {h} dos {n} pares. Diferença total de {net} tokens e diferença mediana de {med} tokens.",
                ),
                notes=notes,
            )
        )
    if pages:
        pages[0]["study"] = True
        b["labels"]["study"] = t("Trials", "Ensaios")
    return pages
