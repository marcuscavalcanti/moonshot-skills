"""The charts and the text view, on synthetic requests."""

import copy
from datetime import timedelta
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[1] / "skills" / "agent-flow-metrics"
sys.path.insert(0, str(SKILL / "scripts"))
import events
import panorama
import report
import views
from common import digest, stamp

CUT = stamp("2026-03-12T00:00:00Z")


def at(hours):
    return (CUT - timedelta(hours=hours)).isoformat()


def request(name, opened, delivered=None, live=None, turns=(), check=None):
    """Hours before the cutoff. Every turn lasts one hour."""
    rows = [
        dict(id=f"{name}-o", type="opened", scope="product", item=name, at=at(opened))
    ]
    for i, start in enumerate(turns):
        rows.append(
            dict(
                id=f"{name}-{i}",
                type="attempt",
                item=name,
                status="ok",
                started_at=at(start),
                at=at(start - 1),
                usage=dict(input=90, output=10),
            )
        )
    if check:
        rows.append(
            dict(
                id=f"{name}-c",
                type="attempt",
                kind="check",
                item=name,
                status="ok",
                started_at=at(check),
                at=at(check - 0.5),
                usage=dict(input=9, output=1),
            )
        )
    if delivered is not None:
        row = dict(
            id=f"{name}-p", type="published", item=name, at=at(delivered), version="r1"
        )
        if live is not None:
            row["live_at"] = at(live)
        rows.append(row)
    return rows


def crowd(n=24):
    """Half delivered in ten hours and live two hours later, half open and quiet."""
    rows = []
    for i in range(n):
        if i % 2:
            rows += request(f"i{i}", 100, 90, 88, turns=(99, 95), check=97)
        else:
            rows += request(f"i{i}", 100, turns=(99,))
    return rows


def lines(rows):
    return "".join(json.dumps(r) + "\n" for r in rows).encode()


def coverage(raw, **counts):
    counts = counts or dict(
        turns_linked=48, turns_without_branch=10, turns_on_base=2, turns_started=60
    )
    return dict(
        schema="flow.collection/v1",
        since=at(200),
        cut=CUT.isoformat(),
        events_sha256=digest(raw),
        grouping=dict(by="branch", branches=30, numbered=dict(branches=30, numbers=24)),
        merges_in_window=dict(total=12, linked=9),
        items=dict(total=24, open=12, published=12),
        counts=counts,
    )


def build(rows, lang="en", collection=None):
    d = events.measure(rows, CUT, "all-starts")
    d["collection"] = collection
    return d, views.build("events", d, lang, "Flow", "Today")


def titled(b, part):
    return next(c for c in b["chapters"] if part in c["title"])


