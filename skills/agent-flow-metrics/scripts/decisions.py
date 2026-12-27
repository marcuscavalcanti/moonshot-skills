"""Localize decision branches. Decisions are proposals, never changes to the project."""

import insights
import timeline


def enhance(mode, d, b):
    pt = b["lang"].startswith("pt")

    def t(a, z):
        return z if pt else a

    no = b["labels"]["missing"]

    def f(x):
        if x is None:
            return no
        s = f"{x:,.2f}".rstrip("0").rstrip(".")
        return s.translate(str.maketrans(",.", ".,")) if pt else s

    def frac(x, n):
        return f(x) + t(" of ", " de ") + f(n) if n else no

    def card(name, n, note):
        b["cards"].append([name, n, note])

    def detail(title, note, *paragraphs):
        b["details"].append([title, note, *paragraphs])

    def table(title, note, headers, rows):
        b["table"] = [title, note, headers, rows[:15]]
        if len(rows) > 15:
            b["limits"].append(
                t(
                    "Only the first 15 rows are shown. The JSON contains all rows.",
                    "A tabela exibe as primeiras 15 linhas. O arquivo de dados contém as demais.",
                )
            )

    def propose(change, why, measure, stop=None):
        b["action"] = dict(
            change=change,
            hypothesis=why,
            measure=measure,
            guardrail=t(
                "Keep the current release checks. Compare like work and include failed attempts.",
                "Manter os controles de entrega. Comparar tarefas semelhantes e incluir falhas.",
            ),
            stop=stop
            or t(
                "a known defect escapes, a clean control fails or coverage drops.",
                "um defeito conhecido escapar, um controle válido falhar ou a cobertura cair.",
            ),
            rollback=t(
                "Remove the proposed rule and retain the prior process and its records.",
                "Retirar a regra proposta e preservar o processo anterior e seus registros.",
            ),
        )

    if mode == "events":
        event_view(d, b, t, f, frac, detail, table, propose)
        from insights import expand
        import panorama

        expand(d, b)
        plain = len(b["chapters"])
        b["chapters"] = panorama.chapters(d, b)
        b["charts_first"] = len(b["chapters"]) > plain
        if d["priority"] not in ("wait", "unexplained"):
            b["cards"] = panorama.cards(d, b) or b["cards"]
    if mode == "reviews":
        order_detail(d["order"], t, f, frac, detail)
    if mode == "cases":
        for name, group in d["flows"].items():
            bins = group["summary"]["open_issues"]
            counts = " · ".join(
                (t("unknown", "sem dado") if k == "unknown" else k)
                + " → "
                + frac(v["delivered"], v["cases"])
                for k, v in bins.items()
            )
            detail(
                name + t(" · open blockers", " · pendências"),
                t("Deliveries by recorded count", "Entregas por número registrado"),
                counts,
                t(
                    "A snapshot cannot reconstruct the sequence of reviews.",
                    "Um retrato isolado não reconstrói o histórico de revisões.",
                ),
            )
        for name, q in d["comparisons"].items():
            if q["quality_margin_pp"] is None:
                continue
            label = (
                no
                if q["outside_margin"] is None
                else (
                    t(
                        "Observed loss exceeds the margin",
                        "A perda observada excede a margem",
                    )
                    if q["outside_margin"]
                    else t(
                        "Observed loss within the margin",
                        "Perda observada dentro da margem",
                    )
                )
            )
            detail(
                name + t(" · quality", " · qualidade"),
                label,
                t(
                    "Candidate minus baseline in percentage points",
                    "Diferença em pontos percentuais entre a alternativa e a referência",
                )
                + " · "
                + f(q["quality_delta_pp"])
                + " · "
                + t("tolerance", "tolerância")
                + " "
                + f(float(q["quality_margin_pp"])),
                t(
                    "Only complete matched follow-up under a stable protocol can be compared. A point estimate cannot establish equivalence.",
                    "A comparação exige acompanhamento completo e protocolo estável. O valor observado não prova equivalência.",
                ),
            )
            if q["outside_margin"]:
                propose(
                    t(
                        "Keep the reference flow and investigate the loss",
                        "Preservar a referência e investigar a perda",
                    ),
                    t(
                        "The measured loss exceeds the declared tolerance.",
                        "A perda observada ultrapassou a tolerância declarada.",
                    ),
                    t(
                        "Recheck discordant cases independently.",
                        "Reavaliar os casos divergentes de forma independente.",
                    ),
                )
    if mode == "sessions":
        b["title"] = t(
            "The logs show usage. Acceptance needs a separate record.",
            "Os registros mostram consumo. Falta saber o que foi aceito.",
        )
        b["situation"] = t(
            "Only selected local files", "Apenas arquivos locais selecionados"
        )
        card(
            t("Files", "Arquivos"),
            d["files"],
            t(
                "No transcript is copied.",
                "O texto das conversas fica fora do relatório.",
            ),
        )
        card(
            "Codex",
            f(d["codex_last_per_file"]["known_sum"]),
            t(
                "New input and output tokens at the last cumulative reading per file.",
                "Tokens de entrada nova e saída na última leitura acumulada por arquivo.",
            ),
        )
        card(
            "Claude",
            f(d["claude_distinct_requests"]["known_sum"]),
            t(
                "New input including cache writes, plus output, once per request.",
                "Entrada nova, incluindo gravações de cache, mais saída por solicitação distinta.",
            ),
        )
        detail(
            t("Repeated records", "Registros repetidos"),
            f(d["repeated_snapshots"]),
            t("Missing usage or identity", "Sem consumo ou identificação")
            + " · "
            + f(d["usage_gaps"]),
        )
        detail(
            t("Observed span", "Intervalo observado"),
            f(d["timed_files"]) + t(" files", " arquivos"),
            f(d["span_s"])
            + t(
                " seconds between first and last distinct readings, summed across files. This includes idle time.",
                " segundos entre a primeira e a última leitura distinta, somados por arquivo. Inclui períodos sem atividade.",
            ),
        )
        b["limits"].append(
            t(
                "Counters may include work outside the selected excerpt. Neither tokens nor elapsed spans prove delivery, effort served, quota, cash or waiting.",
                "Os contadores podem incluir trabalho anterior ao trecho. Consumo e duração não provam entrega, esforço servido, cota, desembolso ou espera.",
            )
        )
        propose(
            t(
                "Connect attempts to original requests",
                "Ligar tentativas aos pedidos originais",
            ),
            t(
                "A stable identifier links the cost of retries to a verified result.",
                "Um identificador estável permite atribuir o consumo das novas tentativas ao resultado verificado.",
            ),
            t(
                "Link attempts, release and a later check.",
                "Ligar tentativas, entrega e verificação posterior.",
            ),
        )
    if mode == "trends":
        pairs = d["comparisons"]
        valid = [q for q in pairs if q["durable_per_day_change"] is not None]
        b["title"] = t(
            "Compare each team with its own previous period.",
            "Cada time é comparado com o próprio período anterior.",
        )
        b["situation"] = t(
            "Equal windows within a work class",
            "Janelas de mesma duração para o mesmo tipo de tarefa",
        )
        card(
            t("Comparable windows", "Comparações completas"),
            frac(len(valid), len(pairs)),
            t(
                "All starts and delivered outcomes covered.",
                "Cobertura de todos os pedidos e das entregas.",
            ),
        )
        card(
            t("Higher rate", "Taxa maior"),
            sum(q["durable_per_day_change"] > 0 for q in valid) if valid else None,
            t(
                "More verified deliveries per staffed day.",
                "Mais entregas confirmadas por dia de capacidade.",
            ),
        )
        card(
            t("Lower rate", "Taxa menor"),
            sum(q["durable_per_day_change"] < 0 for q in valid) if valid else None,
            t(
                "Count of period comparisons.",
                "Contagem de comparações entre períodos.",
            ),
        )
        table(
            t(
                "Verified deliveries per staffed day",
                "Entregas confirmadas por dia de capacidade",
            ),
            t(
                "Each row compares adjacent observations.",
                "Cada linha compara duas observações consecutivas.",
            ),
            [
                t("Team and work", "Time e tipo"),
                t("Period start", "Início"),
                t("Before", "Antes"),
                t("After", "Depois"),
                t("Exposure change, pp", "Exposição, pontos percentuais"),
            ],
            [
                [
                    q["team"] + " · " + q["kind"],
                    q["current"]["start"][:10],
                    f(q["previous"]["durable_per_day"]),
                    f(q["current"]["durable_per_day"]),
                    f(100 * q["exposure_change"])
                    if q["exposure_change"] is not None
                    else None,
                ]
                for q in pairs
            ],
        )
        detail(
            t("Which work counts", "O que entra na conta"),
            t(
                "Use the same follow-up horizon.",
                "Manter o mesmo horizonte de verificação.",
            ),
            t(
                "Divide durable deliveries by staffed days in that period.",
                "Divida as entregas que continuaram válidas pelos dias de capacidade do período.",
            ),
        )
        detail(
            t("Adoption", "Adoção"),
            t(
                "Use eligible starts as the denominator.",
                "Dividir pelos pedidos elegíveis.",
            ),
            t(
                "Compare exposure and rate changes within each team. Adjacent comparisons may share a window.",
                "Compare exposição e mudança de taxa dentro do time. Comparações vizinhas podem compartilhar um período.",
            ),
        )
        b["limits"].append(
            t(
                "Changes in demand, staffing or the evaluator may explain the result. No ranking or causal estimate.",
                "Mudanças na demanda, na equipe ou no avaliador podem explicar o resultado. A leitura não classifica equipes nem estima efeito causal.",
            )
        )
        propose(
            t(
                "Match a contemporaneous comparison group",
                "Acompanhar um grupo comparável no mesmo período",
            ),
            t(
                "A shared change could explain the trend.",
                "Uma mudança comum aos grupos pode explicar a tendência.",
            ),
            t(
                "Measure verified rate and exposure by work class.",
                "Medir taxa confirmada e exposição por tipo de trabalho.",
            ),
        )
    if d.get("layout") == "paired-benchmark":
        for label, entry in d["arms"].items():
            q = entry["break_even"]
            n = entry["on"]["k"]
            target = q["time"]
            detail(
                label + " · " + t("Break-even", "Ponto de equilíbrio"),
                t("Actual accepts", "Aceites observados") + " · " + f(n),
                t(
                    "Minimum accepts at the same total time",
                    "Mínimo de aceites com o tempo total observado",
                )
                + " · "
                + (f(target["required"]) if target else no),
                t("Minimum at the estimated price", "Mínimo pelo preço estimado")
                + " · "
                + (f(q["estimated_price"]["required"]) if q["estimated_price"] else no),
                t(
                    "Change in seconds on rejected attempts",
                    "Variação de segundos nas tentativas recusadas",
                )
                + " · "
                + f(q.get("rejected_change_s")),
                t(
                    "A target above the number of attempts is infeasible at this total.",
                    "Uma meta acima do número de tentativas é inviável com esse total.",
                ),
            )
    if mode == "daily":
        q = d["quorum"]
        if q["balanced"]:
            table(
                t(
                    "Which retries changed coverage?",
                    "Quando repetir mudou a cobertura?",
                ),
                t(
                    "Days reaching each minimum. Static removal assumes no replacement.",
                    "Dias com o mínimo indicado. A simulação retira um papel sem substituição.",
                ),
                [
                    t("Minimum", "Mínimo"),
                    t("First attempts", "Primeiras tentativas"),
                    t("Final", "Final"),
                    t(
                        "After removing one role, min to max",
                        "Sem um papel, mínimo e máximo",
                    ),
                ],
                [
                    [
                        k,
                        v["first"],
                        v["final"],
                        str(min(u[k] for u in q["without"].values()))
                        + " – "
                        + str(max(u[k] for u in q["without"].values())),
                    ]
                    for k, v in sorted(q["thresholds"].items(), key=lambda x: int(x[0]))
                ],
            )
            detail(
                t("Shared availability", "Disponibilidade conjunta"),
                t(
                    "Groups with identical success days",
                    "Grupos com os mesmos dias de sucesso",
                )
                + " · "
                + f(len(q["coincident"])),
                t(
                    "Identical coverage does not establish a common cause. Each removal scenario is recorded in metrics.json.",
                    "A coincidência não demonstra uma causa comum. O arquivo de métricas guarda a simulação de remoção de cada papel.",
                ),
            )
        else:
            b["limits"].append(
                t(
                    "Incomplete role or attempt coverage prevents replay.",
                    "Faltam papéis ou tentativas para simular a cobertura.",
                )
            )
    if "graph" in d:
        g = d["graph"]
        b["details"].clear()
        gap = g["states"].get("unknown", 0)
        b["title"] = (
            t(
                f"{gap} item records lack a confirmed state.",
                f"{gap} itens estão sem estado confirmado.",
            )
            if g["distinct"]
            else t(
                "Dependencies are mapped. The backlog is unknown.",
                "As dependências estão mapeadas. Falta o estado da fila.",
            )
        )
        b["situation"] = t(
            "One row per item after deduplication",
            "Cada item entra uma vez após eliminar repetições",
        )
        b["cards"].clear()
        card(
            t("Unique items", "Itens distintos"),
            g["distinct"],
            t("Occurrences", "Ocorrências") + " · " + f(g["occurrences"]),
        )
        card(
            t("Known pending", "Pendentes com registro"),
            g["states"].get("pending", 0) if g["distinct"] else None,
            t(
                "Items without a source stay separate.",
                "Itens sem origem ficam separados.",
            ),
        )
        card(
            t("Across areas", "Entre áreas"),
            frac(g["cross_area"], g["edges"]),
            t("Declared dependencies.", "Dependências declaradas."),
        )
        detail(
            t("Dependents", "Dependentes"),
            t(
                "Count reachable features once.",
                "Contar cada funcionalidade alcançada uma vez.",
            ),
            t("Features on cycles", "Funcionalidades em ciclos")
            + " · "
            + f(g["cycles"]),
        )
        detail(
            t("Shared work", "Trabalho compartilhado"),
            t("Items spanning several features", "Itens em várias funcionalidades")
            + " · "
            + f(g["multi_feature"]),
            t("Items spanning several areas", "Itens em várias áreas")
            + " · "
            + f(g["multi_area"]),
        )
        table(
            t("Dependency reach", "Alcance das dependências"),
            t(
                "One-based feature position in source order. Rows can overlap.",
                "Posição original da funcionalidade a partir de um. Há sobreposição entre linhas.",
            ),
            [
                t("Position", "Posição"),
                t("Direct", "Diretos"),
                t("Reachable", "Alcançados"),
                t("Areas", "Áreas"),
            ],
            [
                [v[k] for k in ("feature_index", "direct", "reachable", "areas")]
                for v in g["impact"]
            ],
        )
        b["limits"].append(
            t(
                "Reach suggests where to test. It does not measure failures or savings.",
                "O alcance orienta testes. Não mede falhas nem economia.",
            )
        )
        propose(
            t(
                "Reconcile missing states before sizing the queue",
                "Conferir estados ausentes antes de estimar a fila",
            )
            if gap
            else t(
                "Test the suggested scope alongside the full suite",
                "Testar a seleção ao lado da suíte completa",
            ),
            t(
                "A shared dependency can affect distant features.",
                "Uma dependência comum pode afetar funcionalidades distantes.",
            ),
            t(
                "Unknown states and defects missed by selected tests.",
                "Estados ausentes e falhas que só a suíte inteira detecta.",
            ),
        )
    w = d.get("periods", {}).get("1w", {})
    if w.get("minutes_per_item"):
        before, after = w["minutes_per_item"]
        detail(
            t("Two weekly windows", "Duas janelas semanais"),
            t("Model minutes per live item", "Minutos de modelo por item no ar")
            + " · "
            + f(before)
            + " → "
            + f(after),
            t(
                "Volume difference, previous minus current",
                "Diferença de itens entre a semana anterior e a atual",
            )
            + " · "
            + f(w["volume_change"]),
            t(
                "Changing minutes first or last gives this accounting range in items",
                "Alterar os minutos primeiro ou por último dá este intervalo em itens",
            )
            + " · "
            + " / ".join(map(f, w["minute_component_range"])),
            t(
                "This identity cannot explain why the workload changed.",
                "A conta não explica por que o volume mudou.",
            ),
        )
    if d.get("stage_summary"):
        z = d["stage_summary"]
        k, n = z["proof_coverage"]
        med = z["stages"]["before_review"]["median_min"]
        b["details"].insert(
            0,
            [
                t(
                    "The interval before review can include verification",
                    "O intervalo até a revisão pode incluir a validação",
                ),
                t("Complete verification logs", "Validações com horário completo")
                + " · "
                + frac(k, n),
                t(
                    "Median minutes from code to review",
                    "Mediana de minutos entre o código e a revisão",
                )
                + " · "
                + f(med[0])
                + " → "
                + f(med[1]),
                t(
                    "Compare verified intervals first. Do not call the entire gap a queue.",
                    "Compare primeiro os intervalos com registro completo. Uma parte do intervalo pode ser trabalho.",
                ),
            ],
        )
        if k < n:
            b["cards"].clear()
            card(
                t("Previous period", "Período anterior"),
                f(med[0]) + " min",
                t("Median from code to review", "Mediana do código à revisão")
                + " · "
                + f(z["items"][0])
                + t(" items", " itens"),
            )
            card(
                t("Current period", "Período atual"),
                f(med[1]) + " min",
                t("Median from code to review", "Mediana do código à revisão")
                + " · "
                + f(z["items"][1])
                + t(" items", " itens"),
            )
            card(
                t("Incomplete timing", "Horários incompletos"),
                frac(n - k, n),
                t(
                    "Verification can occupy part of this interval.",
                    "A validação pode ocupar parte desse intervalo.",
                ),
            )
            b["title"] = t(
                f"Only {k} of {n} deliveries have complete verification timing.",
                f"Só {k} de {n} entregas têm os horários completos da validação.",
            )
            b["situation"] = t(
                "Stage timing and backlog quality have different denominators",
                "Tempo por etapa e estado da fila têm bases distintas",
            )
            propose(
                t(
                    "Separate proof time from the queue for review",
                    "Separar o tempo de validação da fila de revisão",
                ),
                t(
                    "A longer gap can mean additional checks or a slower handoff.",
                    "Um intervalo maior pode indicar mais testes ou uma passagem mais lenta.",
                ),
                t(
                    "Record proof end and review start on each version.",
                    "Registrar fim da validação e início da revisão por versão.",
                ),
            )
    if d.get("insights"):
        study_view(d, b, t, f, frac, card, detail, table, propose)
    return b


