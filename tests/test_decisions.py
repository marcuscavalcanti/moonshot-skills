import copy
import json
from pathlib import Path
import sys
import subprocess
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[1] / "skills" / "agent-flow-metrics"
EX = SKILL / "examples"
sys.path.insert(0, str(SKILL / "scripts"))
import contrasts
import events
import exports
import reach
import sessions
import sources
import studies
import timeline
import views
from common import csv_rows, json_lines, stamp

CUT = stamp("2026-03-12T00:00:00Z")


def study():
    return json.loads((EX / "study.json").read_text())


def handoffs():
    return json_lines((EX / "handoffs.jsonl").read_bytes())


def measure(rows, expected=2, starts=1):
    return events.measure(rows, CUT, "all-starts", expected, 168, starts)


def scope(x):
    return x["scopes"]["product"]


class Timeline(unittest.TestCase):
    def test_explicit_wait(self):
        out = measure(handoffs())
        t = scope(out)["timeline"]
        self.assertEqual(out["priority"], "wait")
        self.assertEqual(
            [
                t["seconds"][v]
                for v in (
                    "elapsed",
                    "active",
                    "wait",
                    "unknown",
                    "person",
                    "unknown_after_approval",
                )
            ],
            [4800, 900, 3600, 300, 3600, 120],
        )
        self.assertEqual(t["human_min"], 3)
        self.assertEqual(t["actors"]["human"], 1)
        self.assertEqual(t["failure_origins"], {"evaluation": 1})
        self.assertEqual(scope(out)["work_per_verified"], dict(tokens=160, time_s=900))
        self.assertIsNone(
            scope(measure(handoffs(), starts=None))["work_per_verified"]["tokens"]
        )

    def test_gaps_are_not_waits(self):
        rows = handoffs()
        rows.pop(3)
        m = measure(rows)
        self.assertEqual(m["priority"], "unexplained")
        t = scope(m)["timeline"]["seconds"]
        self.assertEqual((t["unknown_after_work"], t["wait"]), (3900, 0))
        x = views.build("events", m, "en", "Flow", "read")
        y = views.build("events", measure(handoffs()), "en", "Flow", "read")
        self.assertNotEqual(x["action"], y["action"])

    def test_finding_survives_open_coverage(self):
        rows = handoffs()
        rows.pop(3)
        self.assertIsNone(measure(rows)["provisional"])
        for lang, title, missing in (
            ("en", "Main finding so far", "attempts missing 1, no independent count"),
            ("pt-BR", "Principal achado até aqui", "tentativas ausentes 1, sem total"),
        ):
            m = measure(rows, 3, None)
            self.assertEqual(
                (m["priority"], m["provisional"]), ("coverage", "unexplained")
            )
            b = views.build("events", m, lang, "Flow", "read")
            # Coverage keeps the decision. The finding comes first among the details.
            self.assertEqual(b["action"]["change"] + ".", b["title"])
            self.assertIn(title, b["details"][0][0])
            # The headline names the group it holds for.
            self.assertRegex(b["details"][0][0], r"\((delivered|entregues)\)$")
            self.assertNotIn(b["action"]["change"], b["details"][0][0])
            self.assertIn("80 min", b["details"][0][2])
            self.assertIn("65 min", b["details"][0][2])
            self.assertIn(missing, b["details"][0][-1])

    def test_source_without_waits_never_reads_as_no_wait(self):
        rows = [r for r in handoffs() if r["type"] != "wait"]
        for lang, claim, limit in (
            ("en", "no recorded agent work", "not that nobody waited"),
            (
                "pt-BR",
                "não tem trabalho de agente registrado",
                "não que ninguém esperou",
            ),
        ):
            blind = views.build("events", measure(rows, 3, None), lang, "Flow", "read")
            self.assertIn(claim, blind["details"][0][0])
            self.assertNotRegex(blind["details"][0][2], "wait|espera")
            self.assertIn(limit, " ".join(blind["limits"]))
            seen = views.build("events", measure(handoffs(), 3), lang, "Flow", "read")
            self.assertNotIn(limit, " ".join(seen["limits"]))
            # The time table leaves the wait empty instead of printing a zero.
            for report, value in ((blind, None), (seen, "60")):
                table = next(c for c in report["chapters"] if "columns" in c)
                self.assertEqual(table["rows"][1][1], value)

    def test_provisional_quality_and_no_finding(self):
        rows = handoffs()
        next(r for r in rows if r["type"] == "verify")["check"] = "bad"
        m = measure(rows, 3)
        self.assertEqual((m["priority"], m["provisional"]), ("coverage", "quality"))
        quiet = [r for r in handoffs() if r["type"] == "opened"]
        quiet += [dict(quiet[0], id="s", type="abstained")]
        m = measure(quiet, 1)
        self.assertEqual((m["priority"], m["provisional"]), ("coverage", None))
        b = views.build("events", m, "en", "Flow", "read")
        self.assertNotIn("Main finding", b["details"][0][0])

    def test_parallel_time_has_one_owner(self):
        rows = handoffs()
        rows[3]["started_at"] = rows[1]["started_at"]
        rows.insert(3, dict(rows[3], id="another", reason="ci"))
        rows.insert(2, dict(rows[1], id="parallel", phase="checks"))
        t = scope(measure(rows, 3))["timeline"]["seconds"]
        self.assertEqual(
            (t["active"], t["multiple"], t["work_wait_overlap"]), (900, 3600, 900)
        )
        self.assertEqual(t["elapsed"], t["active"] + t["unknown"] + t["wait"])

    def test_incomplete(self):
        rows = handoffs()
        del rows[1]["started_at"]
        o = measure(rows)
        self.assertEqual(o["priority"], "timing")
        self.assertIsNone(scope(o)["timeline"]["seconds"]["wait"])
        for o in [measure(rows, 3), measure(rows, 2, 2)]:
            self.assertIsNone(scope(o)["completion"])
            self.assertEqual(o["priority"], "coverage")

    def test_invalid_wait_and_false_origin(self):
        for index, change in [
            (3, {"evidence": None}),
            (3, {"reason": "invented"}),
            (2, {"origin": "model"}),
            (4, {"actor": "delegated"}),
        ]:
            rows = handoffs()
            rows[index].update(change)
            with self.assertRaises(ValueError):
                measure(rows)

    def test_reviews_without_blockers_are_not_compared(self):
        def compared(*sets):
            rows = handoffs()
            for i, blockers in enumerate(sets):
                rows.append(
                    dict(
                        id=f"r{i}",
                        item="A",
                        type="review",
                        at=f"2026-03-01T10:2{i}:00Z",
                        decision="changes",
                        blockers=blockers,
                        evidence=f"q{i}",
                    )
                )
            c = scope(measure(rows))["timeline"]["blockers"]
            return c.get("comparisons", 0), c.get("identical", 0)

        self.assertEqual(compared([], []), (0, 0))
        self.assertEqual(compared([], ["a"]), (1, 0))
        self.assertEqual(compared(["a"], ["a"]), (1, 1))

    def test_churn_is_not_repetition(self):
        rows = handoffs()
        for i, s in enumerate([["a", "b"], ["a", "b"], ["b", "c"], ["b"]]):
            rows.append(
                dict(
                    id=f"r{i}",
                    item="A",
                    type="review",
                    at=f"2026-03-01T10:2{i}:00Z",
                    decision="changes",
                    blockers=s,
                    evidence=f"q{i}",
                )
            )
        c = scope(measure(rows))["timeline"]["blockers"]
        self.assertEqual(
            [
                c[k]
                for k in ("identical", "churn", "shrinking", "cleared", "introduced")
            ],
            [1, 1, 1, 2, 1],
        )
        self.assertEqual(measure(rows)["priority"], "wait")
        rows[3]["at"] = "2026-03-01T11:00:00Z"
        rows[2]["at"] = rows[3]["started_at"] = "2026-03-01T10:55:00Z"
        self.assertEqual(measure(rows)["priority"], "rework")

    def test_quality_first(self):
        rows = handoffs()
        rows[-1]["check"] = "bad"
        self.assertEqual(measure(rows)["priority"], "quality")
        self.assertIsNone(scope(measure(rows))["work_per_verified"]["tokens"])