class Numbers(unittest.TestCase):
    def test_delivery_counts_the_unfinished_and_the_old_enough(self):
        rows = request("a", 100, 90) + request("b", 100) + request("c", 10, 5)
        rows += request("d", 100, 20)
        got = events.measure(rows, CUT)["scopes"]["product"]["delivered_within"]
        self.assertEqual(
            [(r["hours"], r["k"], r["n"]) for r in got],
            [(24, 1, 3), (72, 1, 3), (168, 0, 0)],
        )

    def test_quiet_needs_an_ended_turn(self):
        rows = request("a", 100, turns=(99,)) + request("b", 40, turns=(30,))
        rows += request("c", 5, turns=(3,)) + request("d", 100)
        got = events.measure(rows, CUT)["scopes"]["product"]["idle"]
        self.assertEqual([got[k] for k in ("open", "over_24h", "over_72h")], [4, 2, 1])
        self.assertEqual(got["known"], 3)
        rows += request("e", 5, turns=(3,))
        rows[-1].update(status="unfinished")
        rows[-1].pop("at")
        # Three days sharp is not "over" three days, and no turn is not an open turn.
        rows += request("f", 90, turns=(73,))
        ch = titled(build(rows)[1], "quiet")
        self.assertEqual(
            [(r[0], r[1]) for r in ch["bars"]],
            [("Under 24 h", 1), ("24 h to under 72 h", 1), ("72 h or more", 2)],
        )
        self.assertRegex(ch["notes"][0], r"or without turns · 2\.")

    def test_live_follows_the_merge(self):
        rows = request("a", 100, 90, 87) + request("b", 100, 80)
        got = events.measure(rows, CUT)["scopes"]["product"]["live"]
        self.assertEqual((got["k"], got["n"]), (1, 2))
        self.assertEqual((got["total_s"], got["before_s"]), (3 * 3600, 10 * 3600))
        with self.assertRaises(ValueError):
            events.measure(request("a", 100, 90, 91), CUT)
        got = events.measure(request("a", 100, 90), CUT)["scopes"]["product"]["live"]
        self.assertEqual((got["k"], got["total_s"], got["before_s"]), (0, None, None))

    def test_permission_checks_are_not_attempts(self):
        got = events.measure(crowd(2), CUT)["scopes"]["product"]
        self.assertEqual(got["attempts"]["attempts"], 3)
        self.assertEqual(got["checks"]["attempts"], 1)
        self.assertEqual(got["checks"]["tokens"]["known_sum"], 10)
        self.assertEqual(got["attempts"]["tokens"]["known_sum"], 300)

    def test_attempt_controls_leave_permission_checks_out(self):
        rows = request("a", 100, 90, turns=(99,), check=97)
        d = events.measure(rows, CUT, "all-starts", 1, starts=1)
        self.assertTrue(d["source_reconciled"])
        d = events.measure(rows, CUT, "all-starts", 2, starts=1)
        self.assertEqual(d["missing_attempts"], 1)

    def test_only_permission_checks_or_measured_zeros(self):
        rows = request("a", 100, check=97)
        bars = titled(build(rows)[1], "permission")["bars"]
        self.assertEqual([r[1] for r in bars], [100, 100, 100])
        # Rounding once pushed this whole past its own scale.
        rows[1]["at"] = (
            stamp(rows[1]["started_at"]) + timedelta(milliseconds=101)
        ).isoformat()
        self.assertTrue(report.render(build(rows)[1]))
        rows = request("a", 100, turns=(99,), check=97)
        rows[1]["usage"] = dict(input=0, output=0)
        self.assertEqual(len(titled(build(rows)[1], "permission")["bars"]), 3)
        # An attempt that recorded nothing leaves the total unknown.
        del rows[1]["usage"]
        self.assertEqual(len(titled(build(rows)[1], "permission")["bars"]), 2)

    def test_missing_tokens_are_not_zero(self):
        rows = request("a", 100, 90, turns=(99,)) + request("b", 100, turns=(99,))
        rows += [dict(id="b-d", type="discarded", item="b", at=at(50))]
        del rows[1]["usage"]
        for lang in ("en", "pt-BR"):
            d, b = build(rows, lang)
            got = d["scopes"]["product"]["tokens_by_end"]
            self.assertEqual(
                (got["delivered"]["tokens"], got["open"]["tokens"]), (None, 0)
            )
            ch = next(c for c in b["chapters"] if "tokens" in c["title"])
            said = " ".join(ch["notes"])
            self.assertRegex(
                said, r"(Attempts with|Tentativas com)[^.]* · 1 (of|de) 2\."
            )
            self.assertNotRegex(said, r"\b0 (of|de) 100")

    def test_supplied_duration_counts(self):
        rows = request("a", 30, turns=(29,))
        del rows[1]["started_at"]
        rows[1]["seconds"] = 3600
        card = build(rows)[1]["cards"][3]
        self.assertEqual(card[:2], ["Attempts with duration", "1 of 1"])

    def test_tokens_follow_the_request_to_its_end(self):
        rows = request("a", 100, 90, turns=(99, 95)) + request("b", 100, turns=(99,))
        rows += request("c", 100, turns=(99,))
        rows += [dict(id="c-d", type="discarded", item="c", at=at(50))]
        rows += request("d", 100, 90, turns=(99,))
        rows += [
            dict(id="d-r", type="verify", item="d", at=at(40), version="r1")
            | dict(check="bad", decision="revert", evidence="e")
        ]
        d, b = build(rows)
        got = d["scopes"]["product"]["tokens_by_end"]
        self.assertEqual(
            {k: (g["items"], g["tokens"]) for k, g in got.items()},
            dict(delivered=(1, 200), undone=(1, 100), stopped=(1, 100), open=(1, 100)),
        )
        ch = titled(b, "tokens go")
        self.assertAlmostEqual(sum(p[1] for p in ch["strip"]), 100)
        # The delivery failed a check. Nobody recorded that it was undone.
        self.assertIn("Reverted or failed a later check", [p[0] for p in ch["strip"]])
        said = " ".join(ch["notes"])
        self.assertIn("Requests that ended · 3.", said)
        self.assertIn("Attempts with recorded tokens · 4 of 4.", said)
        self.assertIn("200 of 400.", said)
        self.assertIn("not outcome", said)
        self.assertIn("A single request holds 200 of the 500 tokens", said)

    def test_no_ended_request_is_not_full_yield(self):
        _, b = build(crowd())
        said = " ".join(titled(b, "tokens go")["notes"])
        self.assertIn("No request is recorded as ended without delivery", said)
        self.assertNotIn("100%", said)

    def test_gaps_add_up_to_the_unexplained_time(self):
        cohorts = events.measure(crowd(), CUT)["scopes"]["product"]["timeline"][
            "cohorts"
        ]
        for name in ("delivered", "open"):
            g = cohorts[name]
            self.assertTrue(g["gaps"])
            self.assertAlmostEqual(
                sum(x["seconds"] for x in g["gaps"]), g["seconds"]["unknown"]
            )

    def test_gap_starts_at_the_last_event_of_its_instant(self):
        rows = request("a", 10, 3, turns=(10,))
        rows[-1:-1] = [
            dict(id="r", type="review", item="a", at=at(8), decision="accept"),
            dict(id="k", type="approved", item="a", at=at(8)),
        ]
        d, b = build(rows)
        group = d["scopes"]["product"]["timeline"]["cohorts"]["delivered"]
        pairs = [(g["after"], g["before"], g["seconds"]) for g in group["gaps"]]
        self.assertEqual(
            pairs, [("approved", "published", 18000), ("turn", "review", 3600)]
        )
        self.assertIn("From approval to delivery", str(titled(b, "where does")["bars"]))

    def test_stopped_requests_have_their_gaps(self):
        rows = request("a", 40, turns=(30,))
        rows.append(dict(id="h", type="held", item="a", at=at(20)))
        for lang, name in (
            ("en", "Other outcomes · where"),
            ("pt-BR", "Outros desfechos · onde"),
        ):
            _, b = build(rows, lang)
            self.assertEqual(sum(r[1] for r in titled(b, name)["bars"]), 19 * 3600)
            self.assertNotIn("held", str(titled(b, name)))


