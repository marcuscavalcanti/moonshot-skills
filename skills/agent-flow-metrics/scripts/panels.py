"""Decision views over supported legacy aggregates. Keep their populations separate."""


def dashboard(d, b, head, card, act, detail, limits, t, ratio, fmt, minutes):
    layout = d["layout"]
    if layout == "daily-aggregate":
        a = d["attempts"]
        n = a["attempts"]
        timed = d["timed"]
        slots = d["slots"]
        lost = slots - d["available"]
        m = d["paired_days"]
        k = d["longer_after"]
        head(
            t(
                f"{a['failed']} attempts failed. {a['failed'] - timed['failed']} had no duration.",
                f"{a['failed']} tentativas falharam. Em {a['failed'] - timed['failed']}, faltou registrar a duração.",
            ),
            t("Only days with a publication", "Só entram dias com publicação"),
        )
        card(
            t("Failed attempts", "Tentativas com falha"),
            ratio(a["failed"], n),
            t(
                "Includes failures before the timer started.",
                "Inclui tentativas sem tempo registrado.",
            ),
        )
        card(
            t("Missing responses", "Pareceres ausentes"),
            ratio(lost, slots),
            t(
                "One expected response per role and day.",
                "Um parecer por função em cada dia.",
            ),
        )
        card(
            t("After the last response", "Após o último parecer"),
            minutes(d["median_after_s"]),
            t("Median until publication", "Mediana até a publicação")
            + f" · {d['after_days']} "
            + t("days", "dias"),
        )
        detail(
            t("The denominator", "A conta das tentativas"),
            t("Failures with recorded duration", "Falhas com duração registrada")
            + " · "
            + ratio(timed["failed"], timed["attempts"])
            if timed["attempts"]
            else b["labels"]["missing"],
            t("Attempts in daily summaries", "Tentativas nos resumos diários")
            + f" · {d['source_day_attempts']}",
            t("Individual records", "Registros individuais") + f" · {n}",
        )
        if m:
            detail(
                t("Where the day went", "Onde o tempo se concentrou"),
                t(
                    f"In {k} of {m} days, the time after responses exceeded active analysis.",
                    f"Em {k} de {m} dias, o intervalo depois das respostas superou o tempo de análise.",
                ),
                t("Median active time", "Mediana com análises em andamento")
                + " · "
                + minutes(d["median_active_s"]),
                t(
                    "The interval can contain work and waiting. Separate tests, fixes and queues.",
                    "Esse intervalo pode incluir trabalho e espera. Separe testes, correções e fila.",
                ),
            )
        detail(
            t("Cost coverage", "Cobertura de custo"),
            t("Attempts with token counts", "Tentativas com contagem de tokens")
            + " · "
            + ratio(a["tokens"]["observed"], n),
            t(
                "An estimated price cannot establish cash savings.",
                "Um preço estimado não comprova economia de caixa.",
            ),
        )
        labels = {
            "INVALID_OUTPUT": t("Invalid output", "Resposta inválida"),
            "TIMEOUT": t("Time limit", "Tempo esgotado"),
            "ACCOUNT_CONFIGURATION": t("Account setup", "Configuração da conta"),
            "QUOTA_EXHAUSTED": t("Quota exhausted", "Cota esgotada"),
        }
        if 0 < len(d["reasons"]) <= 12:
            b["bars"] = [
                t("Why attempts failed", "Por que as tentativas falharam"),
                t("One reason per failure", "Uma causa por falha")
                + f" · {a['failed']}",
                [
                    [labels.get(name, name), v, str(v)]
                    for name, v in sorted(d["reasons"].items(), key=lambda q: -q[1])
                ],
            ]
        limits.append(
            t(
                "Only published days were selected. The share of requests that reached publication is unknown.",
                "A seleção começa na publicação. Falta saber quantos pedidos ficaram pelo caminho.",
            )
        )
        act(
            t(
                "Test early checks on saved inputs",
                "Antecipar as verificações em cópias dos dados",
            ),
            t(
                "A recurring failure might surface before a full run.",
                "Uma falha recorrente pode aparecer antes da bateria completa.",
            ),
            t(
                "Replay two failures and two healthy controls. Measure added time.",
                "Repetir duas falhas e dois casos saudáveis. Medir o tempo adicional.",
            ),
            t("Keep the full final suite.", "Manter todos os testes finais."),
            t(
                "A failure escapes, a healthy input is blocked or the clean path grows by over 60 s.",
                "Uma falha escapar, um caso saudável parar ou o caminho normal levar mais de 60 s extras.",
            ),
            t("Remove the early check.", "Remover a verificação antecipada."),
        )
    elif layout == "paired-benchmark":
        arms = d["arms"]
        head(
            t(
                "The paired trials do not settle the rollout decision.",
                "Os testes em pares ainda deixam dúvida sobre ampliar o uso.",
            ),
            t(
                "Each comparison uses the same tasks",
                "As duas versões receberam as mesmas tarefas",
            ),
        )
        rows = []
        for k, a in arms.items():
            name = k.capitalize()
            yes, no, s = a["on"], a["off"], a["sensitivity"]
            if len(rows) < 4:
                card(
                    t("Accepted with the change", "Aceites com a mudança")
                    + " · "
                    + name,
                    ratio(yes["k"], yes["n"]),
                    t("Without the change", "Sem a mudança")
                    + " · "
                    + ratio(no["k"], no["n"]),
                )
            detail(
                name,
                t(
                    "Accepted only with the change / only without",
                    "Aceitas só com a mudança / só sem ela",
                )
                + f" · {a['on_only']} / {a['off_only']}",
                t(
                    "In the restricted sample, with and without",
                    "No recorte mais restrito, com e sem a mudança",
                )
                + " · "
                + ratio(s["on"], s["n"])
                + " / "
                + ratio(s["off"], s["n"]),
            )
            for label, r in [(t("With", "Com"), yes), (t("Without", "Sem"), no)]:
                rows.append(
                    [
                        name + " · " + label,
                        ratio(r["k"], r["n"]),
                        minutes(r["seconds_per_accept"]),
                        fmt(r["estimated_usd_per_accept"]),
                    ]
                )
        card(
            t("Cash saved", "Economia em caixa"),
            None,
            t(
                "Acceptance in a trial leaves real use unmeasured.",
                "O aceite em laboratório deixa o uso real em aberto.",
            ),
        )
        if len(arms) == 1:
            card(
                t("Task pairs", "Pares"),
                next(iter(arms.values()))["on"]["n"],
                t("One task on both sides.", "Uma tarefa nas duas condições."),
            )
            detail(
                t("Time", "Tempo"),
                t(
                    "The sum includes failed attempts.",
                    "A soma inclui tentativas que falharam.",
                ),
                t(
                    "Track time through actual delivery.",
                    "Meça o tempo até a entrega real.",
                ),
            )
        b["table"] = [
            t("Resources per acceptance", "Consumo por aceite"),
            t("Includes unsuccessful runs", "A soma inclui as tentativas sem aceite"),
            [
                t("Agent", "Agente"),
                t("Accepted", "Aceites"),
                t("Time", "Tempo"),
                t("Est. dollars", "Dólares estimados"),
            ],
            rows[:15],
        ]
        limits.append(
            t(
                "Tasks can appear under multiple agents. Check outcomes on new projects and measure quality after delivery.",
                "A mesma tarefa pode aparecer em mais de um agente. Falta verificar em outros projetos e medir a qualidade depois da entrega.",
            )
        )
        act(
            t("Repeat on an independent project", "Repetir o teste em outro projeto"),
            t(
                "The difference may depend on the tasks chosen.",
                "A diferença pode depender das tarefas escolhidas.",
            ),
            t(
                "Pair the same work and record accepted outcomes after follow-up.",
                "Comparar os mesmos pedidos e conferir os aceites depois da entrega.",
            ),
            t(
                "Keep the reviewer, effort and test criteria fixed.",
                "Manter o revisor, o esforço e os critérios de teste.",
            ),
            t(
                "A pair loses evidence or a critical defect escapes.",
                "Faltar evidência em um par ou escapar uma falha grave.",
            ),
            t(
                "Keep the original route and supervision.",
                "Retomar a rota anterior com supervisão.",
            ),
        )
    elif layout == "embedded-panel":
        r = d["reviews"]
        n = r["known_defective"]
        head(
            t(
                f"The second review found {r['second_adds']} more known defects.",
                f"A segunda revisão identificou mais {r['second_adds']} defeitos conhecidos.",
            ),
            t("Reviews of the same code", "Revisões do mesmo código"),
        )
        card(
            t("Additional diagnoses", "Novos diagnósticos"),
            ratio(r["second_adds"], n),
            t(
                "Missed by the first reviewer.",
                "O primeiro revisor deixou passar a causa.",
            ),
        )
        card(
            t("Diagnosed by either", "Diagnósticos corretos"),
            ratio(r["diagnosed_either"], n),
            t(
                "At least one review identified the known problem.",
                "Ao menos uma revisão apontou o problema conhecido.",
            ),
        )
        card(
            t("Blocked", "Vetos"),
            ratio(r["blocked_any_reason"], n),
            t("Includes other reasons.", "Inclui vetos por outros motivos."),
        )
        detail(
            t("What both found", "Onde os dois acertaram"),
            t(
                "Both named the known defect",
                "Os dois identificaram o defeito conhecido",
            )
            + " · "
            + ratio(r["diagnosed_both"], n),
            t(
                "A new diagnosis may refer to code already blocked for another reason.",
                "Um diagnóstico novo pode esclarecer um código já barrado por outra razão.",
            ),
        )
        detail(
            t("Record coverage", "Cobertura dos registros"),
            t("Rows with token counts", "Linhas com contagem de tokens")
            + " · "
            + ratio(d["with_tokens"], d["rows"]),
            t(
                "Rows without an execution identifier",
                "Linhas sem identificador de execução",
            )
            + f" · {d['no_execution_id']}",
            t(
                "Identifiers that occur more than once",
                "Identificadores que aparecem mais de uma vez",
            )
            + f" · {d['repeated_ids']}",
        )
        if d.get("pilot"):
            rows = d["pilot"]["periods_in_source_order"]
            b["table"] = [
                t(
                    "First approval by task type",
                    "Aprovação na primeira revisão por tipo de tarefa",
                ),
                t("Periods in source order", "Períodos na ordem da fonte"),
                [
                    t("Period", "Período"),
                    t("All", "Todas"),
                    t("Tests", "Testes"),
                    t("Other work", "Demais tarefas"),
                ],
                [
                    [
                        str(i),
                        *[
                            ratio(*q[k])
                            for k in (
                                "first_pass",
                                "only_test_items",
                                "excluding_test_items",
                            )
                        ],
                    ]
                    for i, q in enumerate(rows, 1)
                ],
            ]
        act(
            t(
                "Test the second review on clean code",
                "Testar a segunda revisão em código sem defeito conhecido",
            ),
            t(
                "More diagnoses may come with extra false alarms.",
                "Novos diagnósticos podem vir acompanhados de mais alarmes falsos.",
            ),
            t(
                "Record new correct blocks, false alarms and added minutes per base.",
                "Medir novos vetos corretos, alarmes falsos e minutos extras por tarefa.",
            ),
            t(
                "Keep the same code and independent labels.",
                "Manter a mesma versão e o julgamento independente.",
            ),
            t(
                "Control labels are disputed or a serious defect escapes.",
                "Houver dúvida sobre o controle ou escapar uma falha grave.",
            ),
            t(
                "Return to the prior review policy.",
                "Retomar a regra de revisão anterior.",
            ),
        )
        limits.append(
            t(
                "A sample of known defects cannot measure false alarms on clean changes.",
                "Uma amostra de defeitos conhecidos deixa em aberto quantas mudanças corretas seriam barradas.",
            )
        )
    elif layout == "model-guide":
        cs = d["configurations_in_chart_order"]
        head(
            t(
                "The chart compares configurations under test.",
                "O gráfico compara configurações em teste.",
            ),
            t("Displayed results", "Resultados apresentados"),
        )
        card(
            t("Configurations", "Configurações"),
            len(cs),
            t("One per chart point.", "Uma por ponto do gráfico."),
        )
        card(
            t("Fewest tasks", "Menor amostra"),
            min(q["tasks"] for q in cs),
            t("Per configuration.", "Por configuração."),
        )
        card(
            t("Most tasks", "Maior amostra"),
            max(q["tasks"] for q in cs),
            t("Do not add overlapping tasks.", "As tarefas podem se repetir."),
        )
        detail(
            t("Pairing", "Pares"),
            t("Check the identity of the tasks.", "Confira a identidade das tarefas."),
            t(
                "Totals alone cannot recover pairs.",
                "Os totais não permitem reconstruir os pares.",
            ),
        )
        detail(
            t("Prices", "Preços"),
            t("The chart uses estimates.", "O gráfico usa estimativas."),
            t("Collect paid invoices separately.", "Registre o desembolso à parte."),
        )
        b["table"] = [
            t("In chart order", "Na ordem do gráfico"),
            t("Reported amounts", "Valores informados"),
            [
                t("Point", "Ponto"),
                t("Passed", "Acertos"),
                t("Minutes", "Minutos"),
                t("Dollars", "Dólares"),
            ],
            [
                [
                    i,
                    ratio(q["passed"], q["tasks"]),
                    fmt(q["minutes"]),
                    fmt(q["api_usd"]),
                ]
                for i, q in enumerate(cs[:15], 1)
            ],
        ]
        limits.append(
            t(
                "Production outcomes were not observed.",
                "Falta conferir o resultado em produção.",
            )
        )
    else:
        mapped = layout == "zoom-map"
        head(
            t(
                "A snapshot leaves the effect on delivery open.",
                "Este retrato deixa em aberto o efeito nas entregas.",
            ),
            t("Snapshot", "Recorte da operação"),
        )
        if mapped:
            for k, name in [
                ("versions", t("Versions", "Versões")),
                ("workflow_stages", t("Stages", "Etapas")),
                ("components", t("Components", "Componentes")),
            ]:
                card(name, d[k], t("Documented in the map.", "Contagem no mapa."))
        else:
            for k in ("24h", "48h", "1w"):
                card(
                    t("Live items", "Itens no ar") + " · " + k,
                    d["published"].get(k, {}).get("v"),
                    t("Overlapping window.", "As janelas se sobrepõem."),
                )
        detail(
            t("Scope", "Recorte"),
            t("Use a fixed cohort.", "Use um grupo fixo."),
            t("Match each request to delivery.", "Ligue pedido e entrega."),
        )
        detail(
            t("Measurement", "Medição"),
            t("Follow the result.", "Acompanhe o resultado."),
            t(
                "Record failures and missing checks.",
                "Registre falhas e verificações ausentes.",
            ),
        )
        limits.append(
            t(
                "Usage per request and verified benefit remain unknown.",
                "Uso por pedido e benefício comprovado seguem em aberto.",
            )
        )
