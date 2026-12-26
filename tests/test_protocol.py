"""Behavioral, synthetic examples. No provider, browser or network is needed."""

from copy import deepcopy
from pathlib import Path
import json
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SKILL = Path(__file__).resolve().parents[1] / "skills" / "agent-flow-metrics"
EX = SKILL / "examples"
sys.path.insert(0, str(SKILL / "scripts"))
import actions
import events
import read_reports
import report
import sources
import studies
import views
from common import KIT, csv_rows, json_lines, loads, stamp, digest

AT = "2026-02-01T00:00:00Z"
CUT = stamp(AT)


def fixture():
    return json_lines((EX / "events.jsonl").read_bytes())


def request():
    return fixture()[0]


def attempt(i, **kw):
    return dict(id=f"work-{i}", type="attempt", item="A", status="ok", **kw)


def measure(rows):
    return events.measure(rows, CUT)["scopes"]["product"]


class Accounting(unittest.TestCase):
    def test_untimed_failure_in_population(self):
        rows = [attempt(i) for i in range(39)]
        for i, r in enumerate(rows):
            if i < 33:
                r["seconds"] = 10
            if i >= 24:
                r["status"] = "failed"
        s = measure([request(), *rows])
        self.assertEqual(s["attempts"]["attempts"], 39)
        self.assertEqual(s["attempts"]["failed"], 15)
        self.assertEqual(
            s["failed_work"]["time_s"], dict(total=15, observed=9, known_sum=90)
        )

    def test_publication_bias(self):
        rows = fixture()[:6]
        for mode in ("published-only", "unknown"):
            self.assertIsNone(
                events.measure(rows, CUT, mode, 2)["scopes"]["product"]["completion"]
            )
        self.assertIsNone(
            events.measure(rows, CUT, "all-starts", 3)["scopes"]["product"][
                "completion"
            ]
        )
        self.assertEqual(
            events.measure(rows, CUT, "all-starts", 2, starts=1)["scopes"]["product"][
                "completion"
            ]["ratio"],
            1,
        )

    def test_verified_requires_time_identity_and_independence(self):
        rows = fixture()[:6]
        self.assertEqual(measure(rows)["verified_after_window"], 1)
        for props in [
            dict(independent=False),
            dict(at="2026-01-09T00:33:59Z"),
            dict(evidence=None),
        ]:
            self.assertEqual(
                measure(rows[:-1] + [dict(rows[-1], **props)])["verified_after_window"],
                0,
            )
        with self.assertRaises(ValueError):
            measure(rows[:-1] + [dict(rows[-1], version="r2")])

    def test_reversal_and_reopen(self):
        rows = fixture()[:6]
        rows.append(dict(type="reverted", id="r", item="A", at="2026-01-10T02:00:00Z"))
        self.assertEqual(measure(rows)["verified_after_window"], 0)
        rows.append(dict(type="reopened", id="r2", item="A", at="2026-01-11T02:00:00Z"))
        s = measure(rows)
        self.assertEqual((s["reopens"], s["states"], s["items"]), (1, {"open": 1}, 1))
        self.assertEqual(s["decision_accuracy"]["n"], 0)
        rows[5]["check"] = "bad"
        self.assertEqual(measure(rows)["states"], {"open": 1})

    def test_valid_stop_without_edits(self):
        rows = [
            dict(e, id=f"e{i}-{j}", item=f"i{i}")
            for i in range(24)
            for j, e in enumerate(fixture()[6:])
        ]
        d = measure(rows)
        self.assertEqual(d["decision_accuracy"]["k"], 24)
        self.assertEqual(d["states"], {"held": 24})
        self.assertIsNone(d["median_to_delivery_s"])
        rows[-1]["edited"] = True
        self.assertEqual(measure(rows)["decision_accuracy"]["k"], 23)

    def test_holds_do_not_prove_stalls(self):
        rows = [
            request(),
            *[
                dict(
                    id=f"r{i}",
                    item="A",
                    type="review",
                    at="2026-01-03T01:00:00Z",
                    decision="changes",
                )
                for i in range(20)
            ],
        ]
        self.assertIsNone(measure(rows)["stall_signals"])
        rows.extend(attempt(i, kind="run" if i < 4 else "recovery") for i in range(6))
        d = measure(rows)
        self.assertEqual((d["restarts"], d["recoveries"]), (3, 2))
        for i, r in enumerate(rows[-3:]):
            r.update(before="A", after="A", new_evidence=i != 0, evidence=f"a{i}")
        self.assertEqual(measure(rows)["stall_signals"]["attempts"], 1)

    def test_inclusive_accounting(self):
        def priced(i, q, **kw):
            return attempt(
                i,
                seconds=q,
                cost={"kind": "paid", "usd": q},
                usage={"input": q, "output": 0},
                **kw,
            )

        rows = [
            request(),
            priced(0, 30, inclusive=True),
            priced(1, 7, parent="work-0"),
            priced(2, 23, parent="work-0"),
        ]
        a = measure(rows)["attempts"]
        self.assertEqual(
            [
                a["time_s"]["known_sum"],
                a["tokens"]["known_sum"],
                a["money"]["USD_paid"]["subtotal"],
            ],
            [30] * 3,
        )
        rows[1]["parent"] = "work-1"
        rows[2]["inclusive"] = True
        with self.assertRaises(ValueError):
            measure(rows)
        with self.assertRaises(ValueError):
            measure([request(), attempt(1, parent="absent")])

    def test_missing_first_attempt_and_served_model(self):
        rows = [
            request(),
            attempt(
                2,
                attempt=2,
                seconds=23,
                planned_model="M",
                effort="high",
                task_class="docs",
            ),
        ]
        d = events.measure(rows, CUT, "all-starts", 2)
        self.assertFalse(d["source_reconciled"])
        self.assertEqual((d["missing_attempts"], d["attempt_index_gaps"]), (1, 1))
        r = d["scopes"]["product"]
        self.assertIsNone(r["completion"])
        self.assertEqual(r["routes"][0]["model"], "unknown")
        self.assertEqual(r["attempts"]["time_s"]["known_sum"], 23)

    def test_intervals_and_approval(self):
        rows = fixture()
        rows[2]["started_at"] = rows[1]["started_at"]
        s = measure(rows)
        self.assertEqual(s["attempts"]["time_s"]["known_sum"], 37 * 60)
        self.assertEqual(s["attempts"]["active_s"], 30 * 60)
        self.assertEqual(s["median_after_approval_s"], 180)

    def test_duplicate_ids_and_unknown_input(self):
        with self.assertRaises(ValueError):
            measure([request(), request()])
        with self.assertRaises(ValueError):
            measure([request(), attempt(1, note="not allowed")])
        with self.assertRaises(ValueError):
            loads('{"n":3,"n":4}')
        with self.assertRaises(ValueError):
            stamp("2026-01-01T12:00:00")

    def test_current_scope_and_cut(self):
        rows = fixture()
        rows[6]["scope"] = "factory"
        s = events.measure(rows, stamp("2026-01-05T00:00:00Z"))
        self.assertEqual(s["excluded_after_cut"], 1)
        self.assertEqual(s["scopes"]["product"]["items"], 1)
        self.assertEqual(s["scopes"]["factory"]["attempts"]["failed"], 1)