def order_detail(q, t, f, frac, detail):
    a, z = q["forward"], q["reverse"]
    detail(
        t("Replay the order", "Inverter a ordem das leituras"),
        t("Missing one or both readings", "Sem uma ou ambas as leituras")
        + " · "
        + f(q["missing"]),
        t("New blocks among initial passes", "Vetos novos entre as versões liberadas")
        + " · "
        + frac(a["additional_blocks"], a["eligible"]),
        t("In reverse order", "Na ordem inversa")
        + " · "
        + frac(z["additional_blocks"], z["eligible"]),
        t(
            "Known defective versions that passed both",
            "Versões com defeito conhecido liberadas nas duas",
        )
        + " · "
        + f(q["missed_both"]),
        t(
            "Reread time in seconds and covered versions",
            "Segundos de releitura e versões com tempo registrado",
        )
        + " · "
        + f(a["reread_seconds"]["known_sum"])
        + " · "
        + frac(a["reread_seconds"]["observed"], a["eligible"]),
        t(
            "The replay uses existing votes. A veto does not confirm the diagnosis.",
            "A simulação usa os votos registrados. Um veto não confirma o diagnóstico.",
        ),
    )


def event_view(d, b, t, f, frac, detail, table, propose):
    rules = {
        "coverage": (
            "Reconcile the original starts and attempts",
            "Conciliar os pedidos e as tentativas",
            "Missing attempts can hide failed work.",
            "Tentativas ausentes podem esconder trabalho que falhou.",
            "Missing starts and attempts",
            "Pedidos e tentativas ausentes",
        ),
        "quality": (
            "Review reverted and failed deliveries first",
            "Investigar primeiro as entregas revertidas ou reprovadas",
            "Faster delivery can conceal a regression.",
            "Uma entrega mais rápida pode esconder uma regressão.",
            "Recheck the released version",
            "Conferir de novo a versão entregue",
        ),
        "timing": (
            "Complete the delivery timeline",
            "Completar os horários das entregas",
            "A missing interval can look like a queue.",
            "Um intervalo sem registro pode parecer uma fila.",
            "Deliveries with complete intervals",
            "Entregas com intervalos completos",
        ),
        "unexplained": (
            "Trace the gaps between steps",
            "Instrumentar os intervalos sem explicação",
            "Unrecorded work and queues look alike without handoff events.",
            "Trabalho sem registro e filas ficam indistinguíveis sem as passagens.",
            "Seconds without an explanation",
            "Segundos sem explicação",
        ),
        "wait": (
            "Investigate the largest documented wait",
            "Investigar a maior espera registrada",
            "Shorter handoffs may reduce delivery time more than faster attempts.",
            "Reduzir a espera pode ter mais impacto que acelerar uma tentativa.",
            "Elapsed time and confirmed waits",
            "Prazo total e esperas confirmadas",
        ),
        "rework": (
            "Review repeated blockers before another retry",
            "Rever pendências antes de tentar de novo",
            "An unchanged blocker and a new one need different fixes.",
            "Uma pendência que persiste pede uma resposta diferente de outra que surge.",
            "Repeated and replaced blockers",
            "Pendências mantidas e substituídas",
        ),
        "followup": (
            "Verify the result after release",
            "Verificar o resultado depois da entrega",
            "A shipment may still fail in use.",
            "Uma mudança entregue ainda pode falhar em uso.",
            "Versions independently checked after the horizon",
            "Versões conferidas após o prazo por avaliação independente",
        ),
        "queue": (
            "Find out what happens after approval",
            "Descobrir o que acontece depois da aprovação",
            "An approved item was not published by the cutoff. The records do not say why.",
            "Um item aprovado não tinha sido publicado até o corte. Os registros não dizem por quê.",
            "Time from approval to publication",
            "Tempo da aprovação à publicação",
        ),
        "failure": (
            "Replay failed attempts with controls",
            "Reproduzir as falhas com controles",
            "An earlier check might catch the same error.",
            "Uma conferência antecipada pode detectar o mesmo erro.",
            "Time to first useful failure",
            "Tempo até a primeira falha útil",
        ),
        "instrument": (
            "Repeat with a comparable group",
            "Repetir com um grupo comparável",
            "The current sample does not isolate an intervention.",
            "A amostra atual não isola uma intervenção.",
            "Verified outcomes per original request",
            "Resultados verificados por pedido original",
        ),
    }
    x = rules[d["priority"]]
    b["title"] = t(*x[:2]) + "."
    propose(t(*x[:2]), t(*x[2:4]), t(*x[4:]))
    if d["priority"] in ("wait", "unexplained"):
        field = "wait" if d["priority"] == "wait" else "unknown"
        # The same rule that chose this finding chooses the group it is about.
        scope, kind = max(
            timeline.dominant(d, d["priority"]),
            key=lambda p: d["scopes"][p[0]]["timeline"]["cohorts"][p[1]]["seconds"][
                field
            ],
        )
        g = d["scopes"][scope]["timeline"]["cohorts"][kind]
        reasons = g.get("wait_requests")
        z = g["seconds"]
        label = {
            "delivered": t("Delivered", "Entregues"),
            "open": t("Open at cutoff", "Abertos no corte"),
            "stopped": t("Other outcomes", "Outros desfechos"),
        }[kind]
        name = (
            t("Product", "Produto") if scope == "product" else t("Process", "Processo")
        )
        b["situation"] = (
            name
            + " · "
            + label
            + " · "
            + f(g["items"])
            + (
                t(" request", " pedido")
                if g["items"] == 1
                else t(" requests", " pedidos")
            )
        )
        b["cards"] = [
            [
                t("Elapsed", "Prazo"),
                f(z["elapsed"] / 60) + " min",
                t("Total across timed requests.", "Total dos pedidos com horários."),
            ],
            [
                t("Agent work", "Trabalho dos agentes"),
                f(z["active"] / 60) + " min",
                t(
                    "Concurrent intervals count once per request.",
                    "Intervalos simultâneos contam uma vez por pedido.",
                ),
            ],
            [
                t("Documented wait", "Espera registrada"),
                f(z["wait"] / 60) + " min" if timeline.recorded(g) else None,
                (largest(reasons, z, t, f) + ". " if reasons else "")
                + t("Unexplained", "Sem explicação")
                + " · "
                + f(z["unknown"] / 60)
                + " min",
            ],
        ]
        if field == "wait" and z["person"] > z["wait"] / 2:
            minutes = f(z["person"] / 60)
            b["title"] = t(
                f"Waiting for a person accounted for {minutes} min.",
                f"A espera por uma pessoa somou {minutes} min.",
            )
            longest = g.get("largest_person_per_request_s")
            if longest and g["timed"] > 1:
                portion = f(longest / 60)
                b["title"] = t(
                    f"One request accounts for {portion} of the {minutes} min waiting for a person.",
                    f"Um pedido concentrou {portion} dos {minutes} min de espera por uma pessoa.",
                )
            propose(
                t(
                    "Trace the handoff before changing the workflow",
                    "Reconstituir a espera antes de mudar o fluxo",
                ),
                t(
                    "The wait can include time before someone receives the request and after they respond. Check which controls were active.",
                    "A espera pode incluir tempo antes do recebimento e depois da resposta. Confira quais controles já estavam ativos.",
                ),
                t(
                    "Separate decision-ready, notification, acknowledgement and response times. Keep pending items separate.",
                    "Separar decisão pronta, aviso enviado, ciência e resposta. Acompanhar as esperas ainda abertas à parte.",
                ),
            )
            b["action"]["rollback"] = t(
                "Remove extra instrumentation only. Keep existing checks.",
                "Retirar só a medição adicional e preservar os controles atuais.",
            )
            b["details"].insert(
                0,
                [
                    t("Time waiting for a person", "Tempo de espera por uma pessoa"),
                    f(z["person"] / 60) + " min",
                    t(
                        "This clock measures how long requests waited. Human effort is reported separately when recorded.",
                        "O relógio mede quanto os pedidos esperaram. O esforço humano aparece à parte quando há registro.",
                    ),
                ],
            )
    if d["provisional"]:
        b["details"].insert(0, provisional(d, rules[d["provisional"]], t, f))
    rows = []
    for key, v in d["scopes"].items():
        name = t("Product", "Produto") if key == "product" else t("Process", "Processo")
        q = v["timeline"]
        waited = timeline.recorded(q["cohorts"]["delivered"])
        rate = v["work_per_verified"]
        detail(
            name + t(" · flow", " · fluxo"),
            t(
                "Verified among deliveries old enough for follow-up",
                "Confirmadas entre as entregas que completaram a janela",
            )
            + " · "
            + frac(v["verified_after_window"], v["eligible_after_window"]),
            t("Still within the window", "Ainda dentro da janela")
            + " · "
            + f(v["too_recent"]),
            t("Labeled decisions without a score", "Decisões rotuladas sem avaliação")
            + " · "
            + f(v["unscored_labels"])
            + " / "
            + f(v["labeled_items"]),
            t(
                "Unexplained seconds before, between and after attempts",
                "Segundos sem explicação antes, entre e depois das tentativas",
            )
            + " · "
            + " / ".join(
                f(q["seconds"]["unknown_" + k])
                for k in ("before_work", "between", "after_work")
            ),
            t(
                "Documented wait in the same three periods, in seconds",
                "Espera registrada nos mesmos três períodos, em segundos",
            )
            + " · "
            + " / ".join(
                f(q["seconds"]["wait_" + k] if waited else None)
                for k in ("before_work", "between", "after_work")
            ),
            t(
                "Work per verified result, including failed attempts",
                "Trabalho por resultado verificado, incluindo falhas",
            )
            + " · "
            + f(rate["tokens"])
            + " tokens · "
            + f(rate["time_s"])
            + " s",
        )
        s = q["seconds"]
        for kind, label in [
            ("delivered", t("Delivered", "Entregues")),
            ("open", t("Open", "Abertos")),
            ("stopped", t("Other outcomes", "Outros desfechos")),
        ]:
            group = q["cohorts"][kind]
            if group["items"]:
                clock = group["seconds"]
                if clock["closed_between_cycles"]:
                    detail(
                        name + " · " + label,
                        t(
                            "Seconds closed between cycles, included only in elapsed time",
                            "Segundos entre encerramento e reabertura, incluídos apenas no prazo",
                        )
                        + " · "
                        + f(clock["closed_between_cycles"]),
                    )
                rows.append(
                    [
                        name + " · " + label,
                        *[
                            f(clock[k])
                            for k in (
                                "elapsed",
                                "active",
                                "wait",
                                "unknown",
                            )
                        ],
                    ]
                )
        reasons = {
            "person": t("Person", "Pessoa"),
            "ci": t("Integration", "Integração"),
            "provider": t("Provider", "Fornecedor"),
            "capacity": t("Capacity", "Capacidade"),
            "queue": t("Queue", "Fila"),
            "paused": t("Paused on purpose", "Pausa decidida"),
            "next_step": t("No next step set", "Sem próximo passo definido"),
            "multiple": t("Concurrent", "Simultâneas"),
            "other": t("Other", "Outras"),
        }
        waits = " · ".join(
            reasons[k] + " " + f(s[k]) + " s"
            for k in sorted(reasons, key=lambda k: -(s.get(k) or 0))
            if s.get(k)
        )
        detail(
            name + t(" · time coverage", " · cobertura do tempo"),
            frac(q["timed"], q["deliveries"])
            + t(" deliveries timed", " entregas com intervalos"),
            waits
            or (
                t(
                    "No attributable waiting interval in the covered sample.",
                    "Sem espera atribuível nos intervalos cobertos.",
                )
                if waited
                else t(
                    "Waits were recorded, but only on requests without complete times. They are not counted here.",
                    "Há espera registrada, mas só em pedidos sem horários completos. Ela não entra nesta conta.",
                )
                if q["cohorts"]["delivered"].get("with_waits_untimed")
                else t(
                    "Nobody recorded waits for these deliveries.",
                    "Ninguém registrou esperas para estas entregas.",
                )
                if "with_waits" in q["cohorts"]["delivered"]
                else t(
                    "These saved metrics do not say whether waits were recorded.",
                    "Estas métricas salvas não dizem se houve registro de espera.",
                )
            ),
            t(
                "Work overlapping wait, in seconds",
                "Trabalho simultâneo a uma espera, em segundos",
            )
            + " · "
            + f(s["work_wait_overlap"] if waited else None),
            t(
                "Unexplained seconds after approval",
                "Segundos sem explicação após aprovação",
            )
            + " · "
            + f(s["unknown_after_approval"]),
        )
        for kind, label in [
            ("open", t("Open at cutoff", "Em aberto no corte")),
            ("stopped", t("Other outcomes", "Outros desfechos")),
        ]:
            group = q["cohorts"][kind]
            if not group["items"]:
                continue
            clock = group["seconds"]
            detail(
                name + " · " + label,
                frac(group["timed"], group["items"])
                + t(" requests timed", " pedidos com intervalos"),
                t("Documented wait in seconds", "Espera registrada em segundos")
                + " · "
                + f(clock["wait"] if timeline.recorded(group) else None),
                " · ".join(
                    reasons[k] + " " + f(clock[k]) + " s"
                    for k in sorted(reasons)
                    if clock.get(k)
                )
                or t(
                    "No documented cause in the covered sample.",
                    "Sem causa registrada na amostra coberta.",
                ),
            )
        actors = q["actors"]
        origins = {
            "request": t("request", "pedido"),
            "evaluation": t("evaluation", "avaliação"),
            "context": t("context", "contexto"),
            "environment": t("environment", "ambiente"),
            "model": t("model", "modelo"),
            "tool": t("tool", "ferramenta"),
            "unknown": t("unknown", "sem dado"),
        }
        causes = " · ".join(
            origins[k] + " " + f(val) for k, val in sorted(q["failure_origins"].items())
        )
        c = q["blockers"]
        detail(
            name + t(" · interventions", " · intervenções"),
            t("Human decisions with minutes", "Ações humanas com duração")
            + " · "
            + frac(q["timed_human_actions"], actors["human"]),
            t(
                "Human, delegated, automatic, unattributed",
                "Humanas, delegadas, automáticas, sem autor",
            )
            + " · "
            + " / ".join(
                f(actors[k]) for k in ("human", "delegated", "automatic", "unknown")
            ),
            t("Recorded human minutes", "Minutos humanos registrados")
            + " · "
            + f(q["human_min"]),
            t(
                "Identical blocker sets and same-size sets with different issues",
                "Grupos idênticos e grupos que trocaram pendências sem mudar de tamanho",
            )
            + " · "
            + frac(c.get("identical", 0), c.get("comparisons"))
            + " / "
            + frac(c.get("churn", 0), c.get("comparisons")),
            t(
                "Origins of failed attempts and change requests",
                "Origem das tentativas que falharam e dos pedidos de correção",
            )
            + " · "
            + (causes or b["labels"]["missing"]),
        )
    table(
        t("Elapsed time by outcome", "Prazo por situação do pedido"),
        t(
            "Seconds per group. Open items end at the cutoff. Concurrent work counts once per item and takes precedence over wait.",
            "Segundos por grupo. Pedidos abertos vão até o corte. Trabalho simultâneo conta uma vez por item e tem prioridade sobre a espera.",
        ),
        [
            t("Scope", "Área"),
            t("Elapsed", "Prazo"),
            t("Work", "Trabalho"),
            t("Wait", "Espera"),
            t("Unknown", "Sem explicação"),
        ],
        rows,
    )
    if d["priority"] in ("wait", "unexplained"):
        # The evidence shown first belongs to the area the finding is about.
        other = {
            "product": t("Process", "Processo"),
            "factory": t("Product", "Produto"),
        }
        b["details"].sort(key=lambda r: r[0].split(" · ")[0] == other[scope])
    if d["wait_events"] is not None and not d["wait_events"]:
        b["limits"].append(
            t(
                "This file has no wait events. Zero documented wait means nobody recorded one, not that nobody waited.",
                "Este arquivo não traz eventos de espera. Espera registrada zero quer dizer que ninguém anotou, não que ninguém esperou.",
            )
        )
    b["limits"].append(
        t(
            "Unexplained gaps can include unrecorded work. Only complete intervals enter the time breakdown.",
            "Lacunas podem incluir trabalho sem registro. Só intervalos completos entram na divisão do prazo.",
        )
    )
    detail(
        t("Original starts", "Pedidos originais"),
        t("Observed over declared", "Observados sobre o total declarado")
        + " · "
        + frac(d["observed_starts"], d["expected_starts"]),
        t(
            "Without an independent queue count the denominator remains unverified.",
            "Sem contagem independente da fila, o total de pedidos permanece incerto.",
        ),
    )