class Coverage(unittest.TestCase):
    def read(self, c, raw, cut=CUT):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "events.jsonl"
            path.write_bytes(raw)
            if c is not None:
                path.with_name("coverage.json").write_text(json.dumps(c))
            rows = [json.loads(x) for x in raw.splitlines()]
            scopes = events.measure(rows, cut)["scopes"]
            return panorama.collection(path, raw, cut, scopes)

    def test_only_the_coverage_of_these_events(self):
        raw = lines(crowd())
        self.assertIsNone(self.read(None, raw))
        self.assertTrue(self.read(coverage(raw), raw)["matches"])
        other = coverage(raw + b"\n")
        short = coverage(raw, turns_linked=48, turns_started=60)
        broken = dict(coverage(raw), counts=dict(turns_started="60"))
        merges = dict(coverage(raw), merges_in_window=dict(total=20, linked=22))
        waits = coverage(raw)
        waits["counts"].update(waits_read=1, waits_used=2)
        odd = dict(coverage(raw), cut="9999-12-31T23:59:59-03:00")
        bare = coverage(raw)
        bare["counts"].update(open_without_own_commits=13)
        more = coverage(raw)
        more["items"].update(open=20)
        files = (other, short, broken, merges, waits, odd, bare, more)
        for bad in (*files, [], dict(schema="other")):
            with self.subTest(bad=str(bad)[:60]):
                self.assertEqual(self.read(bad, raw), dict(matches=False))

    def test_coverage_of_a_later_cutoff(self):
        raw = lines(crowd())
        for hours, fits in ((1, False), (0, True), (-1, True)):
            cut = CUT - timedelta(hours=hours)
            self.assertEqual(self.read(coverage(raw), raw, cut)["matches"], fits)

    def test_thin_coverage_and_branches_without_commits_are_said(self):
        raw = lines(crowd())
        for linked, bare, thin in ((30, 0, False), (29, 4, True)):
            c = coverage(raw)
            c["counts"].update(turns_linked=linked, turns_on_base=50 - linked)
            c["counts"].update(open_without_own_commits=bare)
            _, b = build(crowd(), "en", self.read(c, raw))
            said = " ".join(b["chapters"][0]["notes"])
            self.assertEqual("Most turns could not be tied" in said, thin)
            self.assertEqual("outside the base · 4 of 12." in said, bool(bare))
            self.assertEqual("a branch of its own" in said, thin)
            # Turns left out for another reason say nothing about branches.
            c["counts"].update(turns_after_delivery=50 - linked, turns_on_base=0)
            _, b = build(crowd(), "en", self.read(c, raw))
            said = " ".join(b["chapters"][0]["notes"])
            self.assertEqual("Most turns could not be tied" in said, thin)
            self.assertNotIn("a branch of its own", said)

    def test_collected_events_say_that_the_collector_is_experimental(self):
        raw = lines(crowd())
        for lang in ("en", "pt-BR"):
            _, b = build(crowd(), lang, self.read(coverage(raw), raw))
            self.assertIn("experimental", " ".join(b["chapters"][0]["notes"]))
            _, b = build(crowd(), lang)
            self.assertNotIn("experimental", json.dumps(b["chapters"]))

    def test_ignored_coverage_is_said(self):
        _, b = build(crowd(), "en", dict(matches=False))
        self.assertTrue(any("coverage.json" in x for x in b["limits"]))
        self.assertFalse([c for c in b["chapters"] if "entered" in c["title"]])

    def test_every_turn_has_one_place_and_branches_are_named(self):
        raw = lines(crowd())
        _, b = build(crowd(), "en", self.read(coverage(raw), raw))
        ch = b["chapters"][0]
        self.assertEqual(sum(r[1] for r in ch["bars"]), 60)
        said = " ".join(ch["notes"])
        self.assertIn("9 of 12.", said)
        self.assertIn("Each branch counts as one request", said)
        self.assertIn("overcounted", said)


