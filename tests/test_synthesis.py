"""Decision regressions on synthetic timelines and reviewed inputs."""

import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[1] / "skills" / "agent-flow-metrics"
sys.path.insert(0, str(SKILL / "scripts"))
import evidence
import events
import insights
import report
import synthesize
import timeline
import views
from common import digest, dump, json_lines, stamp, VERSION


def sample():
    rows = json_lines((SKILL / "examples/handoffs.jsonl").read_bytes())
    rows[0]["task_class"] = "alpha"
    del rows[1]["usage"]
    cut = stamp("2026-03-12T00:00:00Z")
    data = events.measure(rows, cut, "all-starts", 2, 168, 1)
    return dict(
        schema="flow.metrics/v1",
        mode="events",
        version=VERSION,
        cut=cut.isoformat(),
        data=data,
        source_sha256="1" * 64,
    )


def note(raw, path):
    return dict(
        schema="flow.review/v1",
        lang="en",
        events_sha256=digest(raw),
        panel_sha256=None,
        sources={
            "ops": dict(locator="test log, page 1", sha256=digest(path.read_bytes()))
        },
        refs=["ops"],
        sensitivity=dict(
            scope="product",
            items=1,
            cohort="delivered",
            reason="person",
            seconds=3000,
            title="What changes?",
            caption="Remove only one measured delay.",
            refs=["ops"],
        ),
        chapters=[
            dict(
                title="Existing control",
                base="Review record, page 1",
                notes=["Notice already enabled. <em>Read back</em> & verify."],
                refs=["ops"],
            )
        ],
        checks=[["Operator", "Measure time to acknowledgement."]],
    )