class Reconciliation(unittest.TestCase):
    def test_undeclared_starts_and_labels(self):
        rows = handoffs()
        rows[0]["expected"] = "deliver"
        output = measure(rows, starts=None)
        self.assertFalse(output["source_reconciled"])
        self.assertIsNone(scope(output)["completion"])
        self.assertEqual(output["priority"], "coverage")
        self.assertEqual(scope(output)["unscored_labels"], 1)
        rows[0].update(actor="human", evidence="e")
        with self.assertRaises(ValueError):
            measure(rows)

    def test_open_at_cut(self):
        rows = handoffs()
        w = dict(rows[3], started_at=rows[1]["at"], at=CUT.isoformat())
        out = measure([*rows[:2], w], 1)
        self.assertEqual(out["priority"], "wait")
        q = scope(out)["timeline"]["cohorts"]
        self.assertEqual(
            q["open"]["seconds"]["person"],
            (CUT - stamp(w["started_at"])).total_seconds(),
        )
        self.assertIsNone(q["delivered"]["seconds"]["wait"])
        self.assertIn(
            "Open at cutoff", str(views.build("events", out, "en", "Flow", "today"))
        )

    def test_reopened(self):
        rows = handoffs()[:-1]
        rows.extend(
            [
                dict(item="A", type="reopened", id="again", at="2026-03-01T11:30:00Z"),
                dict(
                    rows[2],
                    started_at="2026-03-01T11:30:00Z",
                    at="2026-03-01T11:40:00Z",
                    id="q",
                    cycle=2,
                    attempt=1,
                ),
                dict(rows[5], at="2026-03-01T11:40:00Z", id="again2", version="rev3"),
            ]
        )
        q = scope(measure(rows, 3))["timeline"]
        self.assertEqual(q["timed"], 1)
        self.assertEqual(q["seconds"]["closed_between_cycles"], 600)
        self.assertEqual(q["seconds"]["active"], 1500)

    def test_parent_clock_and_young_delivery(self):
        r = handoffs()
        closing = "2026-03-01T11:00:00Z"
        parent = dict(
            r[2],
            id="outer",
            inclusive=True,
            started_at=r[1]["started_at"],
            at=closing,
            attempt=1,
        )
        child = dict(r[2], parent="outer", attempt=1)
        o = events.measure(
            [r[0], parent, child, dict(r[5], at=closing)],
            stamp(closing),
            "all-starts",
            1,
            starts=1,
        )
        d = scope(o)
        self.assertEqual(d["timeline"]["seconds"]["active"], 3600)
        self.assertEqual(d["attempts"]["tokens"]["known_sum"], 100)
        self.assertEqual((d["too_recent"], d["eligible_after_window"]), (1, 0))
        self.assertEqual(o["priority"], "instrument")

    def test_empty_snapshot(self):
        rows = handoffs()
        for i, b in enumerate([[], ["new"]]):
            rows.append(
                dict(
                    id=f"test{i}",
                    item="A",
                    at=f"2026-03-01T10:2{i}:00Z",
                    type="review",
                    decision="changes",
                    blockers=b,
                    evidence="data",
                )
            )
        self.assertEqual(scope(measure(rows))["timeline"]["blockers"]["growing"], 1)

    def test_missing_read_invalid_attempt(self):
        a = dict(
            valida=True,
            experimento="A1",
            config="sem-regras",
            tarefa="t1",
            tarefaBase="b",
            rep=1,
            resolveu=True,
            segundos=100,
            execucao="x1",
        )
        b = dict(a, config="com-regras", segundos=90, execucao="x2")
        x = exports.trials(
            [
                a,
                dict(a, tarefa="t2", execucao="x3"),
                b,
                dict(
                    b,
                    tarefa="t2",
                    valida=False,
                    resolveu=False,
                    segundos=3000,
                    execucao="x4",
                ),
            ]
        )[0]["rules"]
        self.assertEqual(x["pairs"], 1)
        self.assertEqual(x["coverage"][1]["excluded"], 1)
        self.assertEqual(x["coverage"][1]["seconds"]["known_sum"], 3090)
        y = exports.panel(
            dict(
                exp=dict(
                    execucoes=[],
                    revisor=dict(
                        julgado=dict(lista=[]),
                        porCodigo=[dict(codigo="x", leitura1=True, leitura2=None)],
                    ),
                )
            )
        )["review_order"]
        self.assertEqual(y["missing"], 1)
        self.assertEqual(y["reverse"]["eligible"], 0)

    def test_stage_wait_is_unproven(self):
        heading = '<h3 id="etapas">Da primeira execução até o ar</h3>'
        note = "8 antes, 6 agora. registro completo: 2 de 6. até o ar, 70% do tempo é espera. Na semana anterior eram 65%"
        names = (
            "Total por item",
            "Conferência",
            "Execução",
            "Prova registrada",
            "Revisão",
            "Pacote",
            "Entre conferência e execução",
            "Entre código e revisão",
            "Depois da revisão",
            "Aprovado, sem pacote",
            "Mac desligado",
        )
        source = (
            heading
            + note
            + "".join(
                f"<td>{name}</td> 9 min típico 7 min 2 h típico 1,5 h" for name in names
            )
        )
        q = exports.visible_stages("<script>" + source + "</script>" + source)
        self.assertEqual(q["stages"]["before_review"]["median_min"], [7, 90])
        self.assertFalse(q["wait_identified"])
        with self.assertRaises(ValueError):
            exports.visible_stages(source.replace("2 de 6", "2 de 7"))
        self.assertIsNone(exports.visible_stages("<script>" + source + "</script>"))

    def test_elapsed_items_and_scope_active_time(self):
        r = handoffs()
        more = [dict(x, item="B", id="b" + x["id"]) for x in r]
        d = scope(measure(r + more, 4, 2))
        self.assertEqual(d["timeline"]["seconds"]["active"], 1800)
        self.assertEqual(d["attempts"]["active_s"], 900)
        self.assertEqual(d["attempts"]["time_s"]["known_sum"], 1800)

    def test_guardrails_for_missing_and_early_inputs(self):
        r = handoffs()
        del r[3]["started_at"]
        with self.assertRaises(ValueError):
            measure(r)
        with self.assertRaises(ValueError):
            exports.trials([dict(experimento="E1", valida="false")])
        q = handoffs()
        q[-1]["at"] = "2026-03-01T12:00:00Z"
        self.assertEqual(scope(measure(q))["verified_after_window"], 0)
        p = handoffs()
        p[2]["model"] = "private/path"
        with self.assertRaises(ValueError):
            measure(p)

    def test_clock_selection(self):
        values = dict(
            pessoa=7, github=1, escrever=1, revisar=1, conferir=0, parado=0, total=10
        )
        q = exports.clocks(
            [
                dict(item=item, desfecho="concluido", minutos=values)
                for item in ["teste-x", "obra-a", "obra-b", "z"]
            ]
            + [dict(desfecho="pendente")]
        )
        self.assertEqual(q["product"]["n"], 2)
        self.assertEqual(q["product"]["excluding_longest"]["person_min"], 7)
        self.assertEqual(q["unclassified"]["n"], 1)
        self.assertEqual(q["test"]["n"], 1)

    def test_cache_basis_and_mixed_ids(self):
        with tempfile.TemporaryDirectory() as root:
            p = Path(root)
            a = dict(
                input_tokens=4,
                output_tokens=300,
                cache_creation_input_tokens=12000,
                cache_read_input_tokens=50000,
            )
            row = dict(type="assistant", message=dict(usage=a, id="m"))
            (p / "a.jsonl").write_text(
                json.dumps(dict(row, requestId="x")) + "\n" + json.dumps(row)
            )
            usage = dict(
                input_tokens=62004, cached_input_tokens=50000, output_tokens=300
            )
            meta = dict(type="session_meta", payload=dict(id="c"))
            last = dict(
                type="event_msg",
                payload=dict(type="token_count", info=dict(total_token_usage=usage)),
            )
            (p / "b.jsonl").write_text(json.dumps(meta) + "\n" + json.dumps(last))
            _, d = sessions.extract(p)
            for k in ("codex_last_per_file", "claude_distinct_requests"):
                self.assertEqual(d[k]["known_sum"], 12304)
            self.assertEqual(d["repeated_snapshots"], 1)
            del a["cache_creation_input_tokens"]
            (p / "a.jsonl").write_text(json.dumps(row))
            self.assertEqual(sessions.extract(p)[1]["usage_gaps"], 1)