def largest(reasons, z, t, f):
    top = max(reasons, key=lambda k: z[k])
    name = t(*insights.REASONS[top]).lower()
    # Same units as the rest of the cards.
    return t("Largest reason", "Maior motivo") + f" · {name} {f(z[top] / 60)} min"


def provisional(d, rule, t, f):
    """What the records suggest while they are incomplete, with what is missing."""

    def span(seconds):
        long = seconds >= 36000
        return f(seconds / (3600 if long else 60)) + (" h" if long else " min")

    kind = d["provisional"]
    # A source without waits always leaves idle time unexplained. Say so.
    blind = not d["wait_events"]
    groups = {
        "delivered": t("Delivered", "Entregues"),
        "open": t("Open at cutoff", "Abertos no corte"),
        "stopped": t("Other outcomes", "Outros desfechos"),
    }
    facts = {
        "quality": (
            "Some deliveries failed a later check or were reverted",
            "Há entregas que falharam em conferência posterior ou foram revertidas",
        ),
        "unexplained": (
            "At least half of the time in progress has no recorded agent work",
            "Pelo menos metade do tempo em andamento não tem trabalho de agente registrado",
        )
        if blind
        else (
            "The largest share of the time in progress is unexplained",
            "A maior parcela do tempo em andamento está sem explicação",
        ),
        "wait": (
            "Recorded waits exceed agent work",
            "A espera registrada supera o trabalho dos agentes",
        ),
        "rework": (
            "Some blockers persist or give way to as many new ones, or a retry shows no progress",
            "Há pendências que persistem ou são trocadas por outras, ou tentativas sem progresso",
        ),
        "followup": (
            "Some deliveries have no independent passing check after the follow-up window",
            "Há entregas sem conferência independente aprovada depois do prazo de acompanhamento",
        ),
        "queue": (
            "Approved requests are still unpublished",
            "Há pedidos aprovados sem publicação",
        ),
        "failure": ("Some attempts failed", "Há tentativas que falharam"),
    }
    fact, lines = t(*facts[kind]), []
    areas = {"product": t("Product", "Produto"), "factory": t("Process", "Processo")}
    several = len(d["scopes"]) > 1
    names = [
        " · ".join([areas[scope]] * several + [groups[g].lower() for g in [group] if g])
        for scope, group in timeline.where(d, kind)
    ]
    if any(names):
        fact += " (" + ", ".join(names) + ")"
    if kind in ("wait", "unexplained"):
        for scope, v in d["scopes"].items():
            area = areas[scope]
            for name, group in v["timeline"]["cohorts"].items():
                if not group["timed"]:
                    continue
                z = group["seconds"]
                noted = timeline.recorded(group)
                parts = [
                    (t("elapsed", "prazo"), "elapsed"),
                    (t("agent work", "trabalho dos agentes"), "active"),
                    (t("documented wait", "espera registrada"), "wait"),
                    (
                        t("unexplained", "sem explicação")
                        if noted
                        else t("no recorded work", "sem trabalho registrado"),
                        "unknown",
                    ),
                    (
                        t("closed between cycles", "encerrado entre ciclos"),
                        "closed_between_cycles",
                    ),
                ]
                shown = [
                    label + " " + span(z[k])
                    for label, k in parts
                    if (k != "wait" or noted) and (z[k] or k != "closed_between_cycles")
                ]
                held = group.get("wait_requests")
                if held:
                    top = max(held, key=lambda k: z[k])
                    name_ = t(*insights.REASONS[top]).lower()
                    shown.append(
                        t("largest recorded reason ", "maior motivo registrado ")
                        + f"{name_} {span(z[top])}"
                    )
                noun = (
                    t("request", "pedido")
                    if group["timed"] == 1
                    else t("requests", "pedidos")
                )
                lines.append(
                    f"{area} · {groups[name]} · {f(group['timed'])} {noun} · "
                    + ", ".join(shown)
                )
    untimed = sum(
        g["items"] - g["timed"]
        for v in d["scopes"].values()
        for g in v["timeline"]["cohorts"].values()
    )
    gaps = [
        t("attempts missing ", "tentativas ausentes ") + f(d["missing_attempts"])
        if d["missing_attempts"] is not None
        else t(
            "no independent count of attempts", "sem total independente de tentativas"
        ),
        t("requests missing ", "pedidos ausentes ") + f(d["missing_starts"])
        if d["missing_starts"] is not None
        else t("no independent count of requests", "sem total independente de pedidos"),
    ]
    if untimed:
        gaps.append(
            t("requests without complete times ", "pedidos sem horários completos ")
            + f(untimed)
        )
    if d["attempt_index_gaps"]:
        gaps.append(
            t("gaps in the sequence ", "falhas na sequência ")
            + f(d["attempt_index_gaps"])
        )
    return [
        t("Main finding so far", "Principal achado até aqui") + " · " + fact,
        t(
            "Provisional. Completing the records can change it.",
            "Provisório. Completar os registros pode mudar esta leitura.",
        ),
        *lines,
        t("Next step", "Próximo passo") + " · " + t(*rule[:2]) + ". " + t(*rule[2:4]),
        t("Still open", "Ainda em aberto") + " · " + ", ".join(gaps) + ".",
    ]


