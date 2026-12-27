"""Synthetic sessions against a real temporary Git history."""

from collections import Counter
import itertools
from pathlib import Path
import json
import os
import shlex
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SKILL = Path(__file__).resolve().parents[1] / "skills" / "agent-flow-metrics"
sys.path.insert(0, str(SKILL / "scripts"))
import collector
import events
import sources
from common import json_lines, stamp

DAY = "2026-01-10T"
SINCE, CUT = stamp(DAY + "00:00:00Z"), stamp("2026-01-20T00:00:00Z")


def at(clock):
    return DAY + clock + ":00Z"


class Workspace(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.repo = self.root / "secret-project"
        self.repo.mkdir()
        # Without a Git record of its own, a folder keeps the branch the log names.
        self.gone = self.repo / "removed"
        self.logs = 0
        self.git("init", "-q", "-b", "main")
        self.commit("start", "2026-01-01T00:00:00Z")

    def git(self, *args, when=at("00:00")):
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        env.update({f"GIT_{w}_{k}": "x@example.test" for w in ("AUTHOR", "COMMITTER")
                    for k in ("NAME", "EMAIL")})  # fmt: skip
        env.update(GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when)
        p = subprocess.run(
            ["git", "-C", str(self.repo), *args], env=env, capture_output=True
        )
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout.decode().strip()

    def commit(self, text, when):
        self.git("commit", "-q", "--allow-empty", "-m", text, when=when)
        return self.git("rev-parse", "HEAD")

    def branch(self, name, when, start="main"):
        self.git("switch", "-q", "-c", name, start)
        sha = self.commit("work on " + name, when)
        self.git("switch", "-q", "main")
        return sha

    def merge(self, name, when):
        self.git("merge", "-q", "--no-ff", "-m", "Weekly batch", name, when=when)
        return self.git("rev-parse", "HEAD")

    def exists(self, name):
        """Agents work on real branches. One without commits sits on the base."""
        if isinstance(name, str) and name not in ("", "HEAD"):
            ref = "refs/heads/" + name
            if not self.git("for-each-ref", "--format=%(refname)", ref):
                self.git(
                    "branch", name, self.git("rev-list", "--max-parents=0", "HEAD")
                )

    def save(self, folder, rows, suffix=".jsonl"):
        self.logs += 1
        path = self.root / folder / f"s{self.logs:03}{suffix}"
        path.parent.mkdir(parents=True, exist_ok=True)
        text = "".join(r if isinstance(r, str) else json.dumps(r) + "\n" for r in rows)
        path.write_text(text, encoding="utf-8")
        return path

    def edit(self, path, change):
        """Rewrite a saved log through a function of its records."""
        rows = [json.loads(x) for x in path.read_text().splitlines()]
        rows = change(rows) or rows
        path.write_text("".join(json.dumps(r) + "\n" for r in rows))

    def codex(self, branch, *turns, cwd=None, commit=None, end="task_complete"):
        """Each turn is (id, start, end, cumulative new, cached and output tokens)."""

        self.exists(branch)

        def row(clock, kind, **payload):
            return dict(timestamp=at(clock), type=kind, payload=payload)

        place = dict(branch=branch, commit_hash=commit)
        meta = dict(cwd=str(cwd or self.gone), source="exec", git=place)
        meta.update(id=f"session-{self.logs}", timestamp=at(turns[0][1]))
        rows = [row(turns[0][1], "session_meta", **meta)]
        before = (0, 0, 0)
        for name, start, stop, *total in turns:
            rows.append(row(start, "event_msg", type="task_started", turn_id=name))
            context = dict(turn_id=name, model="gpt-1", effort="high")
            context["sandbox_policy"] = {"type": "read-only"}
            rows.append(row(start, "turn_context", **context))
            usage = {
                key: dict(
                    input_tokens=v[0] + v[1],
                    cached_input_tokens=v[1],
                    output_tokens=v[2],
                )
                for key, v in (
                    ("total_token_usage", total),
                    ("last_token_usage", [a - b for a, b in zip(total, before)]),
                )
            }
            before = total
            rows.append(row(start, "token_usage_record", turn_id=name, model="gpt-1"))
            rows += [row(start, "event_msg", type="token_count", info=usage)] * 2
            if stop:
                rows.append(row(stop, "event_msg", type=end, turn_id=name))
        return self.save("codex/sessions/2026/01/10", rows)

    def said(self, clock, text, branch="feat/a", **extra):
        message = dict(role="user", content=text)
        return self.record("user", clock, message, branch, **extra)

    def answer(self, clock, name, output=5, branch="feat/a", tool=None, **extra):
        usage = dict(
            input_tokens=10,
            cache_creation_input_tokens=90,
            cache_read_input_tokens=1000,
            output_tokens=output,
        )
        content = [dict(type="tool_use", id=tool, name="Edit")] if tool else []
        message = dict(id=name, model="claude-1", usage=usage, content=content)
        return self.record("assistant", clock, message, branch, uuid=name, **extra)

    def record(self, kind, clock, message, branch, **extra):
        self.exists(branch)
        return dict(
            type=kind,
            timestamp=at(clock),
            cwd=str(self.gone),
            gitBranch=branch,
            message=message,
            **extra,
        )

    def collect(self, prs=None, since=SINCE, base=None, cut=CUT, **options):
        if prs is not None:
            path = self.root / "prs.json"
            path.write_text(json.dumps(prs), encoding="utf-8")
            prs = path
        homes = self.root / "codex", self.root / "claude"
        rows, key, coverage = collector.collect(
            self.repo, since, cut, *homes, prs=prs, base=base, **options
        )
        self.rows, self.key, self.coverage = rows, key, coverage
        self.counts = c = Counter(coverage["counts"])
        self.names = {v["name"]: k for k, v in key["items"].items()}
        self.states = {v["name"]: v["state"] for v in key["items"].values()}
        # Every turn that started in the window has exactly one destination.
        left = ("on_base", "without_branch", "on_several_branches", "after_delivery")
        left += ("in_several_repositories", "with_invalid_times", "without_identity")
        left += ("on_excluded_branches",)
        placed = sum(n for k, n in c.items() if k.startswith("turns_of_items_"))
        placed += sum(c["turns_" + k] for k in ("linked", *left))
        self.assertEqual(c["turns_started"], placed)
        if not rows:
            return None
        # Every collection must satisfy the published event contract.
        self.report = events.measure(rows, cut)
        states = self.report["scopes"]["product"]["states"]
        self.assertEqual(states, dict(Counter(self.states.values())))
        return self.report["scopes"]["product"]

    def command(self, *extra, out=None):
        out = out or self.root / "out"
        command = [sys.executable, str(SKILL / "scripts" / "flow.py"), "collect"]
        command += [str(self.repo), "--out", str(out), "--since", at("00:00")]
        command += ["--codex", str(self.root / "codex")]
        command += ["--claude", str(self.root / "claude"), *extra]
        return subprocess.run(command, capture_output=True, text=True)

    def kinds(self, branch):
        return [r["type"] for r in self.rows if r["item"] == self.names[branch]]


class Codex(Workspace):
    def test_merge_title_is_irrelevant(self):
        self.branch("feat/a", at("02:00"))
        merged = self.merge("feat/a", at("05:00"))
        self.codex("feat/a", ("t1", "01:00", "02:00", 100, 900, 10),
                   ("t2", "03:00", "03:30", 150, 1900, 30))  # fmt: skip
        result = self.collect()
        self.assertEqual(self.states, {"feat/a": "published"})
        self.assertEqual(self.rows[-1]["version"], merged)
        self.assertEqual(result["median_to_delivery_s"], 4 * 3600)
        self.assertEqual(result["attempts"]["active_s"], 5400)
        # Cumulative totals become exclusive turns. Cache reads stay out.
        self.assertEqual(result["attempts"]["tokens"]["known_sum"], 180)
        self.assertEqual(result["routes"][0]["model"], "gpt-1")
        self.assertEqual(result["routes"][0]["task_class"], "feature")
        self.assertEqual(self.coverage["merges_in_window"], dict(total=1, linked=1))

    def test_no_delivery_without_own_landed_work(self):
        self.branch("feat/a", at("02:00"))
        self.branch("feat/b", at("04:00"), start="feat/a")
        self.git("branch", "feat/empty", "main")
        self.merge("feat/a", at("05:00"))
        for i, name in enumerate(("feat/a", "feat/b", "feat/empty")):
            self.codex(name, (f"t{i}", "03:00" if i else "01:00", "03:30", 1, 0, 1))
        self.collect()
        self.assertEqual(
            self.states,
            {"feat/a": "published", "feat/b": "open", "feat/empty": "open"},
        )
        self.assertEqual(self.counts["open_without_own_commits"], 1)

    def test_shared_commits_need_an_owner(self):
        self.branch("feat/a", at("02:00"))
        self.git("branch", "feat/b", "feat/a")
        self.merge("feat/a", at("04:00"))
        for i, name in enumerate(("feat/a", "feat/b")):
            self.codex(name, (f"t{i}", "01:00", "01:30", 1, 0, 1))
        # Both names point at one commit. The local record says where it was made.
        # The other branch is neither delivered nor open. Nothing proves either.
        self.collect()
        self.assertEqual(self.states, {"feat/a": "published"})
        self.assertEqual(self.counts["items_without_proof_of_outcome"], 1)
        # Deleting the delivered branch hands its delivery to nobody.
        self.git("branch", "-D", "feat/a")
        self.assertIsNone(self.collect())
        self.assertEqual(self.counts["items_without_proof_of_outcome"], 2)

    def test_stacked_on_a_deleted_branch(self):
        self.branch("feat/a", at("02:00"))
        self.branch("feat/b", at("03:00"), start="feat/a")
        self.git("merge", "-q", "--no-ff", "--no-edit", "feat/a", when=at("04:00"))
        self.git("branch", "-D", "feat/a")
        self.codex("feat/b", ("t1", "01:00", "03:00", 1, 0, 1))
        self.collect()
        self.assertEqual(self.states, {"feat/b": "open"})

    def test_same_name_elsewhere_is_another_branch(self):
        local = self.branch("feat/a", at("02:00"))
        other = self.branch("other", at("02:30"))
        self.git("update-ref", "refs/remotes/partner/feat/a", other)
        self.merge("other", at("03:00"))
        self.codex("feat/a", ("t1", "01:00", "02:00", 1, 0, 1), commit=local)
        clone = self.root / "clone"
        self.git("clone", "-q", "--local", str(self.repo), str(clone))
        self.codex("feat/a", ("t2", "01:00", "02:00", 1, 0, 1), cwd=clone)
        self.collect()
        self.assertEqual(self.states, {"feat/a": "open"})
        self.assertEqual(self.counts["turns_linked"], 1)
        self.assertEqual(self.counts["sessions_other_clone"], 1)
        # A pushed copy counts only while it shares the local history.
        self.git("branch", "-D", "other")
        self.git("update-ref", "refs/remotes/origin/feat/a", other)
        self.collect()
        self.assertEqual(self.states, {})
        self.assertEqual(self.counts["items_without_proof_of_outcome"], 1)

    def test_delivery_on_an_unrelated_remote_is_not_ours(self):
        self.branch("other", at("02:00"))
        self.merge("other", at("03:00"))
        self.git("update-ref", "refs/remotes/partner/feat/a", "other")
        self.git("branch", "-D", "other")
        self.codex("feat/a", ("t1", "01:00", "02:00", 1, 0, 1))
        self.collect()
        self.assertEqual(self.states, {"feat/a": "open"})
        # Nor is a merge that names a branch of another remote or of a fork.
        for i, (title, expected) in enumerate(
            (
                ("Merge remote-tracking branch 'partner/feat/a'", "open"),
                ("Merge pull request #1 from stranger/feat/a", "open"),
                ("Merge pull request #1 from owner/feat/a", "published"),
            )
        ):
            self.git("remote", "add", "origin", "https://example.test/owner/repo")
            self.branch(f"x{i}", at(f"04:{i}0"))
            self.git(
                "merge", "-q", "--no-ff", "-m", title, f"x{i}", when=at(f"05:{i}0")
            )
            self.collect()
            self.assertEqual(self.states, {"feat/a": expected}, title)
            self.git("remote", "remove", "origin")

    def test_work_stacked_on_top_is_not_a_rival(self):
        self.branch("feat/a", at("02:00"))
        self.branch("feat/b", at("03:00"), start="feat/a")
        self.git("merge", "-q", "--no-ff", "-m", "Release", "feat/a", when=at("04:00"))
        for i, name in enumerate(("feat/a", "feat/b")):
            self.codex(name, (f"t{i}", "01:00", "01:30", 1, 0, 1))
        self.collect()
        self.assertEqual(self.states, {"feat/a": "published", "feat/b": "open"})

    def test_rebase_without_own_commits_claims_nothing(self):
        self.git("switch", "-q", "-c", "feat/b")
        self.git("switch", "-q", "main")
        self.branch("feat/a", at("02:00"))
        self.git("rebase", "-q", "feat/a", "feat/b", when=at("02:30"))
        self.git("switch", "-q", "main")
        self.merge("feat/a", at("03:00"))
        for i, name in enumerate(("feat/a", "feat/b")):
            self.codex(name, (f"t{i}", "01:00", "01:30", 1, 0, 1))
        self.collect()
        self.assertEqual(self.states, {"feat/a": "published"})

    def test_fast_forward_lands_when_the_base_moves(self):
        self.branch("fix/a", at("02:00"))
        self.git("switch", "-q", "fix/a")
        last = self.commit("more", at("02:30"))
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--ff-only", "fix/a", when=at("06:00"))
        self.codex("fix/a", ("t1", "01:00", "02:30", 1, 0, 1))
        result = self.collect()
        self.assertEqual(result["median_to_delivery_s"], 5 * 3600)
        self.assertEqual(self.rows[-1]["version"], last)
        # Without that record nobody knows when it happened.
        (self.repo / ".git/logs/refs/heads/main").unlink()
        self.assertIsNone(self.collect())
        self.assertEqual(self.counts["items_without_proof_of_outcome"], 1)

    def test_base_taken_into_a_branch_keeps_earlier_deliveries(self):
        self.branch("feat/a", at("02:00"))
        self.branch("feat/b", at("02:30"))
        first = self.merge("feat/a", at("03:00"))
        self.git("switch", "-q", "feat/b")
        self.git("merge", "-q", "-m", "Catch up", "main", when=at("05:00"))
        joined = self.git("rev-parse", "HEAD")
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--ff-only", "feat/b", when=at("06:00"))
        for i, name in enumerate(("feat/a", "feat/b")):
            self.codex(name, (f"t{i}", "01:00", "02:30", 1, 0, 1))
        self.collect()
        ends = {(r["at"][11:16], r["version"]) for r in self.rows if "version" in r}
        self.assertEqual(ends, {("03:00", first), ("06:00", joined)})
        self.assertEqual(self.coverage["merges_in_window"], dict(total=2, linked=2))

    def test_base_moved_back_loses_what_it_had(self):
        self.branch("feat/a", at("02:00"))
        self.branch("feat/b", at("02:30"))
        self.merge("feat/a", at("03:00"))
        self.git("reset", "-q", "--hard", "HEAD~1", when=at("03:30"))
        self.merge("feat/b", at("04:00"))
        for i, name in enumerate(("feat/a", "feat/b")):
            self.codex(name, (f"t{i}", "01:00", "02:30", 1, 0, 1))
        self.collect()
        self.assertEqual(self.states, {"feat/a": "open", "feat/b": "published"})
        again = self.merge("feat/a", at("07:00"))
        self.collect()
        self.assertEqual(set(self.states.values()), {"published"})
        ends = {r["version"]: r["at"][11:16] for r in self.rows if "version" in r}
        self.assertEqual(ends[again], "07:00")
        self.assertEqual(sorted(ends.values()), ["04:00", "07:00"])

    def test_base_that_returns_to_a_commit_counts_the_return(self):
        self.branch("feat/a", at("02:00"))
        self.git("merge", "-q", "--ff-only", "feat/a", when=at("03:00"))
        self.git("reset", "-q", "--hard", "HEAD~1", when=at("03:30"))
        self.git("merge", "-q", "--ff-only", "feat/a", when=at("08:00"))
        self.codex("feat/a", ("t1", "01:00", "02:30", 1, 0, 1))
        self.collect()
        self.assertEqual(self.rows[-1]["at"][11:16], "08:00")

    def test_base_moved_back_keeps_the_date_of_what_stayed(self):
        self.branch("feat/a", at("02:00"))
        self.branch("feat/b", at("02:30"), start="feat/a")
        self.git("merge", "-q", "--ff-only", "feat/b", when=at("03:00"))
        self.git("reset", "-q", "--hard", "HEAD~1", when=at("05:00"))
        self.codex("feat/a", ("t1", "01:00", "02:30", 1, 0, 1))
        self.collect()
        self.assertEqual(self.rows[-1]["at"][11:16], "03:00")

    def test_small_clock_differences_keep_the_order_of_the_base(self):
        self.branch("fix/a", at("02:00"))
        first = self.merge("fix/a", at("06:01"))
        self.git("switch", "-q", "fix/a")
        self.commit("second", at("05:00"))
        self.git("switch", "-q", "main")
        self.merge("fix/a", at("06:00"))
        self.codex("fix/a", ("t1", "01:00", "02:00", 1, 0, 1))
        self.collect()
        self.assertEqual(self.states, {"fix/a": "published"})
        self.assertNotEqual(self.rows[-1]["version"], first)
        self.assertEqual(self.rows[-1]["version"], self.git("rev-parse", "main"))
        self.assertEqual(self.rows[-1]["at"], stamp(at("06:01")).isoformat())

    def test_branches_of_one_item(self):
        rule = r"(\d{3})"
        for name, when in (("ab-101-x", "02:00"), ("ab-101-y", "05:00")):
            self.branch(name, at(when))
        self.codex("ab-101-x", ("t1", "01:00", "02:00", 1, 0, 1))
        self.codex("ab-101-y", ("t2", "01:30", "02:30", 1, 0, 1))
        self.codex("other", ("t3", "01:00", "02:00", 1, 0, 1))
        self.merge("ab-101-x", at("03:00"))
        self.collect()
        self.assertEqual(self.coverage["grouping"]["by"], "branch")
        shape = dict(branches=2, numbers=1)
        self.assertEqual(self.coverage["grouping"]["numbered"], shape)
        self.assertIn("--item", " ".join(collector.warnings(self.coverage)))
        # The first delivery is the item's. Later work on a sibling reopens it.
        self.collect(item=rule)
        self.assertEqual(self.states, {"101": "published", "other": "open"})
        self.codex("ab-101-y", ("t4", "04:00", "05:00", 1, 0, 1))
        self.collect(item=rule)
        self.assertEqual(self.states, {"101": "open", "other": "open"})
        self.merge("ab-101-y", at("06:00"))
        result = self.collect(item=rule)
        self.assertEqual(self.states, {"101": "published", "other": "open"})
        self.assertEqual((result["reopens"], self.counts["turns_linked"]), (1, 4))
        # A turn that touched two branches of one item still belongs to it.
        one, two = (self.answer(f"01:{n}0", f"r{n}", branch=b)
                    for n, b in ((1, "ab-101-x"), (2, "ab-101-y")))  # fmt: skip
        self.save("claude/projects/p", [one, two])
        self.collect(item=rule)
        self.assertEqual(self.counts["turns_linked"], 5)
        self.collect()
        self.assertEqual(self.counts["turns_on_several_branches"], 1)
        with self.assertRaises(ValueError):
            self.collect(item="(")

    def test_excluded_branches_are_not_requests(self):
        for i, name in enumerate(("ab-101", "bundle101", "bundle7")):
            self.codex(name, (f"t{i}", "01:00", "02:00", 1, 0, 1))
        self.collect(item=r"\d{3}")
        self.assertEqual(set(self.states), {"101", "bundle7"})
        self.assertEqual(self.key["items"][self.names["101"]]["turns"], 2)
        # A name the item rule misses is still a request, so a rule has to leave it out.
        self.collect(item=r"\d{3}", exclude="^bundle")
        self.assertEqual(set(self.states), {"101"})
        self.assertEqual(self.key["items"][self.names["101"]]["turns"], 1)
        self.assertEqual(self.counts["turns_on_excluded_branches"], 2)
        # A turn on both sides cannot be split, so the request gets none of it.
        rows = [self.said("03:00", "go", branch="ab-101")]
        rows.append(self.answer("04:00", "m", branch="bundle7"))
        self.save("claude/projects/p", rows)
        self.collect(item=r"\d{3}", exclude="^bundle")
        self.assertEqual(self.key["items"][self.names["101"]]["turns"], 1)
        self.assertEqual(self.counts["turns_on_excluded_branches"], 3)
        with self.assertRaisesRegex(ValueError, "--exclude"):
            self.collect(exclude="(")

    def test_wait_needs_the_exact_name_of_one_request(self):
        for i, name in enumerate(("ab-101", "bundle101", "issue-7", "7")):
            self.codex(name, (f"t{i}", "01:00", "02:00", 1, 0, 1))
        names = ("bundle101", "typo101", "ab-101", "101")
        rows = [self.wait("02:00", "03:00", name) for name in names]
        self.collect(item=r"\d{3}", exclude="^bundle", waits=self.save(".", rows))
        keys = ("used", "without_request", "fitting_several_requests")
        self.assertEqual([self.counts["waits_" + k] for k in keys], [2, 2, 0])
        # One request is called 7 and another has a branch called 7.
        path = self.save(".", [self.wait("02:00", "03:00", "7")])
        homes = self.root / "codex", self.root / "claude"
        rule = dict(item=r"issue-(\d)", waits=path)
        _, _, found = collector.collect(self.repo, SINCE, CUT, *homes, **rule)
        counts = Counter(found["counts"])
        self.assertEqual([counts["waits_" + k] for k in keys], [0, 0, 1])
        self.assertIn("1 fit more than one", " ".join(collector.warnings(found)))
        # A request that was left out is not in the key and owns no name.
        self.git("branch", "-D", "7")
        self.collect(item=r"issue-(\d)", waits=path)
        self.assertEqual(self.key["items"][self.names["7"]]["branches"], ["issue-7"])
        self.assertEqual([self.counts["waits_" + k] for k in keys], [1, 0, 0])
        # Nor does one whose records break the event contract.
        odd = self.answer("01:10", "m", branch="7")
        odd["message"]["model"] = "claude-\uff11"
        self.save("claude/projects/p", [self.said("01:00", "go", branch="7"), odd])
        self.collect(item=r"issue-(\d)", waits=path)
        self.assertEqual([self.counts["waits_" + k] for k in keys], [1, 0, 0])

    def test_empty_optional_files_are_an_answer(self):
        self.codex("ab-101", ("t1", "01:00", "02:00", 1, 0, 1))
        self.collect(waits=self.save(".", []), live=self.save(".", ["\n"]))
        self.assertEqual(self.states, {"ab-101": "open"})
        self.assertEqual(self.coverage["releases"], 0)

    def test_new_work_on_any_branch_reopens_the_request(self):
        self.branch("a-101", at("02:00"))
        self.codex("a-101", ("t1", "01:00", "02:00", 1, 0, 1))
        self.merge("a-101", at("03:00"))
        self.branch("b-101", at("05:00"))
        rows = [self.said("04:00", "go", branch="a-101")]
        rows.append(self.answer("05:00", "m", branch="b-101"))
        self.save("claude/projects/p", rows)
        self.collect(item="101")
        self.assertEqual(self.states, {"101": "open"})
        self.assertEqual(self.counts["turns_linked"], 2)

    def test_second_delivery_after_a_revert(self):
        self.branch("feat/a", at("02:00"))
        self.codex("feat/a", ("t1", "01:00", "02:00", 1, 0, 1))
        first = self.merge("feat/a", at("03:00"))
        undo = self.commit(f"Undo\n\nThis reverts commit {first}.", at("04:00"))
        path = self.save(".", [dict(commit=undo, at=at("04:30"))])
        self.collect(live=path)
        # What was released no longer had the change.
        self.assertEqual(self.states, {"feat/a": "reverted"})
        self.assertEqual([r for r in self.rows if "live_at" in r], [])
        self.git("switch", "-q", "feat/a")
        self.commit("by hand", at("05:00"))
        self.git("switch", "-q", "main")
        second = self.merge("feat/a", at("06:00"))
        path = self.save(".", [dict(commit=second, at=at("07:00"))])
        # The helper compares the events with the state in the key and the coverage.
        self.collect(live=path)
        self.assertEqual(self.states, {"feat/a": "published"})
        last = [r for r in self.rows if r["type"] == "published"][-1]
        self.assertEqual(last["version"], second)
        self.assertEqual(last["live_at"], stamp(at("07:00")).isoformat())

    def test_release_made_during_a_revert_later_undone(self):
        self.branch("feat/a", at("02:00"))
        self.codex("feat/a", ("t1", "01:00", "02:00", 1, 0, 1))
        merged = self.merge("feat/a", at("03:00"))
        undo = self.commit(f"Undo\n\nThis reverts commit {merged}.", at("04:00"))
        back = self.commit(f"Redo\n\nThis reverts commit {undo}.", at("05:00"))
        rows = [dict(commit=undo, at=at("04:10"))]
        self.assertEqual(self.collect(live=self.save(".", rows))["live"]["k"], 0)
        self.assertEqual(self.states, {"feat/a": "published"})
        rows.append(dict(commit=back, at=at("06:00")))
        live = self.collect(live=self.save(".", rows))["live"]
        self.assertEqual((live["k"], live["total_s"]), (1, 3 * 3600))

    def test_release_before_its_commit_is_not_used(self):
        self.branch("feat/a", at("02:00"))
        self.codex("feat/a", ("t1", "01:00", "02:00", 1, 0, 1))
        self.merge("feat/a", at("03:00"))
        later = self.commit("later", at("07:00"))
        path = self.save(".", [dict(commit=later, at=at("04:00"))])
        self.assertEqual(self.collect(live=path)["live"]["k"], 0)
        self.assertEqual(self.counts["releases_unusable"], 1)

    def test_usage_read_after_the_cutoff_is_not_used(self):
        path = self.codex("feat/a", ("t1", "01:00", None, 10, 0, 1))

        def later(rows):
            for r in rows[4:]:
                r["timestamp"] = at("04:00")

        self.edit(path, later)
        got = self.collect(cut=stamp(at("03:00")))["attempts"]
        self.assertEqual((got["unfinished"], got["tokens"]["observed"]), (1, 0))

    def test_finished_copies_that_disagree_have_no_usage(self):
        path = self.codex("feat/a", ("t1", "01:00", "02:00", 10, 0, 1))
        same = [json.loads(x) for x in path.read_text().splitlines()]
        self.save("codex/archived_sessions", same)
        self.assertEqual(self.collect()["attempts"]["tokens"]["known_sum"], 11)
        for r in same:
            for v in (r["payload"].get("info") or {}).values():
                v["input_tokens"] = 99
        # Not even a third copy settles which one is right.
        for _ in range(2):
            self.save("codex/archived_sessions", same)
            tokens = self.collect()["attempts"]["tokens"]
            self.assertEqual((tokens["observed"], tokens["total"]), (0, 1))

    def test_unfinished_copies_keep_the_furthest_reading(self):
        path = self.codex("feat/a", ("t1", "01:00", None, 10, 0, 1))
        short = [json.loads(x) for x in path.read_text().splitlines()]
        more = json.loads(json.dumps(short[-1]))
        more["timestamp"] = at("01:30")
        total = more["payload"]["info"]["total_token_usage"]
        total.update(input_tokens=20, output_tokens=2)
        self.save("codex/archived_sessions", [*short, more])
        tokens = self.collect()["attempts"]["tokens"]
        self.assertEqual((tokens["known_sum"], tokens["observed"]), (22, 1))

    def test_damaged_copy_does_not_charge_the_next_turn(self):
        path = self.codex("feat/a", ("t1", "01:00", "02:00", 100, 0, 10),
                          ("t2", "03:00", None, 120, 0, 12))  # fmt: skip
        rows = [json.loads(x) for x in path.read_text().splitlines()]
        reads = [i for i, r in enumerate(rows) if r["payload"].get("info")]
        start = next(i for i, r in enumerate(rows)
                     if r["payload"].get("turn_id") == "t2")  # fmt: skip
        # A turn opens with the last reading of the one before.
        rows.insert(start + 1, dict(rows[reads[1]], timestamp=at("03:00")))
        path.write_text("".join(json.dumps(r) + "\n" for r in rows))
        self.assertEqual(self.collect()["attempts"]["tokens"]["known_sum"], 132)
        broken = [r for i, r in enumerate(rows) if i not in reads[:2]]
        broken.insert(reads[0], "{damaged\n")
        self.save("codex/archived_sessions", broken)
        tokens = self.collect()["attempts"]["tokens"]
        self.assertIn(tokens["known_sum"], (110, 132))
        path.unlink()
        tokens = self.collect()["attempts"]["tokens"]
        self.assertEqual((tokens["observed"], tokens["total"]), (0, 2))

    def test_copies_with_different_starting_totals_in_any_order(self):
        path = self.codex("feat/a", ("t1", "01:00", "02:00", 100, 0, 10),
                          ("t2", "03:00", None, 400, 0, 40))  # fmt: skip
        rows = [json.loads(x) for x in path.read_text().splitlines()]
        reads = [r for r in rows if r["payload"].get("info")]
        start = next(i for i, r in enumerate(rows)
                     if r["payload"].get("turn_id") == "t2")  # fmt: skip
        again = dict(reads[1], timestamp=at("03:00"))
        whole = [*rows[: start + 1], again, *rows[start + 1 :]]
        found = set()
        for order in itertools.permutations((whole, [rows[0], rows[start], again])):
            shutil.rmtree(self.root / "codex")
            for copy in order:
                self.save("codex/sessions/2026/01/10", copy)
            found.add(self.collect()["attempts"]["tokens"]["known_sum"])
        # The second copy starts midway, so nothing settles what the turn used.
        self.assertEqual(found, {110})

    def test_copy_that_reached_further_disproves_a_smaller_count(self):
        path = self.codex("feat/a", ("t1", "01:00", "01:30", 100, 0, 10),
                          ("t2", "02:00", "02:30", 110, 0, 11))  # fmt: skip
        rows = [json.loads(x) for x in path.read_text().splitlines()]
        kinds = [r["payload"].get("type") for r in rows]
        first, last = [i for i, k in enumerate(kinds) if k == "task_complete"]
        more = json.loads(json.dumps(rows[last - 1]))
        info = more["payload"]["info"]
        info["total_token_usage"].update(input_tokens=130, output_tokens=13)
        info["last_token_usage"].update(input_tokens=20, output_tokens=2)
        self.save("codex/sessions/2026/01/10",
                  [rows[0], *rows[first + 1 : last], more, rows[last]])  # fmt: skip
        tokens = self.collect()["attempts"]["tokens"]
        self.assertEqual((tokens["observed"], tokens["known_sum"]), (1, 110))

    def test_repeated_total_alone_is_no_usage(self):
        for damaged in (False, True):
            with self.subTest(damaged):
                self.setUp()
                path = self.codex("feat/a", ("t1", "01:00", "01:30", 100, 0, 10),
                                  ("t2", "02:00", "02:30", 100, 0, 10))  # fmt: skip
                if damaged:
                    lines = path.read_text().splitlines(keepends=True)
                    end = next(i for i, x in enumerate(lines) if "task_complete" in x)
                    lines.insert(end + 1, "{damaged\n")
                    path.write_text("".join(lines))
                tokens = self.collect()["attempts"]["tokens"]
                self.assertEqual((tokens["observed"], tokens["known_sum"]), (1, 110))

    def test_confirmed_total_after_a_damaged_line(self):
        path = self.codex("feat/a", ("t1", "01:00", "02:00", 100, 0, 10),
                          ("t2", "03:00", "04:00", 120, 0, 12))  # fmt: skip
        lines = path.read_text().splitlines(keepends=True)
        reads = [i for i, x in enumerate(lines) if '"info"' in x]
        start = next(i for i, x in enumerate(lines)
                     if '"task_started"' in x and '"t2"' in x)  # fmt: skip
        lines.insert(start + 1, lines[reads[1]])
        lines.insert(reads[1] + 1, "{damaged\n")
        path.write_text("".join(lines))
        tokens = self.collect()["attempts"]["tokens"]
        self.assertEqual((tokens["observed"], tokens["known_sum"]), (1, 22))

    def test_odd_turn_name_does_not_stop_the_rest(self):
        self.codex("feat/a", ("t1", "01:00", "02:00", 1, 0, 1))
        self.codex("feat/b", ("bad\ud800", "01:00", "02:00", 1, 0, 1))
        self.collect()
        self.assertEqual(self.counts["turns_linked"], 2)

    def test_private_deployment_names_are_hidden(self):
        for name, public in (
            ("gpt-4o-12345678", False),
            ("gpt-4o-2024-08-06", True),
            ("claude-3-5-sonnet-20241022", True),
        ):
            path = self.codex("feat/a", ("t1", "01:00", "02:00", 1, 0, 1))

            def renamed(rows, name=name):
                for r in rows:
                    if "model" in r["payload"]:
                        r["payload"]["model"] = name

            self.edit(path, renamed)
            self.collect()
            self.assertEqual(name in json.dumps(self.rows), public, name)
            path.unlink()

    def test_merge_title_with_an_owner_needs_a_known_one(self):
        self.codex("feat/a", ("t1", "01:00", "02:00", 1, 0, 1))
        self.branch("other", at("02:00"))
        title = "Merge pull request #1 from stranger/feat/a"
        self.git("merge", "-q", "--no-ff", "-m", title, "other", when=at("03:00"))
        self.collect()
        self.assertEqual(self.states, {"feat/a": "open"})

    def wait(self, start, end, item="101", reason="queue", evidence="ticket 9", **x):
        return dict(
            dict(item=item, reason=reason, evidence=evidence),
            **dict(started_at=at(start), at=at(end)) | x,
        )

    def test_recorded_waits_explain_the_time_of_their_request(self):
        self.branch("ab-101", at("02:00"))
        self.codex(
            "ab-101",
            ("t1", "01:00", "02:00", 1, 0, 1),
            ("t2", "05:00", "06:00", 2, 0, 2),
        )
        self.merge("ab-101", at("08:00"))
        rows = [
            # Begins before the request and overlaps its first turn.
            self.wait("00:10", "03:00"),
            # Named by the branch. Ends at the very instant of the delivery.
            self.wait("06:00", "08:00", "ab-101", "paused", "log/line: 12"),
            self.wait("09:00", "10:00"),
            self.wait("02:00", "03:00", item="102"),
        ]
        result = self.collect(item=r"\d{3}", waits=self.save(".", rows))
        group = result["timeline"]["cohorts"]["delivered"]
        s = {k: v / 3600 for k, v in group["seconds"].items() if v}
        self.assertEqual((s["active"], s["queue"], s["paused"]), (2, 1, 2))
        self.assertEqual((s["elapsed"], s["wait"], s["unknown"]), (7, 3, 2))
        self.assertEqual(group["with_waits"], 1)
        self.assertEqual(group["wait_requests"], dict(paused=1, queue=1))
        keys = ("read", "used", "trimmed", "outside_request", "without_request")
        self.assertEqual([self.counts["waits_" + k] for k in keys], [4, 2, 1, 1, 1])
        self.assertIn("2 of 4", " ".join(collector.warnings(self.coverage)))
        # The source can be found again, but only through the private key.
        waits = [r for r in self.rows if r["type"] == "wait"]
        found = {self.key["sources"][r["evidence"]] for r in waits}
        self.assertEqual(found, {"ticket 9", "log/line: 12"})
        self.assertNotIn("ticket", json.dumps([self.rows, self.coverage]))
        self.collect(item=r"\d{3}")
        self.assertIn("waits and who", self.coverage["not_collected"][0])

    def test_wait_skips_the_time_between_delivery_and_reopening(self):
        self.branch("ab-101", at("02:00"))
        self.codex("ab-101", ("t1", "01:00", "02:00", 1, 0, 1))
        self.merge("ab-101", at("03:00"))
        self.git("switch", "-q", "ab-101")
        self.commit("second part", at("06:00"))
        self.git("switch", "-q", "main")
        self.codex("ab-101", ("t2", "05:00", "06:00", 1, 0, 1))
        self.merge("ab-101", at("09:00"))
        rows = [self.wait("02:00", "09:00", "ab-101")]
        result = self.collect(waits=self.save(".", rows))
        s = result["timeline"]["cohorts"]["delivered"]["seconds"]
        self.assertEqual(result["reopens"], 1)
        # One hour before the delivery and three after the turn that reopened it.
        self.assertEqual((s["queue"], s["work_wait_overlap"]), (4 * 3600, 3600))
        self.assertEqual((s["closed_between_cycles"], s["unknown"]), (2 * 3600, 0))
        self.assertEqual(self.counts["waits_used"], 1)

    def test_unusable_wait_stops_the_collection(self):
        self.codex("ab-101", ("t1", "01:00", "02:00", 1, 0, 1))
        good = self.wait("02:00", "03:00", "ab-101")
        self.collect(waits=self.save(".", [good]))
        self.assertEqual(self.counts["waits_used"], 1)
        for bad in (
            dict(good, evidence=" "),
            dict(good, evidence=None),
            dict(good, evidence="x" * 301),
            dict(good, reason="tired"),
            dict(good, reason=["queue"]),
            dict(good, item=101),
            dict(good, at="2026-01-10T03:00:00"),
            dict(good, at=good["started_at"]),
            dict(good, note="x"),
            {k: v for k, v in good.items() if k != "reason"},
        ):
            with self.subTest(bad=str(bad)[:80]):
                with self.assertRaisesRegex(ValueError, "Wait 2 needs"):
                    self.collect(waits=self.save(".", [good, bad]))

    def test_command_reads_waits_and_exclusions(self):
        self.codex("ab-101", ("t1", "01:00", "02:00", 1, 0, 1))
        self.codex("bundle1", ("t2", "01:00", "02:00", 1, 0, 1))
        path = self.save(".", [self.wait("02:00", "03:00", "ab-101")])
        done = self.command("--waits", str(path), "--exclude", "^bundle")
        self.assertEqual(done.returncode, 0, done.stderr)
        counts = json.loads((self.root / "out" / "coverage.json").read_text())["counts"]
        self.assertEqual(counts["waits_used"], 1)
        self.assertEqual(counts["turns_on_excluded_branches"], 1)

    def test_release_record_dates_the_live_version(self):
        self.branch("fix/a", at("02:00"))
        self.merge("fix/a", at("03:00"))
        shipped = self.commit("later work", at("04:00"))
        self.branch("fix/b", at("05:00"))
        self.merge("fix/b", at("06:00"))
        for i, name in enumerate(("fix/a", "fix/b")):
            self.codex(name, (f"t{i}", "01:00", "02:00", 1, 0, 1))
        rows = [
            dict(commit=shipped, at=at("07:00")),
            dict(commit=shipped, at=at("09:00")),
            dict(commit="f" * 40, at=at("07:00")),
        ]
        path = self.save(".", rows)
        live = self.collect(live=path)["live"]
        self.assertEqual((live["k"], live["n"], live["median_s"]), (1, 2, 4 * 3600))
        self.assertEqual(self.counts["releases_unusable"], 1)
        self.assertEqual(self.coverage["releases"], 2)
        self.assertEqual(self.collect()["live"]["k"], 0)

    def test_base_is_a_branch(self):
        self.git("tag", "main")
        self.git("switch", "-q", "-c", "fix/a", "refs/heads/main")
        self.commit("work", at("02:00"))
        self.git("switch", "-q", "main")
        self.merge("fix/a", at("03:00"))
        (self.repo / "main").mkdir()
        self.codex("fix/a", ("t1", "01:00", "02:00", 1, 0, 1))
        self.collect()
        self.assertEqual(self.states, {"fix/a": "published"})
        for i, name in enumerate(("release/stable", "stable", "main")):
            if name != "main":
                self.git("branch", name, "refs/heads/main")
            self.codex(name, (f"b{i}", "01:00", "02:00", 1, 0, 1))
        self.collect(base="release/stable")
        self.assertEqual(set(self.states), {"fix/a"})
        self.assertEqual(self.counts["items_without_proof_of_outcome"], 2)
        self.assertEqual(self.counts["turns_on_base"], 1)
        with self.assertRaises(ValueError):
            self.collect(base="absent")

    def test_later_merges_do_not_change_the_past(self):
        self.branch("feat/a", at("02:00"))
        self.merge("feat/a", at("03:00"))
        self.git("switch", "-q", "feat/a")
        self.commit("second", at("05:00"))
        self.git("switch", "-q", "main")
        self.codex("feat/a", ("t1", "01:00", "02:00", 1, 0, 1),
                   ("t2", "04:00", "05:00", 2, 0, 2))  # fmt: skip
        self.collect()
        before = self.rows, self.coverage
        self.assertEqual(self.states, {"feat/a": "open"})
        self.merge("feat/a", "2026-01-21T00:00:00Z")
        self.collect()
        self.assertEqual((self.rows, self.coverage), before)

    def test_dates_against_history(self):
        self.branch("fix/a", at("02:00"))
        self.merge("fix/a", at("06:00"))
        self.git("switch", "-q", "fix/a")
        self.commit("second", at("03:00"))
        self.git("switch", "-q", "main")
        self.merge("fix/a", at("04:00"))
        self.branch("fix/b", at("09:00"))
        self.merge("fix/b", at("08:00"))
        self.branch("fix/c", at("10:00"))
        self.merge("fix/c", at("11:00"))
        for i, name in enumerate("abc"):
            self.codex("fix/" + name, (f"t{i}", "01:00", "02:00", 1, 0, 1))
        self.collect()
        self.assertEqual(self.states, {"fix/c": "published"})
        self.assertEqual(self.counts["items_with_conflicting_dates"], 2)

    def test_turn_spanning_the_merge(self):
        self.branch("fix/a", at("02:00"))
        self.merge("fix/a", at("02:30"))
        self.codex("fix/a", ("t1", "01:00", "03:00", 1, 0, 1))
        result = self.collect()
        self.assertEqual(result["states"], {"published": 1})
        self.assertEqual(result["timeline"]["seconds"]["active"], 5400)
        self.assertEqual(result["attempts"]["time_s"]["known_sum"], 7200)

    def test_turn_without_an_end_leaves_the_clock_open(self):
        self.branch("fix/a", at("02:00"))
        self.merge("fix/a", at("03:00"))
        self.codex("fix/a", ("t1", "01:00", None, 1, 0, 1))
        result = self.collect()
        self.assertEqual(result["states"], {"published": 1})
        self.assertEqual(result["attempts"]["unfinished"], 1)
        self.assertEqual(result["timeline"]["timed"], 0)
        self.assertIsNone(result["timeline"]["seconds"]["unknown"])
        # A finished record cannot claim to be unfinished.
        self.rows[1]["at"] = at("02:00")
        with self.assertRaises(ValueError):
            events.measure(self.rows, CUT)

    def test_evidence_after_the_cutoff_is_not_used(self):
        self.branch("fix/a", at("02:00"))
        self.merge("fix/a", at("03:00"))
        self.codex("fix/a", ("t1", "01:00", "02:00", 10, 0, 1))
        self.codex("fix/a", ("t2", "04:00", "05:00", 10, 0, 1))
        self.codex("fix/a", ("t3", "04:00", "07:00", 10, 0, 1))
        self.collect(cut=stamp(at("06:00")))
        self.assertEqual(self.counts["turns_after_delivery"], 2)
        self.assertEqual(self.counts["tokens_after_delivery"], 11)

    def test_turn_spanning_delivery_and_reopening(self):
        self.branch("fix/a", at("02:00"))
        self.merge("fix/a", at("03:00"))
        self.git("switch", "-q", "fix/a")
        self.commit("more", at("05:30"))
        self.git("switch", "-q", "main")
        self.merge("fix/a", at("07:00"))
        self.codex("fix/a", ("t1", "01:00", "05:00", 1, 0, 1))
        self.codex("fix/a", ("t2", "04:00", "06:00", 1, 0, 1))
        result = self.collect()
        self.assertEqual((result["reopens"], result["states"]), (1, {"published": 1}))
        # The six hours split into 2 + 2 of work, 1 closed and 1 after the last turn.
        clock = result["timeline"]["seconds"]
        self.assertEqual(clock["elapsed"], 6 * 3600)
        self.assertEqual(clock["active"], 4 * 3600)
        self.assertEqual(clock["closed_between_cycles"], 3600)
        self.assertEqual(clock["unknown_after_work"], 3600)
        # Effort still counts every hour of both turns.
        self.assertEqual(result["attempts"]["time_s"]["known_sum"], 6 * 3600)

    def test_attempt_cannot_begin_while_closed(self):
        self.branch("fix/a", at("02:00"))
        self.merge("fix/a", at("03:00"))
        self.codex("fix/a", ("t1", "01:00", "02:00", 1, 0, 1))
        self.collect()
        work = next(r for r in self.rows if r["type"] == "attempt")
        late = dict(work, id="late", started_at=at("04:00"), at=at("06:00"))
        opened = dict(id="again", item=work["item"], type="reopened", at=at("05:00"))
        edge = dict(late, started_at=at("03:00"))
        for extra in ([late], [opened, late], [edge]):
            with self.assertRaises(ValueError):
                events.measure([*self.rows, *extra], CUT)
        # Reopened at the same instant, the whole turn belongs to the new cycle.
        again = dict(opened, at=at("03:00"))
        done = dict(self.rows[-1], id="done", at=at("06:00"))
        clock = events.measure([*self.rows, again, edge, done], CUT)
        clock = clock["scopes"]["product"]["timeline"]["seconds"]
        self.assertEqual(clock["active"], 4 * 3600)

    def test_work_after_delivery(self):
        self.branch("fix/a", at("02:00"))
        self.merge("fix/a", at("03:00"))
        self.codex("fix/a", ("t1", "01:00", "02:00", 10, 0, 1),
                   ("t2", "04:00", "05:00", 30, 0, 2))  # fmt: skip
        self.collect()
        self.assertEqual(self.kinds("fix/a"), ["opened", "attempt", "published"])
        self.assertEqual(self.counts["turns_after_delivery"], 1)
        self.assertEqual(self.counts["tokens_after_delivery"], 21)
        # A second merge turns the same work into a reopening.
        self.git("switch", "-q", "fix/a")
        self.commit("more", at("04:30"))
        self.git("switch", "-q", "main")
        self.merge("fix/a", at("06:00"))
        self.assertEqual(self.collect()["reopens"], 1)
        self.assertEqual(self.states, {"fix/a": "published"})

    def test_revert(self):
        self.branch("fix/a", at("02:00"))
        merged = self.merge("fix/a", at("03:00"))
        self.codex("fix/a", ("t1", "01:00", "02:00", 1, 0, 1))
        self.commit(f"Undo\n\nThis reverts commit {merged}.", at("04:00"))
        self.collect()
        self.assertEqual(self.states, {"fix/a": "reverted"})

    def test_revert_of_a_merge_undoes_the_side_it_names(self):
        for name in "ab":
            self.git("switch", "-q", "-c", "fix/" + name, "main~0")
            (self.repo / name).write_text(name)
            self.git("add", name)
            self.commit("work " + name, at("01:20"))
            self.git("switch", "-q", "main")
        self.merge("fix/a", at("02:00"))
        self.git("switch", "-q", "fix/b")
        self.git("merge", "-q", "--no-edit", "main", when=at("03:00"))
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--ff-only", "fix/b", when=at("03:10"))
        self.git("revert", "--no-edit", "-m", "1", "HEAD", when=at("04:00"))
        self.assertEqual([(self.repo / n).exists() for n in "ab"], [False, True])
        for name in "ab":
            turn = "t" + name, "01:00", "01:30", 1, 0, 1
            self.codex("fix/" + name, turn)
        self.collect()
        self.assertEqual(self.states, {"fix/a": "reverted", "fix/b": "published"})

    def test_revert_of_a_later_delivery_without_agent_work(self):
        self.branch("fix/a", at("02:00"))
        self.merge("fix/a", at("03:00"))
        self.git("switch", "-q", "fix/a")
        self.commit("by hand", at("04:00"))
        self.git("switch", "-q", "main")
        second = self.merge("fix/a", at("05:00"))
        self.codex("fix/a", ("t1", "01:00", "02:00", 1, 0, 1))
        self.commit(f"Undo\n\nThis reverts commit {second}.", at("06:00"))
        self.collect()
        self.assertEqual(self.states, {"fix/a": "reverted"})
        self.assertEqual(self.counts["merges_without_new_work"], 1)

    def test_revert_of_a_revert_and_of_an_older_delivery(self):
        landed = {}
        for name in ("b", "a"):
            self.git("switch", "-q", "-c", "fix/" + name, "main")
            (self.repo / name).write_text("x")
            self.git("add", name)
            self.commit("add", at("02:00"))
            self.git("switch", "-q", "main")
            landed[name] = self.merge("fix/" + name, at("03:00"))
            self.codex("fix/" + name, (name, "01:00", "02:00", 1, 0, 1))
            if name == "a":
                self.git("revert", "--no-edit", "-m", "1", "HEAD", when=at("04:00"))
                self.git("revert", "--no-edit", "HEAD", when=at("05:00"))
        self.git("switch", "-q", "fix/b")
        self.commit("second", at("06:00"))
        self.git("switch", "-q", "main")
        self.codex("fix/b", ("c", "05:30", "06:00", 1, 0, 1))
        self.merge("fix/b", at("07:00"))
        self.commit("Undo\n\nThis reverts commit " + landed["b"] + ".", at("08:00"))
        self.collect()
        self.assertEqual(self.states, {"fix/a": "published", "fix/b": "published"})
        self.assertEqual(self.counts["deliveries_restored"], 1)
        self.assertEqual(self.counts["reverts_of_older_deliveries"], 1)

    def test_exclusions_reconcile(self):
        sha = self.branch("feat/a", at("02:00"))
        self.codex("feat/a", ("t1", "01:00", "02:00", 1, 0, 1))
        self.codex("main", ("t2", "01:00", "02:00", 1, 0, 1))
        self.codex(None, ("t3", "01:00", "02:00", 1, 0, 1))
        self.codex("feat/a", ("t4", "03:00", None, 1, 0, 1))
        self.codex("feat/a", ("t5", "05:00", "06:00", 1, 0, 1), end="turn_aborted")
        gone, other = self.root / "gone", self.root / "other"
        self.codex("feat/a", ("t6", "03:00", "04:00", 1, 0, 1), cwd=gone)
        self.codex("feat/a", ("t7", "03:00", "04:00", 1, 0, 1), cwd=gone, commit=sha)
        other.mkdir()
        self.codex("feat/a", ("t8", "03:00", "04:00", 1, 0, 1), cwd=other)
        result = self.collect()
        c = self.counts
        # A clone can share every commit, so a deleted folder stays outside.
        self.assertEqual((c["turns_started"], c["turns_linked"]), (5, 3))
        self.assertEqual(c["outside_folder_gone"], 2)
        self.assertEqual(c["sessions_other_repository"], 1)
        self.assertEqual(result["attempts"]["cancelled"], 1)
        self.assertEqual(result["attempts"]["unfinished"], 1)
        # The collector never vouches for its own completeness.
        self.assertNotIn("selection", self.coverage)
        self.assertNotIn("expected_attempts", self.coverage)

    def test_unknown_folder_counts_its_turns(self):
        self.codex("feat/a", ("t0", "01:00", "02:00", 1, 0, 1))
        self.codex("feat/a", ("t1", "01:00", "02:00", 1, 0, 1),
                   ("t2", "03:00", "04:00", 2, 0, 2), cwd=self.root / "gone")  # fmt: skip
        self.collect()
        self.assertEqual(self.counts["turns_linked"], 1)
        self.assertEqual(self.counts["outside_folder_gone"], 2)

    def test_item_older_than_the_window(self):
        self.branch("feat/old", at("02:00"))
        self.branch("feat/new", at("08:00"))
        self.codex("feat/old", ("t1", "01:00", "02:00", 1, 0, 1),
                   ("t2", "09:00", "10:00", 2, 0, 2))  # fmt: skip
        self.codex("feat/new", ("t3", "07:00", "08:00", 1, 0, 1))
        self.collect(since=stamp(at("06:00")))
        self.assertEqual(list(self.states), ["feat/new"])
        self.assertEqual(self.counts["items_started_before_window"], 1)
        self.assertEqual(self.counts["turns_of_items_started_before_window"], 1)

    def test_lookback_uses_event_times(self):
        since = stamp(at("06:00"))
        self.codex("fix/a", ("t1", "07:00", "08:00", 1, 0, 1))
        old = self.codex("fix/a", ("t2", "01:00", "02:00", 1, 0, 1))
        for age in (0, 60, 3600 * 24 * 10):
            os.utime(old, (since.timestamp() - age,) * 2)
            self.collect(since=since)
            self.assertEqual(self.counts["items_started_before_window"], 1)

        def long_ago(rows):
            for r in rows:
                r["timestamp"] = r["timestamp"].replace("2026-01-10", "2025-12-01")

        self.edit(old, long_ago)
        self.collect(since=since)
        self.assertEqual(self.states, {"fix/a": "open"})

    def test_complete_copy_wins(self):
        path = self.codex("fix/a", ("t1", "01:00", "02:00", 7, 0, 1))
        whole = path.read_text()
        for folder in ("sessions/2026/01/10", "archived_sessions"):
            with self.subTest(folder):
                self.save("codex/" + folder, [whole])
                self.edit(path, lambda rows: rows[:-1])
                result = self.collect()["attempts"]
                self.assertEqual((result["attempts"], result["unfinished"]), (1, 0))
                self.assertEqual(result["tokens"]["known_sum"], 8)

    def test_session_headers(self):
        first = self.codex("fix/a", ("t1", "01:00", "02:00", 10, 0, 1))
        second = self.codex("fix/b", ("t2", "03:00", "04:00", 10, 0, 1))
        # Two sessions in one file stay two sessions.
        first.write_text(first.read_text() + second.read_text())
        second.unlink()
        result = self.collect()
        self.assertEqual(set(self.states), {"fix/a", "fix/b"})
        self.assertEqual(result["attempts"]["tokens"]["known_sum"], 22)

    def test_forked_session_keeps_its_own_branch(self):
        """A fork copies the parent's header and turns under new timestamps."""
        path = self.codex("fix/b", ("old", "05:00", "05:00", 10, 0, 1),
                          ("own", "05:10", "06:00", 30, 0, 2))  # fmt: skip

        def fork(rows):
            parent = json.loads(json.dumps(rows[0]))
            parent["payload"].update(id="parent", git=dict(branch="fix/a"))
            rows[0]["payload"]["forked_from_id"] = "parent"
            for r in rows:
                if r["payload"].get("type") == "task_started":
                    copied = r["payload"]["turn_id"] == "old"
                    clock = at("01:00" if copied else "05:10")
                    r["payload"]["started_at"] = int(stamp(clock).timestamp())
            rows.insert(1, parent)

        self.edit(path, fork)
        result = self.collect()
        self.assertEqual(self.states, {"fix/b": "open"})
        self.assertEqual(self.counts["turns_copied"], 1)
        self.assertEqual(result["attempts"]["tokens"]["known_sum"], 21)

    def test_counter_restarts_and_contradictions(self):
        def usage(row, total, last):
            for key, v in (("total_token_usage", total), ("last_token_usage", last)):
                row["payload"]["info"][key].update(
                    input_tokens=v[0], output_tokens=v[1]
                )

        def restart(rows):
            usage(rows[10], (20, 2), (20, 2))
            usage(rows[11], (150, 15), (130, 13))

        def rewound(rows):
            usage(rows[10], (20, 2), (5, 1))

        def impossible(rows):
            usage(rows[4], (10, 1), (17, 5))

        def baseline(rows):
            early = json.loads(json.dumps(rows[4]))
            usage(early, (2, 0), (2, 0))
            for r in rows[4:6]:
                usage(r, (10, 1), (8, 1))
            rows.insert(1, early)

        def mixed(rows):
            other = json.loads(json.dumps(rows[2]))
            other["payload"]["effort"] = "low"
            rows.insert(3, other)

        two = ("t1", "01:00", "02:00", 100, 0, 10), ("t2", "03:00", "04:00", 150, 0, 15)
        one = (("t1", "01:00", "02:00", 10, 0, 1),)
        for change, turns, expected in (
            (restart, two, 275),
            (rewound, two, 110),
            (impossible, one, None),
            (baseline, one, 9),
            (mixed, one, 11),
        ):
            with self.subTest(change.__name__):
                path = self.codex("fix/a", *turns)
                self.edit(path, change)
                result = self.collect()["attempts"]
                self.assertEqual(result["tokens"]["known_sum"], expected)
                self.assertEqual(self.counts["turns_mixed_route"], change is mixed)
                path.unlink()

    def test_odd_records_cost_only_themselves(self):
        self.codex("fix/good", ("t1", "01:00", "02:00", 1, 0, 1))
        self.codex("fix/bad", ("t2", "03:00", "02:00", 1, 0, 1))
        self.codex(["fix/list"], ("t3", "01:00", "02:00", 1, 0, 1))
        path = self.codex("fix/anonymous", ("t4", "01:00", "02:00", 1, 0, 1))
        self.edit(path, lambda rows: rows[1]["payload"].pop("turn_id") and None)
        path = self.codex("fix/headless", ("t5", "01:00", "02:00", 1, 0, 1))
        self.edit(path, lambda rows: rows[1:])
        (path.parent / "missing.jsonl").symlink_to(path.parent / "absent")
        self.collect()
        self.assertEqual(self.states, {"fix/good": "open"})
        c = self.counts
        self.assertEqual((c["turns_with_invalid_times"], c["files_unread"]), (1, 1))
        self.assertEqual(
            (c["turns_without_branch"], c["turns_without_identity"]), (1, 1)
        )
        self.assertEqual(c["unreadable_lines"], 1)

    def test_unread_usage_never_charges_the_next_turn(self):
        def silent(rows):
            return [r for r in rows if r["payload"].get("type") != "token_count"
                    or r["timestamp"] != at("03:00")]  # fmt: skip

        def contradicted(rows):
            rows[10]["payload"]["info"]["last_token_usage"]["input_tokens"] = 40

        turns = [("t1", "01:00", "02:00", 10, 0, 1), ("t2", "03:00", "04:00", 20, 0, 2),
                 ("t3", "05:00", "06:00", 30, 0, 3)]  # fmt: skip
        for change, expected in (
            (silent, (11, 1)),
            (contradicted, (22, 2)),
        ):
            with self.subTest(change.__name__):
                path = self.codex("fix/a", *turns)
                self.edit(path, change)
                tokens = self.collect()["attempts"]["tokens"]
                found = tokens["known_sum"], tokens["observed"]
                self.assertEqual((found, tokens["total"]), (expected, 3))
                path.unlink()

    def test_anonymous_turns_and_unrelated_neighbours(self):
        path = self.codex("fix/a", ("t1", "01:00", "02:00", 1, 0, 1),
                          ("t2", "03:00", "04:00", 2, 0, 2))  # fmt: skip
        self.edit(path, lambda rows: rows[7]["payload"].pop("turn_id") and None)
        self.collect()
        self.assertEqual(self.counts["turns_started"], 2)
        self.assertEqual(self.counts["turns_without_identity"], 1)
        self.collect(cut=stamp(at("02:30")))
        self.assertEqual(self.counts["turns_without_identity"], 0)
        # Another project's session at the top of a file hides nothing below it.
        (self.root / "other").mkdir()
        other = self.codex(
            "fix/x", ("t9", "01:00", "02:00", 1, 0, 1), cwd=self.root / "other"
        )
        path.write_text(other.read_text() + path.read_text())
        self.collect()
        self.assertEqual(self.states, {"fix/a": "open"})

    def test_hostile_values_cost_only_their_record(self):
        self.codex("fix/good", ("t1", "01:00", "02:00", 1, 0, 1))
        path = self.codex("fix/a", ("t2", "01:00", "02:00", 1, 0, 1))

        def hostile(rows):
            rows[3]["payload"]["model"] = "\ud800"
            rows.insert(1, dict(rows[1], timestamp="0001-01-01T00:00:00+14:00"))

        self.edit(path, hostile)
        self.git("branch", "odd\u2028name")
        prs = [dict(headRefName="fix/good", state="OPEN", createdAt=None),
               dict(headRefName="fix/good", state="MERGED", createdAt=at("01:00"),
                    mergedAt=at("02:00"), mergeCommit=dict(oid=["odd"])),
               dict(headRefName="fix/a", state="OPEN", createdAt=at("01:00"))]  # fmt: skip
        self.collect(prs)
        self.assertEqual(self.states, {"fix/a": "open"})
        self.assertEqual(self.counts["pull_requests_unreadable"], 1)
        self.assertEqual(self.counts["pull_requests_unverified"], 1)
        self.assertEqual(self.counts["turns_linked"], 1)

    def test_damaged_input(self):
        path = self.codex("feat/a", ("t1", "01:00", "02:00", 1, 0, 1))
        with path.open("a", encoding="utf-8") as f:
            f.write('{"type": "event_msg", "payl')
        bad = dict(input_tokens=-5, cached_input_tokens=0, output_tokens=1)
        info = dict(total_token_usage=bad, last_token_usage=bad)
        rows = [json.loads(x) for x in path.read_text().splitlines()[:-1]]
        rows[4]["payload"]["info"] = info
        self.save("codex/sessions/2026/01/10", rows)
        result = self.collect()
        self.assertEqual(self.counts["unreadable_lines"], 1)
        # The other copy of the turn still has a valid reading.
        self.assertEqual(result["attempts"]["tokens"]["known_sum"], 2)
        path.unlink()
        result = self.collect()
        self.assertEqual(result["attempts"]["attempts"], 1)
        self.assertIsNone(result["attempts"]["tokens"]["known_sum"])

    @unittest.skipUnless(shutil.which("zstd"), "zstd command not installed")
    def test_compressed_session(self):
        path = self.codex("feat/a", ("t1", "01:00", "02:00", 7, 0, 1))
        subprocess.run(["zstd", "-q", "--rm", str(path)], check=True)
        self.assertEqual(self.collect()["attempts"]["tokens"]["known_sum"], 8)
        packed = path.with_name(path.name + ".zst")
        packed.with_name("cut.jsonl.zst").write_bytes(packed.read_bytes()[:60])
        self.collect()
        self.assertEqual(self.counts["files_unread"], 1)


class Claude(Workspace):
    def test_unanswered_prompt_is_not_earlier_work(self):
        self.save("claude/projects/p", [self.said("01:00", "hello")])
        self.codex("feat/a", ("t1", "04:00", "05:00", 1, 0, 1))
        self.collect(since=stamp(at("03:00")))
        self.assertEqual(self.states, {"feat/a": "open"})

    def test_tool_result_on_another_branch(self):
        back = [dict(type="tool_result", tool_use_id="x")]
        rows = [self.said("01:00", "go"), self.answer("01:10", "m", tool="x")]
        rows += [self.said("01:20", back, branch="feat/b"), self.answer("01:30", "n")]
        self.save("claude/projects/p", rows)
        self.collect()
        self.assertEqual(self.counts["turns_on_several_branches"], 1)

    def test_tool_result_without_a_folder(self):
        back = self.said("01:20", [dict(type="tool_result", tool_use_id="x")])
        del back["cwd"]
        rows = [self.said("01:00", "go"), self.answer("01:10", "m", tool="x"), back]
        path = self.save("claude/projects/p", [*rows, self.answer("01:30", "n")])
        self.collect()
        self.assertEqual(self.states, {"feat/a": "open"})
        # The branch it names still counts.
        path.unlink()
        self.exists("feat/b")
        back["gitBranch"] = "feat/b"
        self.save("claude/projects/p", [*rows, self.answer("01:30", "n")])
        self.collect()
        self.assertEqual(self.counts["turns_on_several_branches"], 1)

    def test_fragment_does_not_take_the_messages_of_the_whole(self):
        for first, second in (("b", "a"), ("a", "b")):
            whole = [self.said("01:00", "go"), self.answer("01:10", first)]
            whole += [self.answer("01:20", second, output=1)]
            whole += [self.answer("01:21", second, output=51)]
            part = [whole[0], whole[2]]
            paths = [self.save("claude/projects/p", rows) for rows in (whole, part)]
            tokens = self.collect()["attempts"]["tokens"]
            self.assertEqual((tokens["known_sum"], tokens["total"]), (256, 1))
            for path in paths:
                path.unlink()

    def test_damaged_copy_does_not_take_the_messages_of_the_whole(self):
        whole = [self.said("01:00", "go"), self.answer("01:10", "a")]
        whole.append(self.answer("01:20", "z", output=25))
        self.save("claude/projects/p", whole)
        self.save("claude/projects/p", [whole[0], whole[2], "{bad\n", "{bad\n"])
        tokens = self.collect()["attempts"]["tokens"]
        self.assertEqual((tokens["known_sum"], tokens["total"]), (230, 1))

    def test_damaged_copy_that_lost_a_prompt_does_not_join_two_turns(self):
        rows = [self.said("01:00", "go"), self.answer("01:10", "m1")]
        rows += [self.said("01:20", "go"), self.answer("01:30", "m2", tool="x")]
        for copies in ([rows], [rows, [*rows[:2], "{damaged\n", rows[3]]]):
            for order in itertools.permutations(copies):
                paths = [self.save("claude/projects/p", c) for c in order]
                tokens = self.collect()["attempts"]["tokens"]
                self.assertEqual((tokens["total"], tokens["known_sum"]), (2, 210))
                first = min(self.rows[1:], key=lambda r: r["started_at"])
                self.assertEqual((first["status"], first["at"]),
                                 ("ok", stamp(at("01:10")).isoformat()))  # fmt: skip
                for p in paths:
                    p.unlink()

    def test_only_a_damaged_copy_goes_further(self):
        rows = [self.said("01:00", "go"), self.answer("01:10", "m1")]
        for copy in (rows, [*rows, "{damaged\n", self.answer("01:30", "m2")]):
            self.save("claude/projects/p", copy)
        # The rest may belong to this turn or to a prompt that was lost.
        tokens = self.collect()["attempts"]["tokens"]
        self.assertEqual((tokens["observed"], tokens["total"]), (0, 1))
        self.assertEqual(self.rows[-1]["status"], "unfinished")

    def test_turn_first_answered_after_the_cutoff_is_one_turn(self):
        rows = [self.said("01:00", "go"), self.answer("01:10", "m1")]
        rows.append(self.answer("01:20", "m2"))
        for size in (3, 2):
            self.save("claude/projects/p", rows[:size])
            self.collect(cut=stamp(at("01:05")))
            self.assertEqual(self.counts["turns_linked"], 1)
            self.assertEqual(self.rows[-1]["status"], "unfinished")

    def test_part_of_a_turn_that_went_past_the_cutoff_is_no_other_turn(self):
        back = [dict(type="tool_result", tool_use_id="x")]
        rows = [self.said("01:00", "go"), self.answer("01:05", "m1", tool="x")]
        rows += [self.said("01:12", back), self.answer("01:20", "m2")]
        for order in ((rows, [rows[0], rows[3]]), ([rows[0], rows[3]], rows)):
            paths = [self.save("claude/projects/p", c) for c in order]
            self.collect(cut=stamp(at("01:15")))
            turns = [r for r in self.rows if r["type"] == "attempt"]
            self.assertEqual([r["status"] for r in turns], ["unfinished"])
            self.assertNotIn("usage", turns[0])
            for p in paths:
                p.unlink()

    def test_copy_that_starts_midway_and_goes_past_the_cutoff(self):
        def back(name):
            return [dict(type="tool_result", tool_use_id=name)]

        rows = [self.said("01:00", "go"), self.answer("01:05", "m1", tool="x")]
        rows += [self.said("01:06", back("x")), self.answer("01:08", "m2", tool="y")]
        rows.append(self.said("01:10", back("y")))
        late = self.answer("01:20", "m3")
        for part in ([*rows[3:], late], [rows[0], *rows[3:], late]):
            paths = [self.save("claude/projects/p", c) for c in (rows, part)]
            self.collect(cut=stamp(at("01:12")))
            self.assertEqual(self.counts["turns_linked"], 1)
            self.assertEqual(self.rows[-1]["status"], "unfinished")
            for p in paths:
                p.unlink()

    def test_reading_after_the_cutoff_adds_no_tokens(self):
        rows = [self.said("01:00", "go"), self.answer("01:14", "m1", output=1)]
        self.save("claude/projects/p", [*rows, self.said("01:15", "next")])
        grown = self.answer("01:16", "m1", output=509)
        self.save("claude/projects/p", [*rows, grown])
        tokens = self.collect(cut=stamp(at("01:15")))["attempts"]["tokens"]
        self.assertEqual(tokens["known_sum"], 101)

    def test_damaged_line_before_the_first_answer_leaves_one_turn(self):
        rows = [self.said("01:00", "go"), self.answer("01:10", "m1")]
        self.save("claude/projects/p", rows)
        copy = self.save("claude/projects/p", [*rows, self.answer("01:20", "m2")])
        first, rest = copy.read_text().split("\n", 1)
        copy.write_text(first + "\n{damaged\n" + rest)
        self.collect()
        self.assertEqual(self.counts["turns_linked"], 1)
        self.assertEqual(self.rows[-1]["status"], "unfinished")

    def test_call_in_the_second_of_the_text_keeps_the_turn_open(self):
        rows = [self.said("01:00", "go"), self.answer("01:10", "m1")]
        rows.append(self.answer("01:10", "m1", tool="x"))
        for size in (2, 3):
            self.save("claude/projects/p", rows[:size])
        self.collect()
        self.assertEqual(self.rows[-1]["status"], "unfinished")

    def test_repeated_reading_is_no_progress(self):
        path = self.codex("feat/a", ("t1", "01:00", None, 10, 0, 1))
        rows = [json.loads(x) for x in path.read_text().splitlines()]
        more = json.loads(json.dumps(rows[-1]))
        more["timestamp"] = at("01:30")
        more["payload"]["info"]["total_token_usage"].update(
            input_tokens=20, output_tokens=2
        )
        again = dict(rows[-1], timestamp=at("01:40"))
        self.save("codex/archived_sessions", [*rows, more])
        self.save("codex/archived_sessions", [*rows, again])
        path.unlink()
        tokens = self.collect()["attempts"]["tokens"]
        self.assertEqual(tokens["known_sum"], 22)

    def test_copies_without_a_reading_in_any_order(self):
        rows = [
            [json.loads(x) for x in self.codex("feat/a", turn).read_text().splitlines()]
            for turn in (
                ("t1", "01:00", None, 10, 0, 1),
                ("t1", "01:05", None, 10, 0, 1),
                ("t1", "01:15", None, 10, 0, 1),
            )
        ]
        kinds = [
            [r for r in rs if i == 0 or r["payload"].get("type") != "token_count"]
            for i, rs in enumerate(rows)
        ]
        for r in kinds[0]:
            if r["payload"].get("type") == "token_count":
                r["timestamp"] = at("01:10")
        shutil.rmtree(self.root / "codex")
        found = set()
        for order in itertools.permutations(kinds):
            paths = [self.save("codex/sessions/2026/01/10", rs) for rs in order]
            tokens = self.collect()["attempts"]["tokens"]
            found.add((tokens["known_sum"], tokens["observed"]))
            for p in paths:
                p.unlink()
        self.assertEqual(len(found), 1, found)

    def test_copies_merge_the_same_in_any_order(self):
        def copy(start, read, *usage, end=None):
            t = dict(id="codex:1", start=stamp(at(start)), read=stamp(at(read)))
            t.update(stays=set(), models=set(), efforts=set())
            if usage:
                t["usage"] = dict(zip(("input", "cache_read", "output"), usage))
            return dict(t, end=stamp(at(end)), status="ok") if end else t

        kinds = [
            copy("01:00", "01:20", 30, 0, 3),
            copy("01:02", "01:10", 20, 0, 2),
            copy("01:04", "01:05", 10, 0, 1),
            copy("01:03", "01:20", 3, 27, 3),
            copy("01:01", "01:20"),
            copy("01:00", "01:30", 40, 0, 4, end="02:00"),
            copy("01:05", "01:30", 41, 0, 4, end="02:00"),
        ]
        for n in (2, 3, 4):
            for chosen in itertools.combinations(kinds, n):
                found = set()
                for rows in itertools.permutations(chosen):
                    best = collector.merge(rows)
                    keep = ("start", "end", "read", "usage")
                    found.add(str([best.get(k) for k in keep]))
                self.assertEqual(len(found), 1, found)
        best = collector.merge(kinds[:3])
        self.assertEqual(best["usage"]["input"], 30)
        self.assertEqual(collector.merge([kinds[0], kinds[3]])["usage"], {})

    def test_partial_copy_with_the_last_reading(self):
        first = [self.said("01:00", "go"), self.answer("01:10", "m")]
        first.append(self.answer("01:20", "n", output=1))
        self.save("claude/projects/p", first)
        rest = [self.said("01:00", "go"), self.answer("01:21", "n", output=51)]
        self.save("claude/projects/p", rest)
        tokens = self.collect()["attempts"]["tokens"]
        # The first copy stopped at an early reading. The rest can belong elsewhere.
        self.assertEqual((tokens["total"], tokens["observed"]), (1, 0))
        # An older copy says nothing against a complete reading.
        whole = [self.said("02:00", "go"), self.answer("02:10", "z", output=9)]
        self.save("claude/projects/p", whole)
        early = [self.said("02:30", "again"), self.answer("02:40", "y")]
        early.append(self.answer("02:50", "z", output=1))
        self.save("claude/projects/p", early)
        tokens = self.collect()["attempts"]["tokens"]
        self.assertEqual((tokens["known_sum"], tokens["observed"]), (109 + 105, 2))

    def test_repeated_and_copied_messages(self):
        rows = [
            self.said("01:00", "go"),
            self.answer("01:10", "r1", output=3),
            self.answer("01:20", "r1", output=8),
        ]
        first = self.save("claude/projects/p", rows)
        os.utime(first, (first.stat().st_mtime - 60,) * 2)
        # A resumed session can copy messages under new record identifiers.
        self.save("claude/projects/p", [dict(r, uuid="new") for r in rows])
        result = self.collect()
        self.assertEqual(result["attempts"]["attempts"], 1)
        # New input includes cache writes. The last output count wins.
        self.assertEqual(result["attempts"]["tokens"]["known_sum"], 108)
        self.assertEqual(result["attempts"]["active_s"], 1200)
        self.assertEqual(self.counts["turns_copied"], 1)

    def test_resumed_turn_is_completed_by_its_copy(self):
        start = [self.said("01:00", "go"), self.answer("01:10", "r1", tool="x")]
        rest = [
            self.said("01:15", [dict(type="tool_result", tool_use_id="x")]),
            self.answer("01:30", "r2"),
        ]
        for files in ([start, start + rest], [start + rest, start]):
            for rows in files:
                self.save("claude/projects/p", rows)
            result = self.collect()["attempts"]
            self.assertEqual((result["attempts"], result["unfinished"]), (1, 0))
            self.assertEqual(result["tokens"]["known_sum"], 210)
            shutil.rmtree(self.root / "claude")

    def test_partial_copy_does_not_repeat_messages(self):
        # The second file lost the first answer, so its turn looks like another one.
        for names in (("r1", "r2"), ("r2", "r3")):
            rows = [self.answer(f"01:{n[1]}0", n) for n in names]
            self.save("claude/projects/p", [self.said("01:00", "go"), *rows])
        self.assertEqual(self.collect()["attempts"]["tokens"]["known_sum"], 3 * 105)

    def test_incomplete_usage_stays_unknown(self):
        self.save(
            "claude/projects/p", [self.said("01:00", "a"), self.answer("01:10", "a")]
        )
        for i, field in enumerate(
            ("cache_creation_input_tokens", "output_tokens", None)
        ):
            whole, part = self.answer("02:01", f"w{i}"), self.answer("02:02", f"p{i}")
            if field:
                del part["message"]["usage"][field]
            else:
                part["message"]["usage"]["output_tokens"] = -1
            self.save("claude/projects/p", [self.said("02:00", "b"), whole, part])
        tokens = self.collect()["attempts"]["tokens"]
        self.assertEqual(tokens, dict(known_sum=105, observed=1, total=4))

    def test_prompts_and_results_without_a_counterpart(self):
        absent = [dict(type="tool_result", tool_use_id="absent")]
        one, two = self.answer("01:05", "r1"), self.answer("02:30", "r2")
        del one["uuid"], two["uuid"]
        self.save(
            "claude/projects/p",
            [
                self.said("01:00", "one"),
                one,
                self.said("01:07", absent),
                self.said("02:00", "two"),
                two,
                self.said("03:00", "stopped at once"),
                self.said("03:01", "[Request interrupted by user]"),
                self.said("03:02", "<command-name>/clear</command-name>"),
                self.said("04:00", "still waiting"),
            ],
        )
        result = self.collect()["attempts"]
        seconds = 300 + 1800 + 60
        self.assertEqual((result["attempts"], result["active_s"]), (3, seconds))
        self.assertEqual(result["cancelled"], 1)
        self.assertEqual(self.counts["prompts_without_answer"], 1)

    def test_copies_agree_in_any_order(self):
        def reading(**usage):
            row = self.answer("01:10", "r1")
            row["message"]["usage"].update(usage)
            return row

        said = self.said("01:00", "go")
        full, missing = reading(), reading(output_tokens=None)
        disputed = reading(cache_creation_input_tokens=900)
        for pair, expected in (((full, missing), 105), ((full, disputed), None)):
            for rows in (pair, pair[::-1]):
                for files in ([[said, *rows]], [[said, r] for r in rows]):
                    for f in files:
                        self.save("claude/projects/p", f)
                    tokens = self.collect()["attempts"]["tokens"]
                    self.assertEqual(
                        (tokens["known_sum"], tokens["total"]), (expected, 1)
                    )
                    shutil.rmtree(self.root / "claude")

    def test_malformed_record_keeps_its_neighbours(self):
        odd = self.answer("02:10", "r2")
        odd["message"]["content"] = 7
        odd["message"]["id"] = {}
        undated = self.said("03:00", "three")
        undated["timestamp"] = "soon"
        self.save(
            "claude/projects/p",
            [
                self.said("01:00", "one"),
                self.answer("01:10", "r1"),
                self.said("02:00", "two"),
                odd,
                undated,
                self.answer("03:10", "r3"),
            ],
        )
        tokens = self.collect()["attempts"]["tokens"]
        self.assertEqual(tokens, dict(known_sum=210, observed=2, total=3))
        self.assertEqual(self.counts["unreadable_lines"], 1)

    def test_answer_dated_before_its_prompt(self):
        rows = [self.said("03:00", "go"), self.answer("02:00", "r1")]
        self.save("claude/projects/p", rows)
        self.assertIsNone(self.collect())
        self.assertEqual(self.counts["turns_with_invalid_times"], 1)

    def test_prompt_on_another_branch_counts_as_that_branch(self):
        rows = [self.said("01:00", "go", branch="fix/b"), self.answer("01:10", "r1")]
        self.save("claude/projects/p", rows)
        self.assertIsNone(self.collect())
        self.assertEqual(self.counts["turns_on_several_branches"], 1)

    def test_turn_on_two_branches_belongs_to_neither(self):
        rows = [self.said("01:00", "go"), self.answer("01:10", "r1")]
        self.save(
            "claude/projects/p", [*rows, self.answer("01:20", "r2", branch="fix/b")]
        )
        self.assertIsNone(self.collect())
        self.assertEqual(self.counts["turns_on_several_branches"], 1)

    def test_turn_boundaries(self):
        returned = [dict(type="tool_result", tool_use_id="x")]
        self.save(
            "claude/projects/p",
            [
                self.said("01:00", "one"),
                self.answer("01:10", "r1", tool="x"),
                self.said("01:15", "queued while the tool runs"),
                self.said("01:20", returned),
                self.answer("01:30", "r2"),
                self.said("02:00", "two"),
                self.answer("02:10", "r3", tool="y"),
                self.said("02:20", "[Request interrupted by user for tool use]"),
                self.said("03:00", "three"),
                self.answer("03:10", "r4", isApiErrorMessage=True),
                self.said("04:00", "four"),
                self.answer("04:10", "r5", tool="z"),
            ],
        )
        work = self.collect()["attempts"]
        self.assertEqual(
            (work["attempts"], work["cancelled"], work["failed"]), (4, 1, 1)
        )
        # The last turn never received its tool result.
        self.assertEqual(work["unfinished"], 1)

    def test_helper_and_branch_created_midway(self):
        self.save(
            "claude/projects/p",
            [
                self.said("01:00", "go", branch="main"),
                self.answer("01:10", "r1", branch="main"),
                self.answer("01:20", "r2"),
            ],
        )
        self.save(
            "claude/projects/p/s/subagents",
            [self.said("01:05", "help"), self.answer("01:15", "r3")],
        )
        result = self.collect()
        self.assertEqual(set(result["by"]["role"]), {"session", "subagent"})
        # Overlapping work is summed once in active time.
        self.assertEqual(result["attempts"]["active_s"], 1200)
        self.assertEqual(result["attempts"]["time_s"]["known_sum"], 1800)


class Folders(Workspace):
    """The branch a folder had open, from Git, against the one the session names."""

    def tree(self, name, when, *options):
        path = self.root / "trees" / name
        self.git("worktree", "add", "-q", *options, str(path), "main", when=at(when))
        return path

    def switch(self, path, when, *args):
        self.git("-C", str(path), "switch", "-q", *args, when=at(when))

    def turn(self, name, start, end, cwd, branch):
        rows = self.said(start, "go", branch), self.answer(end, name, branch=branch)
        return [dict(r, cwd=str(cwd)) for r in rows]

    def test_session_that_moves_to_the_folder_of_another_branch(self):
        for name in "ab":
            self.tree(name, "00:30", "-b", "feat/" + name)
        rows = self.turn("m1", "01:00", "01:30", self.root / "trees/a", "feat/a")
        rows += self.turn("m2", "02:00", "02:30", self.root / "trees/b", "feat/a")
        self.save("claude/projects/p", rows)
        self.collect()
        self.assertEqual(self.states, {"feat/a": "open", "feat/b": "open"})
        self.assertEqual(self.counts["turns_with_branch_from_git"], 1)

    def test_switch_after_the_session_started(self):
        path = self.tree("one", "00:30", "-b", "feat/a")
        self.switch(path, "03:00", "-c", "feat/b")
        self.switch(path, "05:00", "--detach")
        self.codex("feat/a", ("t1", "01:00", "02:00", 1, 0, 1),
                   ("t2", "03:30", "04:00", 2, 0, 2),
                   ("t3", "02:30", "03:15", 3, 0, 3),
                   ("t4", "06:00", "07:00", 4, 0, 4), cwd=path)  # fmt: skip
        self.collect()
        items = self.key["items"].values()
        self.assertEqual(
            {v["name"]: v["turns"] for v in items}, {"feat/a": 1, "feat/b": 1}
        )
        self.assertEqual(self.counts["turns_on_several_branches"], 1)
        self.assertEqual(self.counts["turns_without_branch"], 1)

    def test_session_that_names_no_branch(self):
        path = self.tree("one", "00:30", "-b", "feat/a")
        self.tree("two", "00:30", "--detach")
        rows = self.turn("m1", "01:00", "01:30", path, "HEAD")
        rows += self.turn("m2", "02:00", "02:30", self.root / "trees/two", "HEAD")
        self.save("claude/projects/p", rows)
        self.collect()
        self.assertEqual(self.states, {"feat/a": "open"})
        self.assertEqual(self.counts["turns_without_branch"], 1)

    def test_folder_without_a_record_of_that_time(self):
        # The folder was made again later, so Git cannot tell what it held before.
        path = self.tree("one", "05:00", "-b", "feat/b")
        self.codex("feat/a", ("t1", "01:00", "02:00", 1, 0, 1), cwd=path)
        self.collect()
        self.assertEqual(self.states, {"feat/a": "open"})
        # A Claude session that had left its folder says nothing about the next one.
        rows = self.turn("m1", "01:00", "01:30", self.gone, "feat/c")
        rows += self.turn("m2", "02:00", "02:30", self.repo / "gone too", "feat/c")
        self.save("claude/projects/p", rows)
        self.collect()
        self.assertEqual(self.states, {"feat/a": "open", "feat/c": "open"})
        self.assertEqual(self.counts["turns_without_branch"], 1)

    def test_renamed_branch_keeps_its_earlier_work(self):
        path = self.tree("one", "00:30", "--detach")
        self.switch(path, "00:40", "-c", "draft")
        self.git("-C", str(path), "branch", "-m", "feat/a", when=at("03:00"))
        self.codex("draft", ("t1", "01:00", "02:00", 1, 0, 1), cwd=path)
        self.codex("feat/a", ("t2", "04:00", "05:00", 1, 0, 1), cwd=path)
        self.git("branch", "-D", "draft")
        self.collect()
        self.assertEqual(self.states, {"feat/a": "open"})
        self.assertEqual(self.counts["turns_linked"], 2)

    def test_names_that_are_no_branch(self):
        path = self.tree("one", "00:30", "-b", "feat/a")
        self.git("tag", "v1")
        first = self.git("rev-parse", "main")
        for when, name in (("02:00", "v1"), ("03:00", first), ("04:00", "HEAD~0")):
            self.git("-C", str(path), "checkout", "-q", name, when=at(when))
        self.switch(path, "05:00", "-c", "feat/v1")
        turns = [
            (f"t{i}", f"{h:02}:10", f"{h:02}:20", i, 0, i)
            for i, h in enumerate((1, 2, 3, 4, 5), 1)
        ]
        self.codex("feat/a", *turns, cwd=path)
        self.collect()
        self.assertEqual(self.states, {"feat/a": "open", "feat/v1": "open"})
        self.assertEqual(self.counts["turns_without_branch"], 3)

    def test_rebase_that_names_another_branch(self):
        for name in ("feat/a", "feat/b"):
            self.branch(name, at("00:20"))
        path = self.root / "trees/one"
        self.git("worktree", "add", "-q", str(path), "feat/b", when=at("00:30"))
        self.commit("base", at("00:40"))
        self.git("-C", str(path), "rebase", "-q", "main", "feat/a", when=at("01:00"))
        self.codex("feat/a", ("t1", "02:00", "03:00", 1, 0, 1), cwd=path)
        self.codex("feat/b", ("t2", "00:45", "00:50", 1, 0, 1), cwd=path)
        self.collect()
        self.assertEqual(self.states, {"feat/a": "open", "feat/b": "open"})
        # The same after a switch, which Git does record.
        self.switch(path, "04:00", "feat/b")
        self.commit("base again", at("04:10"))
        self.git("-C", str(path), "rebase", "-q", "main", "feat/a", when=at("05:00"))
        self.codex("feat/a", ("t3", "06:00", "07:00", 1, 0, 1), cwd=path)
        self.collect()
        items = self.key["items"].values()
        self.assertEqual(
            {v["name"]: v["turns"] for v in items}, {"feat/a": 2, "feat/b": 1}
        )

    def test_rebase_with_nothing_to_do_still_changes_the_branch(self):
        path = self.tree("one", "00:30", "-b", "feat/b")
        self.git("branch", "feat/a")
        self.git("-C", str(path), "rebase", "main", "feat/a", when=at("01:00"))
        self.codex("feat/b", ("t1", "00:40", "00:50", 1, 0, 1), cwd=path)
        self.codex("feat/b", ("t2", "02:00", "03:00", 1, 0, 1), cwd=path)
        self.collect()
        self.assertEqual(self.states, {"feat/a": "open", "feat/b": "open"})

    def test_ordinary_rebase_keeps_the_branch(self):
        path = self.tree("one", "00:30", "-b", "feat/a")
        self.git("-C", str(path), "commit", "-q", "--allow-empty", "-m", "Fix (start): returning to refs/heads/x",
                 when=at("00:40"))  # fmt: skip
        self.commit("base", at("00:50"))
        self.git("-C", str(path), "rebase", "-q", "main", when=at("03:00"))
        self.exists("feat/old")
        self.codex("feat/old", ("t1", "01:00", "02:00", 1, 0, 1),
                   ("t2", "04:00", "05:00", 2, 0, 2), cwd=path)  # fmt: skip
        self.collect()
        self.assertEqual(self.states, {"feat/a": "open"})
        self.assertEqual(self.counts["turns_linked"], 2)

    def test_name_that_an_unclear_record_contradicts(self):
        path = self.tree("one", "00:30", "-b", "feat/old")
        self.git("branch", "feat/a")
        self.git("branch", "feat/b")
        self.switch(path, "00:40", "feat/b")
        self.git("-C", str(path), "rebase", "main", "feat/a", when=at("03:00"))
        # Git was asked for feat/b and left it by a rebase, so nothing confirms it.
        self.codex("feat/old", ("t1", "01:00", "02:00", 1, 0, 1),
                   ("t2", "02:30", "03:30", 2, 0, 2),
                   ("t3", "04:00", "05:00", 3, 0, 3), cwd=path)  # fmt: skip
        self.collect()
        items = {v["name"]: v["turns"] for v in self.key["items"].values()}
        self.assertEqual(items, {"feat/a": 1})
        self.assertEqual(self.counts["turns_without_branch"], 2)
        # A commit made there is the missing proof.
        self.switch(path, "06:00", "feat/b")
        self.git("-C", str(path), "commit", "-q", "--allow-empty", "-m", "w",
                 when=at("06:10"))  # fmt: skip
        self.git("-C", str(path), "rebase", "main", "feat/a", when=at("08:00"))
        self.codex("feat/old", ("t4", "06:30", "07:00", 1, 0, 1), cwd=path)
        self.collect()
        items = {v["name"]: v["turns"] for v in self.key["items"].values()}
        self.assertEqual(items, {"feat/a": 1, "feat/b": 1})

    def test_folder_visited_after_the_cutoff_does_not_count(self):
        elsewhere = self.root / "other"
        elsewhere.mkdir()
        path = self.tree("one", "00:30", "-b", "feat/a")
        rows = self.turn("m1", "01:00", "01:20", elsewhere, None)
        rows.append(dict(self.answer("01:40", "m2"), cwd=str(path)))
        self.save("claude/projects/p", rows)
        self.collect(cut=stamp(at("01:30")))
        self.assertEqual(self.counts["outside_other_repository"], 1)
        self.assertEqual(self.counts["turns_started"], 0)

    def test_renamed_branch_does_not_take_the_work_of_a_namesake(self):
        path = self.tree("one", "00:30", "-b", "draft")
        work = "commit", "-q", "--allow-empty", "-m"
        self.git("-C", str(path), *work, "first", when=at("01:10"))
        self.codex("draft", ("t1", "01:00", "01:20", 1, 0, 1), cwd=path)
        self.git("merge", "-q", "--no-ff", "draft", when=at("02:00"))
        self.switch(path, "02:10", "--detach")
        self.git("branch", "-D", "draft")
        self.switch(path, "03:00", "-c", "draft")
        self.git("-C", str(path), *work, "second", when=at("03:10"))
        self.codex("draft", ("t2", "03:05", "03:20", 1, 0, 1), cwd=path)
        self.git("-C", str(path), "branch", "-m", "draft", "feat/b", when=at("04:00"))
        self.collect()
        self.assertEqual(self.states, {"draft": "published", "feat/b": "open"})
        # Cleaning up after the merge does not mix them either.
        self.git("merge", "-q", "--no-ff", "feat/b", when=at("05:00"))
        self.switch(path, "05:10", "--detach")
        self.git("branch", "-D", "feat/b")
        self.collect()
        self.assertEqual(self.states, {"draft": "published", "feat/b": "published"})
        # Nor does a third branch with the name of the second.
        self.switch(path, "06:00", "-c", "feat/b")
        self.git("-C", str(path), "branch", "-m", "feat/b", "feat/c", when=at("07:00"))
        self.collect()
        self.assertEqual(self.states, {"draft": "published", "feat/b": "published"})

    def test_renamed_branch_whose_creation_expired(self):
        path = self.tree("one", "00:30", "-b", "draft")
        self.switch(path, "00:35", "--detach")
        self.switch(path, "00:50", "draft")
        work = "commit", "-q", "--allow-empty", "-m"
        self.git("-C", str(path), *work, "first", when=at("01:10"))
        self.codex("draft", ("t1", "01:00", "01:20", 1, 0, 1), cwd=path)
        self.switch(path, "02:00", "--detach")
        self.switch(path, "02:10", "draft")
        self.git("-C", str(path), "branch", "-m", "draft", "ready", when=at("02:20"))
        self.git("merge", "-q", "--no-ff", "ready", when=at("03:00"))
        self.switch(path, "03:10", "-c", "draft")
        self.git("-C", str(path), *work, "second", when=at("03:20"))
        old = "--expire=" + at("00:40"), "--expire-unreachable=" + at("00:40")
        self.git("reflog", "expire", *old, "--all")
        self.collect()
        self.assertEqual(self.states, {"ready": "published"})

    def test_rebase_of_a_detached_folder(self):
        path = self.tree("one", "00:30", "-b", "feat/a")
        self.git("tag", "v1")
        self.commit("base", at("00:40"))
        self.switch(path, "01:00", "--detach", "v1")
        self.git("-C", str(path), "commit", "-q", "--allow-empty", "-m", "try",
                 when=at("01:05"))  # fmt: skip
        self.git("-C", str(path), "rebase", "-q", "main", when=at("01:10"))
        self.codex("feat/a", ("t1", "02:00", "02:30", 1, 0, 1), cwd=path)
        for back in (False, True):
            if back:
                self.switch(path, "03:00", "feat/a")
            self.collect()
            self.assertEqual(self.states, {})
            self.assertEqual(self.counts["turns_without_branch"], 1)

    def test_switch_between_the_last_record_and_the_cutoff(self):
        path = self.tree("one", "00:30", "-b", "feat/a")
        self.switch(path, "01:10", "-c", "feat/b")
        back = [dict(type="tool_result", tool_use_id="x")]
        rows = [self.said("01:00", "go"), self.answer("01:05", "m1", tool="x")]
        rows.append(self.said("01:20", back))
        self.save("claude/projects/p", [dict(r, cwd=str(path)) for r in rows])
        for cut, several in (("01:08", 0), ("01:15", 1), ("01:30", 1)):
            self.collect(cut=stamp(at(cut)))
            self.assertEqual(self.counts["turns_on_several_branches"], several, cut)

    def test_switch_after_the_cutoff_is_no_correction(self):
        path = self.tree("one", "00:30", "-b", "feat/a")
        self.switch(path, "01:16", "-c", "feat/b")
        back = [dict(type="tool_result", tool_use_id="x")]
        rows = [self.said("01:00", "go"), self.answer("01:10", "m1", tool="x")]
        rows.append(self.said("01:17", back, "feat/b"))
        self.save("claude/projects/p", [dict(r, cwd=str(path)) for r in rows])
        self.collect(cut=stamp(at("01:15")))
        self.assertEqual(self.states, {"feat/a": "open"})
        self.assertEqual(self.counts["turns_with_branch_from_git"], 0)

    def test_two_names_in_one_second_without_a_git_record(self):
        back = [dict(type="tool_result", tool_use_id="x")]
        rows = [self.said("01:00", "go"), self.answer("01:00", "m1", tool="x")]
        rows += [self.said("01:00", back, "feat/b")]
        rows += [self.answer("01:10", "m2", branch="feat/b")]
        self.save("claude/projects/p", rows)
        self.collect()
        self.assertEqual(self.states, {})
        self.assertEqual(self.counts["turns_on_several_branches"], 1)

    def test_name_read_later_does_not_fill_an_earlier_gap(self):
        path = self.tree("one", "00:20", "--detach")
        self.switch(path, "01:05", "-c", "feat/a")
        rows = [self.said("01:00", "go", "main")]
        rows += [self.answer(c, "m" + c, branch="feat/a") for c in ("01:07", "01:10")]
        self.git("-C", str(path), "branch", "-m", "feat/a", "feat/b", when=at("01:15"))
        rows.append(self.answer("01:20", "last", branch="feat/b"))
        self.save("claude/projects/p", [dict(r, cwd=str(path)) for r in rows])
        old = "--expire=" + at("00:30"), "--expire-unreachable=" + at("00:30")
        for expired in (False, True):
            if expired:
                self.git("reflog", "expire", *old, "--all")
            self.collect()
            self.assertEqual(self.states, {"feat/b": "open"})

    def test_conflict_solved_during_a_rebase(self):
        def write(folder, text, when):
            (folder / "f").write_text(text)
            self.git("-C", str(folder), "add", "f")
            self.git("-C", str(folder), "commit", "-q", "-m", text, when=at(when))

        self.git("switch", "-q", "-c", "right")
        write(self.repo, "right", "00:20")
        self.git("switch", "-q", "main")
        path = self.tree("one", "00:30", "-b", "left")
        write(self.repo, "main", "00:40")
        env = dict(os.environ, GIT_COMMITTER_DATE=at("01:00"), GIT_EDITOR="true",
                   GIT_COMMITTER_NAME="x", GIT_COMMITTER_EMAIL="x")  # fmt: skip
        rebase = ["git", "-C", str(path), "rebase"]
        p = subprocess.run([*rebase, "main", "right"], env=env, capture_output=True)
        self.assertNotEqual(p.returncode, 0)
        self.codex("left", ("t1", "01:10", "01:30", 1, 0, 1), cwd=path)
        self.collect()
        self.assertEqual((self.states, self.counts["turns_without_branch"]), ({}, 1))
        (path / "f").write_text("both")
        self.git("-C", str(path), "add", "f")
        env["GIT_COMMITTER_DATE"] = at("01:40")
        p = subprocess.run([*rebase, "--continue"], env=env, capture_output=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.git("merge", "-q", "--ff-only", "right", when=at("02:00"))
        self.collect()
        self.assertEqual(self.states, {"right": "published"})

    def test_subjects_that_look_like_something_else(self):
        path = self.tree("one", "00:30", "-b", "feat/a")
        work = "commit", "-q", "--allow-empty", "-m"
        for text in ("Fix tabs\u2028and spaces", "checkout validation"):
            self.git("-C", str(path), *work, text, when=at("00:40"))
        self.commit("base", at("00:50"))
        self.codex("feat/a", ("t1", "01:00", "02:00", 1, 0, 1), cwd=path)
        self.git("-C", str(path), "rebase", "-q", "main", when=at("01:30"))
        self.collect()
        self.assertEqual(self.states, {"feat/a": "open"})
        self.assertEqual(self.counts["turns_linked"], 1)

    def test_switch_before_an_interruption(self):
        path = self.tree("one", "00:30", "-b", "feat/a")
        self.switch(path, "01:10", "-c", "feat/b")
        rows = self.said("01:00", "go"), self.answer("01:05", "m1", tool="x")
        stop = self.said("01:15", "[Request interrupted by user for tool use]")
        for folder in (str(path), None):
            stop["cwd"] = folder
            log = self.save(
                "claude/projects/p", [*(dict(r, cwd=str(path)) for r in rows), stop]
            )
            self.collect()
            self.assertEqual(self.counts["turns_on_several_branches"], 1)
            log.unlink()

    def test_folder_is_watched_between_two_records(self):
        path = self.tree("one", "00:30", "--detach")
        self.switch(path, "01:10", "-c", "feat/a")
        self.switch(path, "01:12", "-c", "feat/b", "main")
        back = [dict(type="tool_result", tool_use_id="x")]
        rows = [self.said("01:00", "go", "HEAD")]
        rows.append(self.answer("01:05", "m1", tool="x", branch="HEAD"))
        rows.append(self.said("01:15", back, "feat/b"))
        rows.append(self.answer("01:16", "m2", branch="feat/b"))
        self.save("claude/projects/p", [dict(r, cwd=str(path)) for r in rows])
        self.collect()
        self.assertEqual(
            (self.states, self.counts["turns_on_several_branches"]), ({}, 1)
        )

    def test_work_after_the_cutoff_leaves_the_turn_unfinished(self):
        for name in "ab":
            self.tree(name, "00:30", "-b", "feat/" + name)
        a, b = (str(self.root / "trees" / n) for n in "ab")
        back = [dict(type="tool_result", tool_use_id="x")]
        rows = [self.said("01:00", "go"), self.answer("01:10", "m1")]
        rows.append(self.answer("01:11", "m1", tool="x"))
        rows[2]["message"]["content"][0]["name"] = "Bash"
        late = [self.said("01:20", back), self.answer("01:21", "m2", tool="y")]
        full = [dict(r, cwd=a) for r in rows] + [dict(r, cwd=b) for r in late]
        for copies in ([full[:2], full], [full, full[:2]], [full]):
            paths = [self.save("claude/projects/p", c) for c in copies]
            self.collect(cut=stamp(at("01:15")))
            self.assertEqual(self.states, {"feat/a": "open"})
            turn = next(r for r in self.rows if r["type"] == "attempt")
            self.assertEqual(turn["status"], "unfinished")
            self.assertNotIn("usage", turn)
            self.assertNotEqual(turn.get("phase"), "writable")
            for p in paths:
                p.unlink()

    def test_orphan_branch_leaves_no_switch(self):
        path = self.tree("one", "00:30", "-b", "feat/a")
        self.switch(path, "02:00", "--orphan", "feat/docs")
        self.codex("feat/a", ("t1", "01:00", "01:30", 1, 0, 1), cwd=path)
        self.collect()
        self.assertEqual(self.states, {"feat/a": "open"})
        self.git("-C", str(path), "commit", "-q", "--allow-empty", "-m", "d",
                 when=at("03:00"))  # fmt: skip
        self.codex("feat/docs", ("t2", "04:00", "05:00", 1, 0, 1), cwd=path)
        self.collect()
        self.assertEqual(self.states, {"feat/a": "open", "feat/docs": "open"})

    def test_detached_at_the_tip_of_a_branch(self):
        self.git("branch", "feat/a")
        path = self.tree("one", "00:30", "-b", "feat/b")
        self.switch(path, "01:00", "--detach", "feat/a")
        self.codex(None, ("t1", "02:00", "03:00", 1, 0, 1), cwd=path)
        self.collect()
        self.assertEqual(self.states, {})
        self.assertEqual(self.counts["turns_without_branch"], 1)
        self.switch(path, "04:00", "feat/b")
        self.collect()
        self.assertEqual(self.counts["turns_without_branch"], 1)

    def test_tag_with_the_name_of_a_branch(self):
        path = self.tree("one", "00:30", "-b", "feat/a")
        self.git("tag", "feat/a")
        self.codex("feat/a", ("t1", "01:00", "02:00", 1, 0, 1), cwd=path)
        self.collect()
        self.assertEqual(self.states, {"feat/a": "open"})
        self.git("tag", "-d", "feat/a")
        self.switch(path, "03:00", "-c", "v1")
        self.git("-C", str(path), "commit", "-q", "--allow-empty", "-m", "w",
                 when=at("04:00"))  # fmt: skip
        self.codex("v1", ("t2", "03:30", "04:30", 1, 0, 1), cwd=path)
        self.git("merge", "-q", "--no-ff", "v1", when=at("05:00"))
        self.switch(path, "06:00", "--detach")
        self.git("branch", "-D", "v1")
        self.git("tag", "v1")
        self.collect()
        self.assertEqual(self.states, {"feat/a": "open", "v1": "published"})

    def test_record_that_starts_during_a_turn(self):
        path = self.tree("one", "00:30", "-b", "feat/a")
        self.switch(path, "01:10", "-c", "feat/b")
        self.git("-C", str(path), "commit", "-q", "--allow-empty", "-m", "w",
                 when=at("01:20"))  # fmt: skip
        self.codex("feat/a", ("t1", "01:00", "01:30", 1, 0, 1), cwd=path)
        self.git("-C", str(path), "reflog", "expire", "--expire=" + at("01:15"),
                 "--expire-unreachable=" + at("01:15"), "HEAD")  # fmt: skip
        self.collect()
        self.assertEqual(self.counts["turns_on_several_branches"], 1)

    def test_folder_counts_only_while_the_turn_is_there(self):
        one = self.tree("one", "00:30", "-b", "feat/a")
        two = self.tree("two", "00:30", "-b", "feat/b")
        self.switch(two, "01:10", "--detach")
        self.switch(one, "01:23", "--detach")
        rows = self.turn("m1", "01:00", "01:20", one, "feat/a")
        rows.append(dict(self.answer("01:25", "m2"), cwd=str(two)))
        self.save("claude/projects/p", rows)
        self.collect()
        self.assertEqual(self.states, {"feat/a": "open"})

    def test_switch_seen_only_by_a_tool_result(self):
        path = self.tree("one", "00:30", "-b", "feat/a")
        self.switch(path, "01:25", "-c", "feat/b")
        done = [dict(type="tool_result", tool_use_id="x")]
        rows = [self.said("01:00", "go"), self.answer("01:05", "m", tool="x")]
        rows.append(self.said("01:30", done, branch="feat/b"))
        self.save("claude/projects/p", [dict(r, cwd=str(path)) for r in rows])
        self.collect()
        self.assertEqual(self.counts["turns_on_several_branches"], 1)

    def test_switch_after_the_cutoff_changes_nothing(self):
        path = self.tree("one", "00:30", "-b", "feat/a")
        self.switch(path, "01:21", "-c", "feat/b")
        self.codex("feat/a", ("t1", "01:00", "01:30", 1, 0, 1), cwd=path)
        self.collect(cut=stamp(at("01:20")))
        self.assertEqual(self.states, {"feat/a": "open"})
        self.assertEqual(self.counts["turns_unfinished"], 1)

    def test_every_difference_from_the_session_is_counted(self):
        path = self.tree("one", "00:30", "--detach")
        self.codex("main", ("t1", "01:00", "02:00", 1, 0, 1), cwd=path)
        self.collect()
        self.assertEqual(self.counts["turns_without_branch"], 1)
        self.assertEqual(self.counts["turns_with_branch_from_git"], 1)


class Rollbacks(Workspace):
    """What a revert took back, against the files that are left in the base."""

    def add(self, name, when, where=None):
        folder = where or self.repo
        (folder / name).write_text(name)
        self.git("-C", str(folder), "add", name)
        self.git("-C", str(folder), "commit", "-q", "-m", "add " + name, when=when)
        return self.git("-C", str(folder), "rev-parse", "HEAD")

    def revert(self, when, *args):
        self.git("revert", "--no-edit", *args, when=when)

    def release(self, when):
        path = self.root / "live.jsonl"
        row = dict(commit=self.git("rev-parse", "main"), at=when)
        path.write_text(json.dumps(row) + "\n")
        return path

    def outcome(self, name, **options):
        """State of a request and whether a release carried it."""
        self.collect(**options)
        mine = [r for r in self.rows if r["item"] == self.names[name]]
        return self.states[name], any("live_at" in r for r in mine)

    def test_push_that_brings_a_delivery_and_its_revert(self):
        self.git("switch", "-q", "-c", "feat/a")
        self.add("a", at("01:30"))
        self.git("switch", "-q", "main")
        first = self.git("rev-parse", "main")
        self.git("merge", "-q", "--ff-only", "feat/a", when=at("02:00"))
        self.revert(at("03:00"), "HEAD")
        remote = "refs/remotes/origin/main"
        self.git("remote", "add", "origin", "https://example.test/owner/repo")
        for sha, when in ((first, "00:10"), ("main", "04:00")):
            self.git("update-ref", "--create-reflog", remote, sha, when=at(when))
        self.codex("feat/a", ("t1", "01:00", "01:40", 1, 0, 1))
        self.assertEqual(self.outcome("feat/a", base="origin/main")[0], "reverted")
        self.assertEqual(self.rows[-1]["at"], stamp(at("04:00")).isoformat())
        self.assertEqual(self.counts["reverts_of_older_deliveries"], 0)

    def test_part_of_a_branch_taken_back(self):
        self.codex("feat/a", ("t1", "01:00", "01:40", 1, 0, 1))
        self.git("switch", "-q", "feat/a")
        self.add("a", at("01:10"))
        self.add("b", at("01:20"))
        self.git("switch", "-q", "main")
        self.commit("base", at("01:30"))
        self.git("switch", "-q", "feat/a")
        self.git("rebase", "-q", "main", when=at("01:50"))
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--no-ff", "feat/a", when=at("02:00"))
        self.revert(at("03:00"), "feat/a")
        live = self.release(at("04:00"))
        self.assertEqual(self.outcome("feat/a", live=live), ("published", True))
        # The merge title is all that is left of a deleted branch.
        last = self.git("rev-parse", "feat/a~1")
        self.git("branch", "-D", "feat/a")
        self.assertEqual(self.outcome("feat/a", live=live), ("published", True))
        self.revert(at("05:00"), last)
        self.assertEqual(self.outcome("feat/a", live=live), ("reverted", True))

    def test_part_of_a_request_with_two_branches_taken_back(self):
        for ahead in (True, False):
            for which in "ab":
                with self.subTest(ahead=ahead, which=which):
                    self.setUp()
                    self.git("switch", "-q", "-c", "101-api")
                    made = dict(a=self.add("a", at("01:10")))
                    self.git("switch", "-q", "-c", "101-ui")
                    made["b"] = self.add("b", at("01:20"))
                    self.git("switch", "-q", "main")
                    how = "--ff-only" if ahead else "--no-ff"
                    self.git("merge", "-q", how, "101-ui", when=at("02:00"))
                    self.revert(at("03:00"), made[which])
                    live = self.release(at("04:00"))
                    for i, name in enumerate(("101-api", "101-ui")):
                        self.codex(name, (f"t{i}", "01:00", "01:40", 1, 0, 1))
                    found = self.outcome("101", live=live, item="101")
                    self.assertEqual(found, ("published", True))
                    # Alone, each branch answers for its own work.
                    self.collect(live=live)
                    gone = {"a": "101-api", "b": "101-ui"}[which]
                    states = {"101-api": "published", "101-ui": "published"}
                    self.assertEqual(self.states, states | {gone: "reverted"})

    def test_work_taken_back_before_landing(self):
        self.git("switch", "-q", "-c", "feat/a")
        self.add("a", at("01:10"))
        self.revert(at("01:20"), "HEAD")
        kept = self.add("b", at("01:30"))
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--no-ff", "feat/a", when=at("02:00"))
        self.codex("feat/a", ("t1", "01:00", "01:40", 1, 0, 1))
        self.assertEqual(self.outcome("feat/a")[0], "published")
        self.revert(at("03:00"), kept)
        self.assertEqual(self.outcome("feat/a")[0], "reverted")

    def test_work_taken_back_before_landing_in_a_file_that_others_changed(self):
        lines = [f"line {i}" for i in range(20)]

        def write(i, when):
            lines[i] = "changed"
            (self.repo / "long").write_text("\n".join(lines))
            self.git("add", "long")
            self.commit("change", when)
            return self.git("rev-parse", "HEAD")

        write(10, at("00:30"))
        self.git("switch", "-q", "-c", "feat/a")
        self.add("a", at("01:10"))
        self.revert(at("01:20"), "HEAD")
        kept = write(0, at("01:30"))
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--no-ff", "feat/a", when=at("02:00"))
        write(19, at("02:30"))
        self.codex("feat/a", ("t1", "01:00", "01:40", 1, 0, 1))
        self.revert(at("03:00"), kept)
        self.assertEqual(self.outcome("feat/a")[0], "reverted")

    def test_commit_taken_back_twice_and_restored_once(self):
        self.git("switch", "-q", "-c", "feat/a")
        self.add("a", at("01:10"))
        last = self.add("b", at("01:20"))
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--no-ff", "feat/a", when=at("02:00"))
        merge = self.git("rev-parse", "main")
        self.codex("feat/a", ("t1", "01:00", "01:40", 1, 0, 1))
        self.revert(at("03:00"), last)
        self.revert(at("04:00"), "-m", "1", merge)
        self.assertEqual(self.outcome("feat/a")[0], "reverted")
        self.revert(at("05:00"), "HEAD~1")
        self.assertEqual([(self.repo / n).exists() for n in "ab"], [False, True])
        self.assertEqual(self.outcome("feat/a")[0], "published")

    def test_rebased_branch_does_not_own_the_one_below_it(self):
        self.git("switch", "-q", "-c", "api")
        self.add("a", at("01:10"))
        self.git("switch", "-q", "-c", "ui")
        self.add("b", at("01:20"))
        (self.repo / "b").write_text("more")
        self.git("commit", "-q", "-a", "--fixup", "HEAD", when=at("01:25"))
        edit = "-c", "sequence.editor=true", "rebase", "-q"
        self.git(*edit, "-i", "--autosquash", "main", when=at("01:30"))
        self.git("switch", "-q", "main")
        for name in ("api", "ui"):
            self.codex(name, ("t" + name, "01:00", "01:40", 1, 0, 1))
        self.git("merge", "-q", "--no-ff", "api", when=at("02:00"))
        self.collect(live=self.release(at("02:10")))
        self.assertEqual(self.states, {"api": "published", "ui": "open"})

    def test_rebased_stack_that_lands_together(self):
        for ahead in ("--no-ff", "--ff-only"):
            with self.subTest(ahead):
                self.setUp()
                self.git("switch", "-q", "-c", "api")
                self.add("a", at("01:10"))
                self.add("c", at("01:12"))
                self.git("switch", "-q", "-c", "ui")
                self.add("b", at("01:20"))
                self.add("d", at("01:22"))
                self.git("switch", "-q", "main")
                self.commit("base", at("01:30"))
                self.git("switch", "-q", "ui")
                self.git("rebase", "-q", "--update-refs", "main", when=at("01:40"))
                self.git("switch", "-q", "main")
                self.git("merge", "-q", ahead, "ui", when=at("02:00"))
                for name in ("api", "ui"):
                    self.codex(name, ("t" + name, "01:00", "01:50", 1, 0, 1))
                self.revert(at("03:00"), "ui")
                self.collect()
                # Git keeps no record of which copies were made for the lower one.
                self.assertEqual(self.states, {"ui": "published"})
                self.assertEqual(self.counts["items_without_proof_of_outcome"], 1)
                self.revert(at("04:00"), "ui~1")
                self.collect()
                self.assertEqual(self.states, {"ui": "reverted"})

    def test_revert_of_a_branch_that_undid_and_redid_older_work(self):
        self.git("switch", "-q", "-c", "feat/a")
        kept = self.add("a", at("01:10"))
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--no-ff", "feat/a", when=at("02:00"))
        self.git("switch", "-q", "-c", "feat/b")
        self.revert(at("02:10"), kept)
        self.revert(at("02:20"), "HEAD")
        self.add("b", at("02:30"))
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--no-ff", "feat/b", when=at("03:00"))
        self.revert(at("03:10"), "-m", "1", "HEAD")
        self.assertEqual(self.git("ls-files"), "a")
        for name in ("a", "b"):
            self.codex("feat/" + name, ("t" + name, "01:00", "01:40", 1, 0, 1))
        self.collect()
        self.assertEqual(self.states, {"feat/a": "published", "feat/b": "reverted"})

    def test_base_taken_into_a_branch_is_no_delivery(self):
        self.git("switch", "-q", "-c", "feat/a")
        self.add("a", at("01:10"))
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--no-ff", "feat/a", when=at("02:00"))
        self.revert(at("03:00"), "-m", "1", "HEAD")
        self.git("switch", "-q", "feat/a")
        self.git("merge", "-q", "--no-ff", "--no-commit", "main", when=at("04:00"))
        self.git("commit", "-q", "-m", "take the base", when=at("04:00"))
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--ff-only", "feat/a", when=at("05:00"))
        self.assertEqual(self.git("ls-files"), "")
        self.codex("feat/a", ("t1", "01:00", "01:40", 1, 0, 1))
        self.assertEqual(self.outcome("feat/a")[0], "reverted")

    def test_revert_of_a_merge_that_brought_a_known_revert(self):
        self.git("switch", "-q", "-c", "feat/a")
        self.add("a", at("01:10"))
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--no-ff", "feat/a", when=at("02:00"))
        self.codex("feat/a", ("t1", "01:00", "01:40", 1, 0, 1))
        self.git("branch", "maintenance")
        self.revert(at("02:10"), "-m", "1", "HEAD")
        undo = self.git("rev-parse", "HEAD")
        self.add("extra", at("02:20"))
        self.git("switch", "-q", "maintenance")
        self.git("cherry-pick", "-x", undo, when=at("02:30"))
        self.add("fix", at("02:40"))
        self.git("merge", "-q", "--no-edit", "main", when=at("02:50"))
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--ff-only", "maintenance", when=at("03:00"))
        self.revert(at("03:10"), "-m", "1", "HEAD")
        self.assertEqual(self.git("ls-files"), "fix")
        live = self.release(at("04:00"))
        self.assertEqual(self.outcome("feat/a", live=live), ("reverted", False))
        self.assertEqual(self.counts["deliveries_restored"], 0)

    def test_work_done_inside_a_merge_belongs_to_the_delivery(self):
        for edited in (True, False):
            with self.subTest(edited):
                self.setUp()
                self.git("switch", "-q", "-c", "feat/a")
                kept = self.add("a", at("01:10"))
                self.git("switch", "-q", "main")
                self.add("manifest", at("01:20"))
                self.git("switch", "-q", "feat/a")
                self.git("merge", "-q", "--no-commit", "main", when=at("01:30"))
                if edited:
                    (self.repo / "lock").write_text("made")
                    self.git("add", "lock")
                self.git("commit", "-q", "-m", "take the base", when=at("01:30"))
                self.git("switch", "-q", "main")
                self.git("merge", "-q", "--no-ff", "feat/a", when=at("02:00"))
                self.revert(at("03:00"), kept)
                self.codex("feat/a", ("t1", "01:00", "01:40", 1, 0, 1))
                live = self.release(at("04:00"))
                expected = ("published", True) if edited else ("reverted", False)
                self.assertEqual(self.outcome("feat/a", live=live), expected)

    def agents(self, *names):
        for name in names:
            self.codex(name, ("t" + name, "01:00", "01:40", 1, 0, 1))

    def test_branch_without_commits_takes_nothing_from_a_rebase(self):
        self.git("switch", "-q", "-c", "api")
        self.add("a", at("01:10"))
        self.git("branch", "experiment")
        self.add("b", at("01:20"))
        self.git("switch", "-q", "main")
        self.add("m", at("01:30"))
        self.git("switch", "-q", "api")
        self.git("rebase", "-q", "--update-refs", "main", when=at("01:40"))
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--no-ff", "api", when=at("02:00"))
        self.revert(at("03:00"), "api")
        self.agents("api", "experiment")
        self.collect()
        self.assertEqual(self.states, {"api": "published"})
        self.assertEqual(self.counts["items_without_proof_of_outcome"], 1)

    def test_second_delivery_after_a_rebase_taken_back(self):
        for ahead in ("--no-ff", "--ff-only"):
            with self.subTest(ahead):
                self.setUp()
                self.git("switch", "-q", "-c", "feat/a")
                self.add("a", at("01:10"))
                self.git("switch", "-q", "main")
                self.add("m", at("01:15"))
                self.git("switch", "-q", "feat/a")
                self.git("rebase", "-q", "main", when=at("01:20"))
                self.git("switch", "-q", "main")
                self.git("merge", "-q", ahead, "feat/a", when=at("02:00"))
                self.git("switch", "-q", "feat/a")
                self.add("b", at("02:30"))
                self.git("switch", "-q", "main")
                self.git("merge", "-q", ahead, "feat/a", when=at("03:00"))
                self.revert(at("04:00"), "feat/a")
                self.codex("feat/a", ("t1", "01:00", "01:40", 1, 0, 1),
                           ("t2", "02:10", "02:40", 2, 0, 2))  # fmt: skip
                self.assertEqual(self.git("ls-files"), "a\nm")
                self.assertEqual(self.outcome("feat/a")[0], "reverted")

    def test_automatic_merge_is_no_work_of_the_branch(self):
        path, lines = self.repo / "long", [f"line {i}" for i in range(40)]

        def change(i, when):
            rows = path.read_text().split("\n")
            rows[i] = "changed"
            path.write_text("\n".join(rows))
            self.git("commit", "-q", "-a", "-m", f"change {i}", when=when)
            return self.git("rev-parse", "HEAD")

        path.write_text("\n".join(lines))
        self.git("add", "long")
        self.commit("long", at("00:10"))
        self.git("switch", "-q", "-c", "feat/a")
        own = change(4, at("01:10"))
        self.git("switch", "-q", "main")
        change(6, at("01:20"))
        self.git("merge", "-q", "--no-ff", "feat/a", when=at("02:00"))
        change(26, at("02:30"))
        self.revert(at("03:00"), own)
        self.agents("feat/a")
        self.assertEqual(self.outcome("feat/a")[0], "reverted")

    def test_delivery_after_a_pull_with_rebase(self):
        far = self.root / "far.git"
        self.git("clone", "-q", "--bare", str(self.repo), str(far))
        self.git("remote", "add", "origin", str(far))
        self.git("switch", "-q", "-c", "feat/a")
        self.add("a", at("01:10"))
        self.add("b", at("01:20"))
        self.git("switch", "-q", "main")
        self.add("m", at("01:30"))
        self.git("push", "-q", "origin", "main")
        self.git("switch", "-q", "feat/a")
        self.git("pull", "-q", "--rebase", "origin", "main", when=at("01:40"))
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--ff-only", "feat/a", when=at("02:00"))
        self.agents("feat/a")
        self.collect(base="main")
        self.assertEqual(self.states, {"feat/a": "published"})

    def test_part_of_a_rebased_branch_that_lands_is_left_out(self):
        self.git("switch", "-q", "-c", "topic")
        self.add("a", at("01:10"))
        self.add("b", at("01:20"))
        self.git("switch", "-q", "main")
        self.add("m", at("01:30"))
        self.git("switch", "-q", "topic")
        self.git("rebase", "-q", "main", when=at("01:40"))
        self.git("switch", "-q", "main")
        self.git("branch", "release", "topic~1")
        self.git("merge", "-q", "--no-ff", "release", when=at("02:00"))
        self.agents("topic")
        self.collect()
        self.assertEqual(self.states, {})
        self.assertEqual(self.counts["items_without_proof_of_outcome"], 1)

    def test_submodule_that_git_was_told_to_ignore_stays_delivered(self):
        sub, lib = self.root / "sub", str(self.repo / "lib")
        self.git("init", "-q", "-b", "main", str(sub))
        shas = []
        for text in "12":
            (sub / "f").write_text(text)
            self.git("-C", str(sub), "add", "f")
            self.git("-C", str(sub), "commit", "-q", "-m", text)
            shas.append(self.git("-C", str(sub), "rev-parse", "HEAD"))
        allow = "-c", "protocol.file.allow=always"
        self.git(*allow, "submodule", "add", "-q", str(sub), "lib")
        self.git("-C", lib, "checkout", "-q", shas[0])
        self.git("add", ".")
        self.commit("add lib", at("00:30"))
        self.git("switch", "-q", "-c", "feat/a")
        self.git("-C", lib, "checkout", "-q", shas[1])
        self.git("add", "lib")
        self.commit("new lib", at("01:10"))
        self.git("config", "submodule.lib.ignore", "all")
        own = self.add("a", at("01:20"))
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--no-ff", "feat/a", when=at("02:00"))
        self.revert(at("03:00"), own)
        self.assertIn(shas[1], self.git("ls-tree", "main", "lib"))
        self.agents("feat/a")
        self.assertEqual(self.outcome("feat/a")[0], "published")

    def test_two_merges_in_one_second(self):
        self.git("switch", "-q", "-c", "feat/a")
        self.add("a", at("01:10"))
        self.add("b", at("01:20"))
        self.git("switch", "-q", "main")
        for name in ("feat/a~1", "feat/a"):
            self.git("merge", "-q", "--no-ff", name, when=at("02:00"))
        second = self.git("rev-parse", "main")
        self.codex("feat/a", ("t1", "01:00", "01:40", 1, 0, 1))
        self.assertEqual(self.outcome("feat/a")[0], "published")
        self.assertEqual(self.rows[-1]["version"], second)
        self.revert(at("03:00"), "-m", "1", "HEAD")
        live = self.release(at("04:00"))
        self.assertEqual(self.outcome("feat/a", live=live), ("reverted", False))


class PullRequests(Workspace):
    def test_open_request_with_an_unknown_target_stays_open(self):
        self.branch("feat/a", at("02:00"))
        self.codex("feat/a", ("t1", "01:00", "02:00", 1, 0, 1))
        closed = self.export("feat/a", state="CLOSED", closed="03:00")
        self.collect([closed])
        self.assertEqual(self.states, {"feat/a": "discarded"})
        self.collect([closed, self.export("feat/a", state="OPEN", baseRefName=None)])
        self.assertEqual(self.states, {"feat/a": "open"})

    def test_merge_date_at_the_end_of_the_calendar(self):
        self.branch("feat/a", at("02:00"))
        self.codex("feat/a", ("t1", "01:00", "02:00", 1, 0, 1))
        sha = self.merge("feat/a", at("03:00"))
        odd = dict(self.export("feat/a", sha=sha), mergedAt="9999-12-31T23:59:59Z")
        self.codex("feat/b", ("t2", "01:00", "02:00", 1, 0, 1))
        self.collect([odd])
        self.assertEqual(self.states["feat/b"], "open")

    def test_merge_date_before_its_commit_is_a_conflict(self):
        self.branch("feat/a", at("02:00"))
        self.codex("feat/a", ("t1", "01:00", "02:00", 1, 0, 1))
        sha = self.merge("feat/a", at("03:00"))
        self.collect([self.export("feat/a", sha=sha, closed="02:30")])
        self.assertEqual(self.counts["items_with_conflicting_dates"], 1)
        # A merge pushed later has an older commit. That is no contradiction.
        self.collect([self.export("feat/a", sha=sha, closed="05:00")])
        self.assertEqual(self.states, {"feat/a": "published"})

    def export(
        self, branch, state="MERGED", closed="05:00", reviews=(), sha=None, **extra
    ):
        return dict(
            headRefName=branch,
            baseRefName=extra.pop("baseRefName", "main"),
            state=state,
            createdAt=at("02:00"),
            mergedAt=at(closed) if state == "MERGED" else None,
            closedAt=at(closed) if state != "OPEN" else None,
            mergeCommit=dict(oid=sha) if state == "MERGED" else None,
            reviews=[dict(state=s, submittedAt=at(t)) for s, t in reviews],
            **extra,
        )

    def squash(self, name, when):
        """A squash commit carries the change but not the branch commits."""
        return self.commit("Squash " + name, when)

    def test_squash_and_reviews(self):
        self.branch("feat/a", at("02:00"))
        self.branch("feat/b", at("02:00"))
        for i, name in enumerate(("feat/a", "feat/b")):
            self.codex(name, (f"t{i}", "01:00", "02:00", 1, 0, 1))
        landed = self.squash("feat/a", at("05:00"))
        self.collect()
        self.assertEqual(self.states, {"feat/a": "open", "feat/b": "open"})
        reviews = [("CHANGES_REQUESTED", "03:00"), ("APPROVED", "04:00"),
                   ("APPROVED", "04:10"), ("COMMENTED", "04:20")]  # fmt: skip
        result = self.collect(
            [
                self.export("feat/a", sha=landed, reviews=reviews),
                self.export("feat/b", state="CLOSED"),
                self.export("feat/b", isCrossRepository=True),
            ]
        )
        self.assertEqual(self.states, {"feat/a": "published", "feat/b": "discarded"})
        versions = [r["version"] for r in self.rows if r["type"] == "published"]
        self.assertEqual(versions, [landed])
        self.assertEqual(result["returned_items"], 1)
        self.assertEqual(result["median_after_approval_s"], 3600)

    def test_merge_must_reach_the_base(self):
        self.branch("feat/a", at("02:00"))
        self.git("switch", "-q", "-c", "staging")
        staged = self.squash("feat/a", at("05:00"))
        self.git("switch", "-q", "main")
        self.codex("feat/a", ("t1", "01:00", "02:00", 1, 0, 1))
        self.collect([self.export("feat/a", sha=staged)])
        self.assertEqual(self.states, {"feat/a": "open"})
        self.assertEqual(self.counts["pull_requests_outside_base"], 1)
        for unknown in ("f" * 40, "private/project", None):
            self.collect([self.export("feat/a", sha=unknown)])
            self.assertEqual(self.states, {})
            self.assertEqual(self.counts["pull_requests_unverified"], 1)
        # The delivery happens when staging itself lands.
        landed = self.merge("staging", at("08:00"))
        self.collect([self.export("feat/a", sha=staged)])
        self.assertEqual(self.states, {"feat/a": "published"})
        self.assertEqual(self.rows[-1]["version"], landed)

    def test_reused_name(self):
        self.codex("feat/a", ("t1", "03:00", "04:00", 1, 0, 1))
        old = self.export("feat/a")
        for k, day in (("createdAt", "01"), ("mergedAt", "02"), ("closedAt", "02")):
            old[k] = f"2025-11-{day}T00:00:00Z"
        self.collect([old, self.export("feat/a", state="OPEN")])
        self.assertEqual(self.states, {"feat/a": "open"})
        self.assertEqual(self.rows[0]["at"], stamp(at("02:00")).isoformat())
        self.assertEqual(self.counts["pull_requests_of_earlier_work"], 1)

    def test_replaced_and_foreign_requests(self):
        self.branch("feat/a", at("02:00"))
        self.codex("feat/a", ("t1", "01:00", "02:00", 1, 0, 1))
        landed = self.squash("feat/a", at("06:00"))
        closed = self.export("feat/a", state="CLOSED", closed="03:00")
        merged = self.export("feat/a", sha=landed, closed="06:00")
        self.collect([closed, merged])
        self.assertEqual(self.states, {"feat/a": "published"})
        # Closing a request to another branch says nothing about this one.
        for other in ("staging", None):
            self.collect([dict(closed, baseRefName=other)])
            self.assertEqual(self.states, {"feat/a": "open"})
        self.collect([dict(closed, baseRefName="main")])
        self.assertEqual(self.states, {"feat/a": "discarded"})
        # Work after the closure keeps the item open.
        self.codex("feat/a", ("t2", "04:00", "05:00", 1, 0, 1))
        self.collect([closed])
        self.assertEqual(self.states, {"feat/a": "open"})

    def test_reviews_in_the_same_second(self):
        self.codex("feat/a", ("t1", "01:00", "02:00", 1, 0, 1))
        states = "APPROVED", "CHANGES_REQUESTED", "APPROVED"
        for n, expected in ((1, "approved"), (2, "open"), (3, "approved")):
            reviews = [(name, "03:00") for name in states[:n]]
            self.collect([self.export("feat/a", state="OPEN", reviews=reviews)])
            self.assertEqual(self.states, {"feat/a": expected})

    def test_unknown_export(self):
        self.codex("feat/a", ("t1", "01:00", "02:00", 1, 0, 1))
        with self.assertRaises(ValueError):
            self.collect([{"state": "merged"}])


class OtherCopyOfTheBase(Workspace):
    """The local and the remote base can receive the same work at different times."""

    def setUp(self):
        super().setUp()
        self.git("switch", "-q", "-c", "feat/a")
        self.first = self.commit("a", at("02:00"))
        self.git("switch", "-q", "-c", "feat/b")
        self.second = self.commit("b", at("03:00"))
        self.git("switch", "-q", "main")
        self.git("remote", "add", "origin", "https://example.test/owner/repo")
        self.codex("feat/a", ("t1", "01:00", "02:00", 1, 0, 1))
        self.start = self.git("rev-parse", "main")

    def move(self, ref, sha, when):
        self.git("update-ref", "--create-reflog", ref, sha, when=when)

    def test_the_chosen_base_dates_its_own_deliveries(self):
        local, remote = "refs/heads/main", "refs/remotes/origin/main"
        for chosen, other, base in (
            (remote, local, "origin/main"),
            (local, remote, "main"),
        ):
            for ref in (local, remote):
                self.move(ref, self.start, at("00:10"))
            self.move(other, self.second, at("04:00"))
            self.move(chosen, self.first, at("08:00"))
            self.collect(base=base)
            self.assertEqual(self.states, {"feat/a": "published"})
            last = [r["at"] for r in self.rows if r["type"] == "published"]
            self.assertEqual(last, [stamp(at("08:00")).isoformat()], base)


class Delivery(Workspace):
    def test_output_is_opaque(self):
        self.branch("feat/customer-name", at("02:00"))
        self.git("branch", "release/secret-client", "main")
        self.codex("feat/customer-name", ("t1", "01:00", "02:00", 1, 0, 1))
        rows = [
            self.said("01:00", "private words", branch="feat/customer-name"),
            self.answer("01:10", "r1", branch="feat/customer-name"),
        ]
        rows[1]["message"]["model"] = "arn:aws:bedrock:eu-1:123456789012:profile/secret"
        rows[1]["effort"] = "secret-effort"
        self.save("claude/projects/p", rows)
        aliases = "gpt-4o-secret-project", "gpt-acme-payroll-prod", "claude"
        for i, name in enumerate(aliases):
            rows = [json.loads(json.dumps(r)) for r in rows]
            rows[1]["message"].update(model=name, id=f"m{i}")
            self.save("claude/projects/p", rows)
        self.collect(base="release/secret-client")
        text = json.dumps([self.rows, self.coverage])
        private = (
            "customer",
            "secret",
            "private words",
            "123456789012",
            "payroll",
            str(self.root),
        )
        for word in private:
            self.assertNotIn(word, text)
        self.assertIn("gpt-1", text)
        # The private key still explains every hidden name.
        self.assertEqual(self.key["base"], "release/secret-client")
        self.assertEqual(len(self.key["models"]), 3)
        self.assertIn(aliases[0], self.key["models"].values())

    def test_command_and_report(self):
        self.branch("feat/a", at("02:00"))
        self.codex("feat/a", ("t1", "01:00", "02:00", 1, 0, 1))
        out = self.root / "out"
        p = self.command()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue(json_lines((out / "events.jsonl").read_bytes()))
        self.assertIn("collect is experimental", p.stdout)
        printed = shlex.split(p.stdout.split("Next:\n")[1])
        # Controls must come from elsewhere, never from this collection.
        for control in ("--starts", "--expected", "--selection"):
            self.assertNotIn(control, printed)
        p = subprocess.run([sys.executable, *printed[1:]], capture_output=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue((out / "report" / "report.html").is_file())
        self.assertIn("new output directory", self.command().stderr)

    def test_slow_git_stops_the_run_and_says_so(self):
        self.codex("feat/a", ("t1", "01:00", "02:00", 1, 0, 1))
        code = "import sys; sys.path.insert(0, sys.argv.pop(1)); import common, flow;"
        code += "common.GIT_LIMIT = 1e-6; flow.main()"
        out = self.root / "out"
        command = [sys.executable, "-c", code, str(SKILL / "scripts"), "collect"]
        command += [str(self.repo), "--out", str(out)]
        p = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(p.returncode, 2)
        self.assertIn("git did not answer in", p.stderr)
        self.assertFalse(out.exists())

    def test_sources_stay_untouched(self):
        self.codex("feat/a", ("t1", "01:00", "02:00", 1, 0, 1))
        inside = self.repo / "x", self.root / "codex/sessions/x", self.root / "claude/x"
        for out in inside:
            self.assertIn("outside the repository", self.command(out=out).stderr)
            self.assertFalse(out.exists())
        # Neither do the places a linked worktree or a linked log folder resolve to.
        self.git("worktree", "add", "-q", str(self.root / "tree"), "feat/a")
        shutil.move(self.root / "codex/sessions", self.root / "moved")
        (self.root / "codex/sessions").symlink_to(self.root / "moved")
        source, self.repo = self.repo, self.root / "tree"
        for out in (source / ".git/x", self.root / "moved/x"):
            self.assertIn("outside the repository", self.command(out=out).stderr)
            self.assertFalse(out.exists())

    def test_nothing_linked_still_explains_why(self):
        self.codex("main", ("t1", "01:00", "02:00", 1, 0, 1))
        self.codex(None, ("t2", "01:00", "02:00", 1, 0, 1))
        p = self.command()
        self.assertEqual(p.returncode, 2)
        self.assertIn("coverage.json", p.stderr)
        self.assertNotIn("Next:", p.stdout)
        files = sorted(f.name for f in (self.root / "out").iterdir())
        self.assertEqual(files, ["coverage.json", "private-key.json"])
        counts = json.loads((self.root / "out" / "coverage.json").read_text())["counts"]
        self.assertEqual(
            (counts["turns_on_base"], counts["turns_without_branch"]), (1, 1)
        )

    def test_repository_mode_reads_git(self):
        (self.repo / "AGENTS.md").write_text("rules", encoding="utf-8")
        self.git("add", "AGENTS.md")
        self.commit("rules", at("01:00"))
        found = sources.repository(self.repo)[1]
        self.assertEqual((found["scanned"], found["matched"]), (1, 1))


if __name__ == "__main__":
    unittest.main()