class Contrasts(unittest.TestCase):
    def test_concentration_and_recheck(self):
        out = contrasts.study(study())["insights"]
        q = out["experiments"]["instruction-B"]
        self.assertEqual(q["tokens"]["net"], -40)
        self.assertEqual(q["tokens"]["higher"], 2)
        self.assertEqual(q["tokens"]["excluding_one_base"]["sign_flips"], 1)
        self.assertEqual(q["recheck"]["original"], [2, 3])
        self.assertEqual(q["recheck"]["independent"], [2, 1])
        self.assertEqual(q["recheck"]["changed"], 2)
        self.assertEqual(out["stages"]["tokens"]["net"], 45)
        self.assertEqual(out["stages"]["tokens"]["batches_to_cover_setup"], 3)
        self.assertEqual(
            out["attempts"]["lost_if_last_only"]["tokens"]["known_sum"], 75
        )
        self.assertEqual(out["decisions"]["unknown"], 1)

    def test_wrong_artifact_and_missing_pair(self):
        v = study()["experiments"]["instruction-B"]
        for change in [
            dict(artifact="other"),
            dict(suite="other"),
            dict(independent=False),
        ]:
            rows = copy.deepcopy(v)
            rows[0]["recheck"].update(change)
            with self.assertRaises(ValueError):
                contrasts.experiment(rows)
        with self.assertRaises(ValueError):
            contrasts.experiment(v + v)
        rows = v[:-1]
        del rows[0]["tokens"]
        q = contrasts.experiment(rows)
        self.assertEqual((q["pairs"], q["tokens"]["n"], q["unmatched"]), (2, 1, [1, 0]))

    def test_missing_is_not_free(self):
        v = study()["stages"]
        v[0].pop("tokens")
        self.assertIsNone(contrasts.stages(v)["tokens"])
        with self.assertRaises(ValueError):
            contrasts.stages(v[:-1])

    def test_predeclared_margin(self):
        rows = csv_rows((EX / "routes.csv").read_bytes())
        res = studies.cases(rows, CUT, 168, "M-high", {"quality_margin_pp": 2})[
            "comparisons"
        ]["M-medium"]
        self.assertEqual(res["quality_delta_pp"], -25)
        self.assertIs(res["outside_margin"], True)
        rows[0]["reviewer"] = "other"
        self.assertIsNone(
            studies.cases(rows, CUT, 168, "M-high", {"quality_margin_pp": 2})[
                "comparisons"
            ]["M-medium"]["outside_margin"]
        )

    def test_within_team_only(self):
        rows = csv_rows((EX / "trends.csv").read_bytes())
        a, b = timeline.trends(rows)["comparisons"]
        self.assertAlmostEqual(a["durable_per_day_change"], 0.2)
        self.assertIsNone(b["durable_per_day_change"])
        with self.assertRaises(ValueError):
            timeline.trends(rows + [rows[0]])

    def test_replay_order_and_unknown(self):
        rows = [
            dict(
                base="A",
                case="X",
                rep=1,
                truth="unknown",
                first="pass",
                second="flag",
                second_seconds=30,
            ),
            dict(
                base="B", case="Y", rep=1, truth="defect", first="pass", second="pass"
            ),
        ]
        out = studies.reviews(rows)["order"]
        self.assertEqual(out["forward"]["additional_blocks"], 1)
        self.assertEqual(out["reverse"]["additional_blocks"], 0)
        self.assertEqual(out["missed_both"], 1)
        self.assertEqual(out["forward"]["on_known"], 0)
        self.assertEqual(out["forward"]["reread_seconds"]["observed"], 1)

    def test_graph(self):
        g = json.loads((EX / "graph.json").read_text())
        x = reach.graph(g)
        self.assertEqual(
            (x["distinct"], x["occurrences"], x["cycles"], x["states"]["unknown"]),
            (3, 4, 2, 1),
        )
        self.assertEqual(x["impact"][0]["reachable"], 3)
        self.assertNotIn("store", json.dumps(x))
        bad = copy.deepcopy(g)
        bad["items"][0]["state"] = "blocked"
        with self.assertRaises(ValueError):
            reach.graph(bad)
        g["features"][0]["depends_on"] = ["missing"]
        with self.assertRaises(ValueError):
            reach.graph(g)

    def test_break_even_and_partial_price(self):
        self.assertIsNone(contrasts.break_even(1, 0, 1, 3))
        self.assertEqual(
            contrasts.break_even(1.2, 1, 5, 5), dict(required=6, feasible=False)
        )
        side = dict(pairs=5, accepted=3, usd_coverage=4, wall_sum=41, usd=20)
        src = dict(
            h=dict(
                A=dict(on=side, off=side, paired_delta_median_s=0, discordant=[0, 0])
            ),
            h_sensitivity=dict(
                A=dict(pairs=5, on_accepted=3, off_accepted=3, on_only=0, off_only=0)
            ),
        )
        r = sources.benchmark(src)["arms"]["A"]["break_even"]
        self.assertEqual(r["time"]["required"], 3)
        self.assertIsNone(r["estimated_price"])
        src["h"]["A"]["unaccepted"] = []
        with self.assertRaises(ValueError):
            sources.benchmark(src)

    def test_retry_threshold_and_missing(self):
        data = json.loads((EX / "daily.json").read_text())
        q = sources.daily(data)["quorum"]
        self.assertEqual(q["thresholds"]["1"], dict(first=0, final=1))
        data["rows"][1]["i"] = 3
        q = sources.daily(data)["quorum"]
        self.assertIsNone(q["thresholds"]["1"]["first"])
        self.assertIsNone(q["without"])