def study_view(d, b, t, f, frac, card, detail, table, propose):
    s = d["insights"]
    rows = []
    tests = s.get("experiments", {})
    labels = {
        "medium-high": t("Medium to high", "Médio para alto"),
        "medium-low": t("Medium to low", "Médio para baixo"),
        "medium-repeat": t("Repeat medium", "Repetir médio"),
        "check-criteria": t("Check criteria", "Conferir critérios"),
        "short-guide": t("Short guide", "Guia curto"),
        "no-guide": t("No guide", "Sem guia"),
        "rules": t("Extra rules", "Regras extras"),
        "challenge": t("Challenge test", "Contestar teste"),
    }
    for name, x in tests.items():
        label = labels.get(name, name) if d["layout"] == "embedded-panel" else name
        if "coverage" in x:
            cov = x["coverage"]
            if any(q["excluded"] for q in cov) or not x["pairs"]:
                detail(
                    label + t(" · all attempts", " · todas as tentativas"),
                    t(
                        "Excluded, reference and candidate",
                        "Excluídas, referência e alternativa",
                    )
                    + " · "
                    + " / ".join(frac(q["excluded"], q["attempts"]) for q in cov),
                    t(
                        "Known seconds before filters",
                        "Segundos conhecidos antes dos filtros",
                    )
                    + " · "
                    + " / ".join(f(q["seconds"]["known_sum"]) for q in cov),
                    t(
                        "Matched results can favor a side with excluded failures.",
                        "Resultados pareados podem favorecer o lado com falhas excluídas.",
                    ),
                )
            if not x["pairs"]:
                continue
        q = x.get("recheck")
        if q:
            detail(
                label + t(" · recheck", " · reavaliação"),
                f(q["n"])
                + t(" pairs of unchanged artifacts", " pares de versões preservadas"),
                t(
                    "Passes on original tests, reference and candidate",
                    "Aprovações originais, referência e alternativa",
                )
                + " · "
                + " / ".join(map(f, q["original"])),
                t("Passes on independent tests", "Aprovações nos testes independentes")
                + " · "
                + " / ".join(map(f, q["independent"])),
                t(
                    "Failed checks shared, reference only and candidate only",
                    "Falhas em comum, só na referência e só na alternativa",
                )
                + " · "
                + " / ".join(
                    f(q[k]) for k in ("shared", "reference_only", "candidate_only")
                ),
                t("Pairs with a different failure set", "Pares com falhas diferentes")
                + " · "
                + frac(q["changed"], q["n"]),
            )
        secs, tok = x["seconds"], x["tokens"]
        rows.append(
            [
                label,
                x["pairs"],
                f(secs.get("net")),
                f(tok.get("net")),
                f(x["passed"].get("net")),
            ]
        )
        notes = []
        for metric, val in [
            (t("Time in seconds", "Tempo em segundos"), secs),
            (t("Tokens", "Tokens"), tok),
            (t("Passes", "Aprovações"), x["passed"]),
        ]:
            if not val["n"]:
                continue
            notes.append(
                metric
                + " · "
                + f(val["reference"])
                + " → "
                + f(val["candidate"])
                + " · "
                + t("higher in ", "maior em ")
                + frac(val["higher"], val["n"])
                + t(" pairs, median change ", " pares, diferença mediana ")
                + f(val["median"])
            )
            check = val["excluding_one_base"]
            if check and (check["sign_flips"] or check["hits_zero"]):
                notes.append(
                    t(
                        "Range without one task base at a time",
                        "Intervalo ao retirar uma tarefa base por vez",
                    )
                    + " · "
                    + f(check["min"])
                    + " / "
                    + f(check["max"])
                )
        detail(
            label,
            f(x["pairs"])
            + t(" pairs", " pares")
            + " · "
            + f(x["bases"])
            + t(" bases", " bases")
            + " · "
            + f(sum(x["unmatched"]))
            + t(" unmatched", " sem par"),
            *(
                notes
                or [
                    t(
                        "No measure shared within a pair.",
                        "Nenhuma medida em comum nos pares.",
                    )
                ]
            ),
        )
    if rows:
        table(
            t("What changed on the same work", "O que mudou nas mesmas tarefas"),
            t(
                "Candidate minus reference. Totals include only covered pairs per measure. Expand each study for coverage.",
                "Alternativa menos referência. Cada medida usa apenas pares com cobertura. Veja a base de cada uma nos detalhes.",
            ),
            [
                t("Trial", "Ensaio"),
                t("Pairs", "Pares"),
                t("Seconds", "Segundos"),
                "Tokens",
                t("Passes", "Aprovações"),
            ],
            rows,
        )
    if "review_order" in s:
        order_detail(s["review_order"], t, f, frac, detail)
    if "attempts" in s:
        a = s["attempts"]
        notes = []
        for k, n in [
            ("lost_if_valid_only", t("Valid only", "Só válidas")),
            ("lost_if_last_only", t("Last only", "Só a última")),
        ]:
            v = a[k]
            notes.append(
                n
                + " · "
                + f(v["n"])
                + t(" omitted attempts", " tentativas excluídas")
                + " · "
                + f(v["seconds"]["known_sum"])
                + " s · "
                + f(v["tokens"]["known_sum"])
                + " tokens · "
                + t("token coverage", "cobertura de tokens")
                + " "
                + frac(v["tokens"]["observed"], v["n"])
            )
        detail(
            t("What disappears under each filter", "O que desaparece com cada filtro"),
            t("Reused execution labels", "Identificadores repetidos")
            + " · "
            + f(a["reused"]),
            *notes,
            t(
                "The filters overlap. Never add their losses.",
                "Os filtros se sobrepõem. Não some as perdas.",
            ),
        )
    if "stages" in s:
        v = s["stages"]
        notes = []
        for field, unit in [("tokens", "tokens"), ("seconds", "s")]:
            q = v[field]
            if q:
                notes.append(
                    t(
                        "Setup, build and total change",
                        "Variação na preparação, na execução e no total",
                    )
                    + " · "
                    + " / ".join(
                        f(q[k]) for k in ("setup_change", "build_change", "net")
                    )
                    + " "
                    + unit
                )
                if q["batches_to_cover_setup"]:
                    notes.append(
                        t(
                            "Batches to cover setup if each saves the same amount",
                            "Lotes necessários para cobrir a preparação se a redução se repetir",
                        )
                        + f" ({unit}) · "
                        + f(q["batches_to_cover_setup"])
                    )
        detail(
            t("Setup belongs in the total", "Incluir o preparo na conta"),
            t("Task bases", "Tarefas base") + " · " + f(v["bases"]),
            *(notes or [b["labels"]["missing"]]),
            t(
                "The reuse calculation is a scenario. Tokens are not interchangeable with cash.",
                "O reaproveitamento é uma simulação. O saldo em tokens não mede dinheiro.",
            ),
        )
    if "blockers" in s:
        notes = [
            q["group"]
            + " · "
            + frac(q["approvals"], q["n"])
            + " · "
            + f(q["hours_per_approval"])
            + " h"
            for q in s["blockers"]
        ]
        detail(
            t("Effort per approval", "Esforço por aprovação"),
            t(
                "Open issues, approvals and hours per approval",
                "Pendências, aprovações e horas por aprovação",
            ),
            *notes,
            t(
                "An item can repeat. Harder work may attract more review.",
                "Um item pode aparecer várias vezes. Casos difíceis podem exigir mais revisão.",
            ),
        )
    if "clock_coverage" in s:
        cov = s["clock_coverage"]
        detail(
            t("Timeline selection", "Seleção de trilhas"),
            t("Completed", "Concluídas")
            + " · "
            + frac(cov["n"] - cov["excluded"], cov["n"]),
            t(
                "Other outcomes excluded from elapsed time",
                "Outros desfechos fora do cálculo do prazo",
            )
            + " · "
            + f(cov["excluded"]),
        )
    for key, q in s.get("clocks", {}).items():
        label = {
            "product": t("Product", "Produto"),
            "test": t("Test", "Ensaio"),
            "unclassified": t("Other", "Outros"),
        }[key]
        detail(
            label + t(" · completed timelines", " · trilhas concluídas"),
            f(q["n"]) + t(" items", " itens") + " · " + f(q["elapsed_min"]) + " min",
            t(
                "Minutes recorded as waiting for a person, external service and work",
                "Minutos registrados como espera por pessoa, serviço externo e trabalho",
            )
            + " · "
            + " / ".join(f(q[k]) for k in ("person_min", "external_min", "work_min")),
            t("Longest wait for a person", "Maior espera por pessoa")
            + " · "
            + f(q["longest_person_min"])
            + " min",
            t(
                "Waiting for a decision is not human labor time.",
                "Esperar uma decisão não mede o tempo de trabalho da pessoa.",
            ),
        )
    if "decisions" in s:
        a = s["decisions"]
        detail(
            t("Who decided", "Quem decidiu"),
            t("Unattributed", "Sem autor") + " · " + frac(a["unknown"], a["n"]),
            t("Human, delegated, automatic", "Humanas, delegadas, automáticas")
            + " · "
            + " / ".join(f(a[k]) for k in ("human", "delegated", "automatic")),
        )
    if "product" in s.get("clocks", {}):
        p = s["clocks"]["product"]
        if (
            p["person_min"] > p["work_min"]
            and p["n"] > 1
            and p["longest_person_min"] > p["person_min"] / 2
        ):
            b["title"] = t(
                f"One delivery accounts for {f(p['longest_person_min'])} of {f(p['person_min'])} minutes waiting for a person.",
                f"Uma só entrega concentrou {f(p['longest_person_min'])} dos {f(p['person_min'])} minutos de espera por alguém.",
            )
            b["situation"] = t(
                "Completed product items only. Other outcomes and tests are excluded.",
                "Só entregas de produto. Ensaios e outros desfechos ficam de fora.",
            )
            b["cards"].clear()
            card(
                t("Product deliveries", "Entregas de produto"),
                p["n"],
                t("Median minutes", "Mediana em minutos") + " · " + f(p["median_min"]),
            )
            card(
                t("Waiting on a person", "Espera por pessoa"),
                f(p["person_min"]) + " min",
                t("Longest item wait", "Maior espera por item")
                + " · "
                + f(p["longest_person_min"])
                + " min",
            )
            card(
                t("External service", "Serviço externo"),
                f(p["external_min"]) + " min",
                t("Work time in minutes", "Trabalho em minutos")
                + " · "
                + f(p["work_min"]),
            )
            b["details"].insert(
                0,
                [
                    t(
                        "Remove the longest wait as a sensitivity check",
                        "Recalcular sem a entrega com a maior espera",
                    ),
                    t("Remaining items", "Itens restantes") + " · " + f(p["n"] - 1),
                    t(
                        "Minutes awaiting people and elapsed minutes without that item",
                        "Minutos de espera por pessoa e prazo total sem esse item",
                    )
                    + " · "
                    + f(p["excluding_longest"]["person_min"])
                    + " / "
                    + f(p["excluding_longest"]["elapsed_min"]),
                    t(
                        "This is a sensitivity check. Waiting is not time spent working.",
                        "É um teste de sensibilidade. A espera não mede o tempo de trabalho da pessoa.",
                    ),
                ],
            )
            propose(
                t(
                    "Record the decision behind each long wait",
                    "Registrar qual decisão segurou cada entrega",
                ),
                t(
                    "The wait may reflect a single exceptional handoff.",
                    "A espera pode se concentrar em uma única passagem excepcional.",
                ),
                t(
                    "Compare median, total and total without the longest wait.",
                    "Comparar mediana e total com e sem a maior espera.",
                ),
            )
    if d["layout"] == "study":
        b["title"] = t(
            "Compare the same work before changing the workflow.",
            "Compare as mesmas tarefas antes de mudar o fluxo.",
        )
        b["situation"] = t(
            "Separate samples and matched cases",
            "Amostras distintas e tarefas pareadas",
        )
        if tests:
            name, first = next(iter(tests.items()))
            b["situation"] = t("First study", "Primeiro ensaio") + " · " + name
            card(
                t("Paired runs", "Pares"),
                first["pairs"],
                f(first["bases"])
                + t(" distinct task bases.", " tarefas base distintas."),
            )
            card(
                t("Token change", "Variação de tokens"),
                f(first["tokens"].get("net")),
                t("Candidate minus reference.", "Alternativa menos referência."),
            )
            card(
                t("Unmatched rows", "Linhas sem par"),
                sum(first["unmatched"]),
                t("Excluded from comparisons.", "Ficam fora das comparações."),
            )
            if first.get("recheck"):
                b["title"] = t(
                    "Check whether the original result survives independent tests.",
                    "Confira se o resultado se mantém em testes independentes.",
                )
            elif (
                first["tokens"].get("excluding_one_base", {})
                and first["tokens"]["excluding_one_base"]["sign_flips"]
            ):
                b["title"] = t(
                    "The token comparison changes sign when one task is removed.",
                    "A comparação de tokens muda de sinal ao retirar uma tarefa.",
                )
        else:
            card(
                t("Attempts", "Tentativas"),
                s.get("attempts", {}).get("attempts", {}).get("n"),
                t("Before quality filters.", "Antes dos filtros de qualidade."),
            )
            card(
                t("Decisions", "Decisões"),
                s.get("decisions", {}).get("n"),
                t("Includes unknown actors.", "Inclui autoria desconhecida."),
            )
            card(
                t("Issue groups", "Grupos de pendências"),
                len(s.get("blockers", [])) or None,
                t("Counts from the supplied groups.", "Grupos informados na origem."),
            )
        detail(
            t("Interpretation", "Interpretação"),
            t(
                "Check cost and quality together.",
                "Examinar custo e qualidade em conjunto.",
            ),
            t(
                "Keep failures in the cost ledger even when they cannot be graded.",
                "Manter falhas na conta de esforço mesmo quando não for possível avaliar o resultado.",
            ),
        )
        b["limits"].append(
            t(
                "Repeats share a base. Differences do not demonstrate generalization or savings in cash.",
                "Repetições compartilham a mesma base. As diferenças não provam generalização ou economia financeira.",
            )
        )
        if any(x.get("recheck") for x in tests.values()):
            propose(
                t("Hold out independent cases", "Reservar casos independentes"),
                t(
                    "The original checks may favor the proposed change.",
                    "Os testes de origem podem favorecer a mudança.",
                ),
                t(
                    "Independent passes and new failures by base.",
                    "Aprovações independentes e novas falhas por tarefa base.",
                ),
            )
        elif "attempts" in s:
            propose(
                t(
                    "Preserve each attempt before filtering",
                    "Preservar cada tentativa antes de filtrar",
                ),
                t(
                    "A later result can hide earlier consumption.",
                    "Um resultado posterior pode esconder o consumo anterior.",
                ),
                t(
                    "Reconcile attempt counts and coverage.",
                    "Conferir contagem de tentativas e cobertura.",
                ),
            )
        else:
            propose(
                t("Repeat with fresh controls", "Repetir com novos controles"),
                t(
                    "The effect may depend on work mix.",
                    "O efeito pode depender do tipo de tarefa.",
                ),
                t(
                    "Measure both arms on comparable work.",
                    "Medir os dois fluxos nas mesmas tarefas.",
                ),
            )