class Decisions(unittest.TestCase):
    def setUp(self):
        self.rows = csv_rows((EX / "cases.csv").read_bytes())
        self.policy = loads((EX / "policy.json").read_bytes())

    def comparison(self):
        return studies.cases(self.rows, CUT, 168, "native", self.policy)["comparisons"][
            "assisted"
        ]

    def test_all_costs_and_human_capacity(self):
        s = self.comparison()
        self.assertEqual(s["operating_cost"], [38, 33])
        self.assertEqual((s["cash_delta"], s["net_cash"], s["cash_roi"]), (5, -5, -0.5))
        self.assertEqual(
            (s["quality_pairs"], s["timed_good_pairs"], s["alternative_only"]),
            (2, 1, 1),
        )
        self.assertEqual((s["human_minutes_saved"], s["mean_minutes_saved"]), (-3, 12))
        self.assertFalse(s["causal_effect_established"])

    def test_cash_requires_complete_actuals(self):
        for v in ("estimated", "allocated", "measured", ""):
            for r in self.rows:
                r["cost_kind"] = v
            self.assertIsNone(self.comparison()["cash_roi"])
        for r in self.rows:
            r["cost_kind"] = "paid"
        self.rows[0]["currency"] = "EUR"
        self.assertIsNone(self.comparison()["cash_delta"])
        self.rows[0]["currency"] = "USD"
        self.rows.pop()
        self.assertIsNone(self.comparison()["cash_roi"])
        self.assertEqual(self.comparison()["excluded"], 1)

    def test_evidence_overlap(self):
        self.rows[0]["cost_ref"] = "i2"
        self.assertIsNone(self.comparison()["cash_roi"])
        self.rows[0]["cost_ref"] = "i1"
        self.policy["benefit_ref"] = "i2"
        self.assertIsNone(self.comparison()["cash_roi"])
        self.policy["benefit_ref"] = self.policy["investment_ref"]
        self.assertIsNone(self.comparison()["cash_roi"])
        self.policy["all_cases"] = False
        self.assertIsNone(self.comparison()["cash_delta"])

    def test_unmeasured_followup(self):
        self.rows[0]["verifier"] = "self"
        self.assertEqual(self.comparison()["quality_pairs"], 1)
        self.rows[1]["reviewer"] = "different"
        self.assertFalse(self.comparison()["consistent_protocol"])

    def test_review_diagnosis_vs_block(self):
        rows = json_lines((EX / "reviews.jsonl").read_bytes())
        d = studies.reviews(rows)
        self.assertEqual(
            [
                d[k]["k"]
                for k in (
                    "blocked",
                    "either",
                    "extra_diagnoses",
                    "extra_correct_veto",
                    "extra_alarms",
                )
            ],
            [4, 3, 1, 1, 1],
        )
        self.assertEqual(d["unpaired"], 1)
        rows[1]["first"] = "other"
        self.assertEqual(studies.reviews(rows)["extra_correct_veto"]["k"], 0)
        self.assertEqual(studies.reviews(rows)["extra_diagnoses"]["k"], 1)

    def test_repeating_bases_does_not_buy_precision(self):
        one = [
            dict(
                case="x", base=str(i), rep=1, truth="clean", first="pass", second="pass"
            )
            for i in range(21)
        ]
        three = [dict(r, rep=k) for r in one for k in (1, 2, 3)]
        self.assertEqual(
            studies.reviews(one)["grouped"], studies.reviews(three)["grouped"]
        )
        self.assertAlmostEqual(
            studies.reviews(three)["grouped"]["controls"]["wilson95"][1], 0.15464, 4
        )

    def test_routing_tradeoff(self):
        rows = csv_rows((EX / "routes.csv").read_bytes())
        d = studies.cases(rows, CUT, 168, "M-high")
        c = d["comparisons"]["M-medium"]
        self.assertIsNone(c["cash_roi"])
        self.assertEqual(c["paired_by_kind"]["state"]["reference_only"], 1)
        self.assertEqual(c["paired_by_kind"]["docs"]["both_good"], 2)
        self.assertEqual(c["quality_pairs"], 4)
        for name, pair in [
            ("M-medium", (4, 8, 33700, 7)),
            ("M-high", (1, 7, 68500, 3)),
        ]:
            r = d["flows"][name]["summary"]
            self.assertEqual(
                (
                    r["reported_stalls"],
                    r["transitions_checked"],
                    r["tokens"]["known_sum"],
                    r["failures"]["k"],
                ),
                pair,
            )
        b = views.build("cases", d, "pt-BR", "Study", "day")
        html = report.render(b)
        self.assertIn("33.700", html)
        self.assertIn("4 de 8", html)
        self.assertIn("7 de 220", html)

    def test_progress_needs_evidence(self):
        rows = csv_rows((EX / "routes.csv").read_bytes())
        for r in rows:
            r["progress_ref"] = ""
        d = studies.cases(rows, CUT, 168, "M-high")
        v = d["flows"]["M-medium"]["summary"]
        self.assertEqual(
            (v["progress_coverage"], v["transitions_checked"], v["reported_stalls"]),
            (0, None, None),
        )

    def test_team_reversal_and_floor(self):
        rows = csv_rows((EX / "teams.csv").read_bytes())
        s = studies.association(rows)
        self.assertTrue(s["reversal"])
        self.assertAlmostEqual(s["overall"]["rho"], 0.523809524)
        self.assertIsNone(studies.association(rows[:3])["overall"]["rho"])
        for r in rows:
            r["delivery"] = "2"
        self.assertIsNone(studies.association(rows)["overall"]["rho"])
        self.assertEqual(studies.ranks([2, 2, 1]), [2.5, 2.5, 1])

    def test_ledger_order(self):
        item = actions.create({k: "test" for k in actions.FIELDS}, "sample", AT)

        def step(s, actor="human", ref="r"):
            return actions.advance(item, s, actor, ref, "verified in local study", AT)

        with self.assertRaises(ValueError):
            step("used")
        item = step("reviewed", "llm")
        with self.assertRaises(ValueError):
            step("released", "llm", "s")
        with self.assertRaises(ValueError):
            step("released")
        item = step("released", ref="r2")
        self.assertEqual(item["state"], "released")
        with self.assertRaises(ValueError):
            step("benefit_verified", ref="r3")
        item = step("used", ref="r3")
        item = step("benefit_verified", ref="r4")
        item["proposal"]["rollback"] = ""
        with self.assertRaises(ValueError):
            actions.validate(item)