class Local(unittest.TestCase):
    def test_sessions(self):
        _, d = sessions.extract(EX / "session.jsonl")
        self.assertEqual(d["codex_last_per_file"]["known_sum"], 120)
        self.assertEqual(d["repeated_snapshots"], 1)
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "example.jsonl"
            row = dict(
                type="assistant",
                requestId="private-id",
                message=dict(
                    content="sensitive-canary",
                    usage=dict(
                        input_tokens=22, cache_creation_input_tokens=0, output_tokens=4
                    ),
                ),
            )
            f.write_text((json.dumps(row) + "\n") * 2)
            _, d = sessions.extract(f)
            self.assertEqual(d["claude_distinct_requests"]["known_sum"], 26)
            self.assertNotIn("sensitive-canary", str(d))
            row["message"]["usage"]["output_tokens"] = 5
            f.write_text(f.read_text() + json.dumps(row))
            with self.assertRaises(ValueError):
                sessions.extract(f)

    def test_roundtrip(self):
        for mode, name, flags in [
            (
                "events",
                "handoffs.jsonl",
                [
                    "--at",
                    CUT.isoformat(),
                    "--starts",
                    "1",
                    "--expected",
                    "2",
                    "--selection",
                    "all-starts",
                ],
            ),
            ("graph", "graph.json", []),
            ("trends", "trends.csv", []),
            ("study", "study.json", []),
            ("sessions", "session.jsonl", []),
        ]:
            for lang in ("en", "pt-BR"):
                with tempfile.TemporaryDirectory() as tmp:
                    dest = Path(tmp) / "result"
                    cmd = [
                        sys.executable,
                        str(SKILL / "scripts/flow.py"),
                        mode,
                        str(EX / name),
                        *flags,
                        "--lang",
                        lang,
                        "--out",
                        str(dest),
                    ]
                    r = subprocess.run(cmd, text=True, capture_output=True)
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assertIn("exit 0", (dest / "checker.txt").read_text())
                    self.assertEqual(
                        json.loads((dest / "actions.json").read_text())["state"],
                        "proposed",
                    )
                    self.assertNotIn("private-id", (dest / "report.html").read_text())