class Wording(unittest.TestCase):
    def test_small_bases_get_no_percentage(self):
        t, f = (lambda a, _: a), str
        self.assertEqual(panorama.portion(7, 19, t, f), "7 of 19")
        self.assertIn("%", panorama.portion(7, 20, t, lambda x, *_: f"{x:.0f}"))
        self.assertIn("<1%", panorama.portion(1, 1000, t, lambda x, *_: f"{x:.0f}"))
        self.assertIn(">99%", panorama.portion(999, 1000, t, lambda x, *_: f"{x:.0f}"))
        self.assertIn(">99%", panorama.portion(199, 200, t, lambda x, *_: f"{x:.0f}"))
        _, b = build(crowd(6))
        for name in ("how soon", "quiet"):
            self.assertNotIn("%", str(titled(b, name)))

    def test_small_parts_do_not_vanish(self):
        rows = request("a", 200, turns=(200,))
        rows[1]["at"] = at(200 - 1 / 3600)
        part = titled(build(rows)[1], "time split")["strip"][0]
        self.assertEqual(part[2:4], ["<0.1%", "1 s"])
        rest = titled(build(rows, "pt-BR")[1], "divide")["strip"]
        self.assertEqual([p[2] for p in rest], ["<0,1%", ">99,9%"])

    def test_no_queue_no_abandoned(self):
        for lang in ("en", "pt-BR"):
            _, b = build(crowd(), lang)
            text = report.markdown(b).lower()
            fresh = str([c for c in b["chapters"] if c.get("bars")]).lower()
            self.assertNotRegex(fresh, r"\bqueue|\bfila")
            self.assertNotRegex(text, r"\bis abandoned|foi abandonad")
            # Approval followed by silence is not a queue either.
            rows = request("a", 10, turns=(10,))
            rows[1]["at"] = at(0.1)
            rows.append(dict(id="k", type="approved", item="a", at=at(0.1)))
            d, b = build(rows, lang)
            self.assertEqual(d["provisional"], "queue")
            text = report.markdown(b).lower()
            self.assertNotRegex(text, r"(check the|inspecionar a) (queue|fila)")

    def test_checks_are_not_called_approvals(self):
        for lang in ("en", "pt-BR"):
            ch = next(
                c
                for c in build(crowd(), lang)[1]["chapters"]
                if "permiss" in c["title"]
            )
            self.assertNotRegex(ch["base"], "approving|aprovando")

    def test_waits_without_times_are_not_denied(self):
        rows = request("a", 10, 2, turns=(10,))
        del rows[1]["started_at"]
        rows.append(
            dict(id="w", type="wait", item="a", evidence="s-1", reason="capacity")
            | dict(started_at=at(8), at=at(3))
        )
        for lang, none, some in (
            ("en", "Nobody recorded waits", "without complete times"),
            ("pt-BR", "Ninguém registrou esperas", "sem horários completos"),
        ):
            said = report.markdown(build(rows, lang)[1])
            self.assertNotIn(none, said)
            self.assertIn(some, said)

    def test_one_reason_names_its_requests(self):
        rows = request("a", 4, 0, turns=(4,)) + request("b", 4, 0, turns=(4,))
        rows.append(
            dict(id="w", type="wait", item="a", evidence="s-1", reason="capacity")
            | dict(started_at=at(3), at=at(2))
        )
        strip = titled(build(rows)[1], "time split")["strip"]
        self.assertIn(["Capacity", "60 min · 1 request"], [[p[0], p[3]] for p in strip])

    def test_zero_wait_without_wait_events_is_no_data(self):
        _, b = build(crowd())
        said = report.markdown(b)
        self.assertNotRegex(said, r"Documented wait[^\n]*· 0\b")
        self.assertIn("Nobody recorded waits", said)

    def test_waits_of_one_group_say_nothing_about_another(self):
        rows = crowd(4)
        for i, (start, end, reason) in enumerate(
            ((98, 95.5, "paused"), (94, 93, "next_step"))
        ):
            rows.append(
                dict(id=f"w{i}", type="wait", item="i1", evidence="s-1", reason=reason)
                | dict(started_at=at(start), at=at(end))
            )
        for lang, none, label in (
            ("en", "Nobody recorded waits", "Paused on purpose"),
            ("pt-BR", "Ninguém registrou esperas", "Pausa decidida"),
        ):
            d, b = build(rows, lang)
            groups = d["scopes"]["product"]["timeline"]["cohorts"]
            self.assertEqual(groups["delivered"]["with_waits"], 1)
            self.assertEqual(groups["open"]["with_waits"], 0)
            split = [c for c in b["chapters"] if c.get("partition_for")]
            done, still = split
            self.assertEqual(done["bars"][0][0], label)
            # A permission check runs for half an hour of that wait.
            self.assertRegex(done["bars"][0][2], r"^2 h · 1 ")
            self.assertRegex(done["notes"][0], r"\b1 (of|de) 2\b")
            self.assertNotIn("notes", still)
            table = next(c for c in b["chapters"] if len(c.get("columns", [])) == 3)
            wait = next(r for r in table["rows"] if r[0] in ("Wait", "Espera"))
            self.assertIsNotNone(wait[1])
            self.assertIsNone(wait[2])
            self.assertIn(label.lower(), " ".join(b["details"][0]))
            self.assertNotIn(none, report.markdown(b))

    def test_finding_names_the_scope_when_there_are_two(self):
        rows = crowd(4)
        more = [
            dict(r, item="f" + r["item"], id="f" + r["id"])
            | (dict(scope="factory") if "scope" in r else {})
            for r in crowd(4)
        ]
        d, b = build(rows + more)
        self.assertIsNotNone(d["provisional"])
        self.assertRegex(b["details"][0][0], r"Product · .*Process · ")
        rows = request("a", 10, 9, turns=(10,)) + request("b", 10, 9, turns=(10,))
        rows[3]["scope"] = "factory"
        rows.append(dict(id="b-r", type="reverted", item="b", at=at(8)))
        d, b = build(rows)
        self.assertEqual(d["provisional"], "quality")
        self.assertRegex(b["details"][0][0], r"reverted \(Process\)$")

    def test_headline_is_about_the_group_that_raised_it(self):
        rows = request("a", 8, 0, turns=(8,)) + request("b", 12, turns=(12,))
        rows[1]["at"] = at(7)
        rows[-1]["at"] = at(6)
        rows[0]["scope"] = "factory"
        for name, start, end, reason in (("a", 7, 2, "capacity"), ("b", 6, 0, "ci")):
            rows.append(
                dict(id="w" + name, type="wait", item=name, evidence="s-1")
                | dict(reason=reason, started_at=at(start), at=at(end))
            )
        d = events.measure(rows, CUT, "all-starts", 2, starts=2)
        self.assertEqual(d["priority"], "wait")
        b = views.build("events", d, "en", "Flow", "Today")
        # The open one has more hours waiting, but as many at work.
        self.assertEqual(b["situation"], "Process · Delivered · 1 request")
        self.assertIn("Largest reason · capacity 300 min", b["cards"][2][2])
        self.assertTrue(b["details"][0][0].startswith("Process"))