class Report(unittest.TestCase):
    def test_union_and_overlap_exclude_closed_requests(self):
        values = [stamp(f"2026-01-01T00:{i:02d}:00Z") for i in range(20)]

        def item(start, end, *gaps):
            return dict(
                opened=values[start],
                clock_end=values[end],
                inactive=[(values[x], values[y]) for x, y in gaps],
            )

        a = item(0, 15, (2, 12))
        b = item(3, 13, (6, 10))
        c = item(5, 8)
        q = timeline.concurrent_time([a, b, c])
        self.assertEqual(
            q,
            dict(
                request_s=28 * 60,
                wall_union_s=15 * 60,
                closed_request_s=14 * 60,
                closed_with_other_open_s=9 * 60,
            ),
        )
        self.assertEqual(timeline.concurrent_time([a])["closed_with_other_open_s"], 0)
        self.assertEqual(
            timeline.concurrent_time([a, item(15, 19)])["wall_union_s"], 19 * 60
        )

    def test_accounting_includes_closed_time(self):
        g = sample()["data"]["scopes"]["product"]["timeline"]["cohorts"]["delivered"]
        g["seconds"]["closed_between_cycles"] = 600
        with self.assertRaisesRegex(ValueError, "partition"):
            insights.partition(g, {"lang": "pt-BR"}, "Example")
        g["seconds"]["elapsed"] += 600
        ch = insights.partition(g, {"lang": "pt-BR"}, "Example")
        closed = next(p for p in ch["strip"] if p[0] == "Fechado até reabrir")
        self.assertEqual(closed[3], "10 min")
        self.assertAlmostEqual(sum(p[1] for p in ch["strip"]), 100)

    def test_failure_blind_spot_and_wait(self):
        v = sample()["data"]
        for lang, expected in [("pt-BR", "0 de 1"), ("en", "0 of 1")]:
            b = views.build("events", v, lang, "Flow", "Today")
            self.assertIn(expected, b["checks"][0][1])
            self.assertIn("alpha", report.markdown(b))
            self.assertNotIn("Test one notification", str(b))
            self.assertNotIn("Testar um aviso", str(b))
            self.assertIn(
                "closed" if lang == "en" else "fechado até reabrir",
                report.markdown(b).lower(),
            )
            self.assertIn('id="limits"', report.render(b))

    def test_notes_are_bound_and_cannot_displace_original(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "note.txt"
            p.write_text("Existing notification. One observed delay of 50 min.")
            raw = dump(sample()).encode()
            review = note(raw, p)

            def run(r=review, x=raw):
                return synthesize.synthesize(x, "Test", "en", None, r, {"ops": p})

            m, b = run()
            self.assertEqual(json.loads(raw)["data"], m["data"])
            self.assertEqual(
                b["chapters"][0]["rows"][-1], ["Total", "80", "100%", "30", "100%"]
            )
            self.assertIn("alpha", report.markdown(b))
            self.assertIn("&lt;em&gt;", report.render(b))
            self.assertNotIn(str(p), dump(m))
            for k, v in [("seconds", 3601), ("reason", "unknown"), ("items", 5)]:
                bad = copy.deepcopy(review)
                bad["sensitivity"][k] = v
                with self.assertRaises(ValueError):
                    run(bad)
            with self.assertRaisesRegex(ValueError, "Missing source"):
                run(dict(review, refs=["absent"]))
            with self.assertRaisesRegex(ValueError, "do not match"):
                run(x=raw + b" ")
            with self.assertRaisesRegex(ValueError, "do not match"):
                run(dict(review, panel_sha256="0" * 64))
            p.write_text("changed after review")
            with self.assertRaisesRegex(ValueError, "Attachment changed"):
                run()

    def test_review_cannot_hide_unreconciled_counts(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "note.txt"
            p.write_text("test")
            m = sample()
            m["data"].update(
                priority="coverage",
                missing_starts=1,
                expected_starts=2,
                source_reconciled=False,
            )
            raw = dump(m).encode()
            r = note(raw, p)
            r["title"] = "Everything is fine"
            with self.assertRaisesRegex(ValueError, "outstanding coverage"):
                synthesize.synthesize(raw, "Test", "en", None, r, {"ops": p})

    def test_real_cli_writes_checked_report_and_fresh_action(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            p = root / "source"
            p.write_text("Review")
            raw = dump(sample()).encode()
            (root / "events").write_bytes(raw)
            (root / "review").write_text(dump(note(raw, p)))
            dest = root / "out"
            cmd = [
                sys.executable,
                str(SKILL / "scripts/synthesize.py"),
                str(root / "events"),
                "--notes",
                str(root / "review"),
                "--source",
                "ops=" + str(p),
                "--product",
                "Demo",
                "--out",
                str(dest),
            ]
            draft = root / "template"
            trial = [*cmd[:3], "--draft", *cmd[5:-1], str(draft)]
            result = subprocess.run(trial, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            config = json.loads(draft.read_text())
            self.assertEqual(config["events_sha256"], digest(raw))
            with self.assertRaisesRegex(ValueError, "locator"):
                synthesize.synthesize(raw, "Test", "en", None, config, {"ops": p})
            result = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            action = json.loads((dest / "actions.json").read_text())
            self.assertEqual(action["state"], "proposed")
            self.assertEqual(
                action["source"], digest((dest / "metrics.json").read_bytes())
            )
            self.assertIn("exit 0", (dest / "checker.txt").read_text())
            self.assertIn("Notice already enabled", (dest / "report.md").read_text())
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)

    def test_independent_recheck_and_sensitivity(self):
        data = {
            "experiments": {
                "rules": {
                    "recheck": dict(
                        n=4,
                        bases=2,
                        original=[0, 4],
                        independent=[2, 1],
                        shared=2,
                        reference_only=1,
                        candidate_only=1,
                        changed=2,
                    )
                },
                "challenge": dict(
                    pairs=3,
                    tokens=dict(
                        n=3,
                        bases=3,
                        net=-1,
                        median=1,
                        higher=2,
                        excluding_one_base=dict(min=-3, max=2),
                    ),
                ),
            }
        }
        b = dict(lang="en", labels={})
        chapters = evidence.lab(b, data)
        self.assertEqual(chapters[0]["rows"][1], ["Passed independently", "2/4", "1/4"])
        self.assertEqual(sum(bool(c.get("study")) for c in chapters), 1)
        self.assertIn("sign changes", str(chapters))
        data["experiments"]["challenge"]["tokens"]["n"] = 2
        self.assertEqual(len(evidence.lab(b, data)), 1)
        self.assertEqual(evidence.lab(b, {}), [])


if __name__ == "__main__":
    unittest.main()