class Reports(unittest.TestCase):
    def test_passive_reader(self):
        d = sources.daily(loads((EX / "daily.json").read_bytes()))
        self.assertEqual(
            (d["attempts"]["failed"], d["source_day_attempts"], d["timed"]["failed"]),
            (2, 2, 1),
        )
        with self.assertRaises(ValueError):
            read_reports.parse("<script>throw 1</script>")
        data = {"janelas": {"1w": {"medidas": {"itensNoAr": {"c": {"v": 1, "n": 2}}}}}}
        doc = (
            '<script type="application/json" id="janela-dados">'
            + json.dumps(data)
            + "</script>"
        )
        self.assertEqual(read_reports.parse(doc)["published"]["1w"]["n"], 2)
        with self.assertRaises(ValueError):
            read_reports.parse(doc + doc)

    def test_repo_inventory(self):
        d = sources.inventory(
            ["AGENTS.md", "AGENTS.md", "src/test_it.py", "src/x.py", "vendor/y.test.js"]
        )
        self.assertEqual((d["matched"], d["duplicates"], d["ignored"]), (2, 1, 1))
        self.assertIsNone(d["adoption"])

    def test_template_and_escape(self):
        b = views.build(
            "inventory", sources.inventory(["test_a.py"]), "en", "A & <em>", "test"
        )
        html = report.render(b)
        self.assertIn("A &amp; &lt;em&gt;", html)

        def immutable(s):
            return (
                s.split("<title>")[0],
                s.split("</title>")[1].split(report.START)[0],
                s.split(report.END)[1],
            )

        self.assertEqual(immutable(html), immutable((KIT / "modelo.html").read_text()))
        self.assertNotIn("Moonshot", html.split(report.START)[1].split(report.END)[0])
        b["product"] = "Moonshot"
        with self.assertRaises(ValueError):
            report.render(b)

    def test_localization(self):
        b = views.build(
            "inventory", sources.inventory(["test_x.py"]), "en", "A", "test"
        )
        copy = deepcopy(b)
        copy["title"] = "Falta comprobar el uso."
        self.assertIn('lang="es"', report.render(views.localize(b, copy, "es")))
        copy["cards"][0][1] = "8 of 10"
        with self.assertRaises(ValueError):
            views.localize(b, copy, "es")

    def test_commands(self):
        with TemporaryDirectory() as tmp:
            for cmd, filename, args in [
                (
                    "events",
                    "events.jsonl",
                    ["--selection", "all-starts", "--expected", "3"],
                ),
                ("reviews", "reviews.jsonl", []),
                ("inventory", "inventory.txt", []),
                (
                    "teams",
                    "teams.csv",
                    [
                        "--outcome",
                        "throughput",
                        "--unit",
                        "entregas por semana",
                        "--lang",
                        "pt-BR",
                    ],
                ),
                ("daily", "daily.json", []),
                (
                    "cases",
                    "cases.csv",
                    ["--baseline", "native", "--policy", str(EX / "policy.json")],
                ),
            ]:
                dest = Path(tmp) / cmd
                call = [
                    sys.executable,
                    str(SKILL / "scripts/flow.py"),
                    cmd,
                    str(EX / filename),
                    "--at",
                    AT,
                    "--out",
                    str(dest),
                    *args,
                ]
                subprocess.run(call, check=True, capture_output=True)
                self.assertIn("exit 0", (dest / "checker.txt").read_text())
                b = loads((dest / "brief.json").read_bytes())
                self.assertTrue(
                    loads((dest / "metrics.json").read_bytes())["synthetic"]
                )
                a = actions.validate(loads((dest / "actions.json").read_bytes()))
                self.assertEqual(
                    a["source"], digest((dest / "metrics.json").read_bytes())
                )
                if cmd == "teams":
                    self.assertIn("entregas por semana", a["proposal"]["measure"])
                    self.assertEqual(b["labels"]["missing"], "Sem dado")
                if cmd == "cases":
                    self.assertIn("38.00 / 33.00", (dest / "report.html").read_text())
                self.assertNotEqual(
                    subprocess.run(call, capture_output=True).returncode, 0
                )


if __name__ == "__main__":
    unittest.main()