class Page(unittest.TestCase):
    def test_both_languages_pass_the_design_check(self):
        raw = lines(crowd())
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home / "events.jsonl").write_bytes(raw)
            (home / "coverage.json").write_text(json.dumps(coverage(raw)))
            flow = str(SKILL / "scripts/flow.py")
            for lang in ("en", "pt-BR"):
                out = home / lang
                p = subprocess.run(
                    [sys.executable, flow, "events", str(home / "events.jsonl")]
                    + ["--at", CUT.isoformat(), "--lang", lang, "--out", str(out)],
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(p.returncode, 0, p.stderr)
                page = (out / "report.html").read_text()
                self.assertEqual(page.count('class="faixa"'), 4)
                self.assertGreaterEqual(page.count('class="barras"'), 5)
                # The finding, then the charts, then every other record.
                self.assertLess(page.index('id="item-0"'), page.index('class="barras"'))
                self.assertLess(page.index('class="barras"'), page.index('id="item-1"'))
                for extra in ([], ["--ascii"]):
                    q = subprocess.run(
                        [sys.executable, flow, "show", str(out), *extra],
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(q.returncode, 0, q.stderr)
                    self.assertLessEqual(len(q.stdout.encode()), 8000)
                    self.assertIn(str(out.resolve() / "report.html"), q.stdout)
                    self.assertNotIn("\x1b", q.stdout)
                    if extra:
                        self.assertNotRegex(q.stdout, "[█▓▒░]")
                    for block in re.findall(r"```text\n(.*?)```", q.stdout, re.S):
                        for line in block.splitlines():
                            self.assertLessEqual(len(line), 80, line)
            q = subprocess.run(
                [sys.executable, flow, "show", str(home)],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(q.returncode, 0)
            self.assertIn("Choose a report folder", q.stderr)

    def test_strip_fills_the_line_and_keeps_order(self):
        parts = [
            ["A", 100 / 3, "33%", "1 h", "azul"],
            ["B", 100 / 3, "33%", "1 h", "grafite"],
            ["C", 100 / 3, "33%", "1 h", "resto"],
        ]
        first = report.figure(dict(strip=parts), False)[0]
        self.assertEqual(first, "█" * 20 + "▓" * 20 + "░" * 20)

    def test_long_reports_say_what_was_left_out(self):
        _, b = build(crowd())
        whole = report.terminal(b, "report.html")
        short = report.terminal(b, "report.html", limit=len(whole.encode()) - 200)
        count = [
            int(re.search(r"only in the HTML report · (\d+)", x)[1])
            for x in (whole, short)
        ]
        # The records after the finding are never printed here, and that is said too.
        self.assertEqual(count[0], len(b["details"]) - 1)
        self.assertGreater(count[1], count[0])
        self.assertLess(len(short.encode()), len(whole.encode()))

    def test_a_section_keeps_its_chart_and_its_table(self):
        _, b = build(crowd(2))
        extra = dict(title="Both", base="b", strip=[["A", 100, "100%", "1 h", "azul"]])
        extra.update(columns=["Part", "Adjusted"], rows=[["A", "7 min"]])
        b["chapters"].insert(0, extra)
        for text in (report.terminal(b, "report.html"), report.markdown(b)):
            self.assertIn("█" * 60, text)
            self.assertIn("7 min", text)

    def test_long_names_stay_apart(self):
        long = "UPSTREAM_ACCOUNT_CONFIGURATION_ERROR_"
        bars = [[long + str(i), 1, "1"] for i in range(2)]
        for args in ((True,), (False, 200)):
            first, second = report.figure(dict(bars=bars), *args)
            self.assertNotEqual(first, second)
        bars = [["X" * 78 + str(i), 1, "1"] for i in range(2)]
        first, second = report.figure(dict(bars=bars), True)
        self.assertNotEqual(first, second)
        self.assertLessEqual(len(first), 80)

    def test_names_that_differ_in_the_middle_stay_whole(self):
        names = [
            f"INTEGRATION_SERVICE_UPSTREAM_VALIDATION_{k}_TIMEOUT"
            for k in ("READ", "WRITE")
        ]
        drawn = report.figure(dict(bars=[[n, 1, "1"] for n in names]), True)
        self.assertTrue(all(n in line for n, line in zip(names, drawn)), drawn)

    def test_text_view_drops_control_characters(self):
        _, b = build(crowd(2))
        b["title"] = "Quiet\x1b[2J title"
        self.assertNotIn("\x1b", report.terminal(b, "report.html"))

    def test_metrics_from_the_previous_version_still_render(self):
        d, _ = build(crowd())
        old = copy.deepcopy(d)
        for k in ("provisional", "wait_events", "collection"):
            old.pop(k, None)
        for v in old["scopes"].values():
            for k in ("delivered_within", "idle", "live", "checks", "tokens_by_end"):
                v.pop(k)
            v["attempts"].pop("unfinished", None)
            for g in v["timeline"]["cohorts"].values():
                for k in ("gaps", "with_waits", "wait_requests"):
                    g.pop(k, None)
                for k in ("paused", "next_step"):
                    g["seconds"].pop(k)
        for lang in ("en", "pt-BR"):
            b = views.build("events", old, lang, "Flow", "Today")
            # An older file cannot tell a missing wait from a wait of zero, nor
            # say that nobody recorded one.
            self.assertNotRegex(
                report.markdown(b),
                "Nobody recorded|no wait events|Ninguém registrou|não traz eventos",
            )
            self.assertNotRegex(
                report.markdown(b), r"(Documented wait|Espera registrada)[^\n]*· 0\b"
            )
            self.assertTrue(report.render(b))
            self.assertTrue(report.terminal(b, "report.html"))


if __name__ == "__main__":
    unittest.main()
