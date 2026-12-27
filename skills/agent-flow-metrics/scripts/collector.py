"""Turn local agent sessions and Git history into v1 events. Nothing is sent anywhere.

One item is one branch with agent work, or every branch that names the same item. One
attempt is one agent turn. A delivery needs proof: a commit this machine recorded as made
on the branch, a merge that names the branch or a pull request. Whatever cannot be linked
is counted in the coverage, never guessed.
"""

import json
import re
import shutil
import subprocess
from collections import Counter, defaultdict
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from functools import cache
from pathlib import Path

import events
import timeline
from common import VERSION, check, count, digest, git, json_lines, loads, read, stamp

CLASSES = {
    "feat": "feature",
    "feature": "feature",
    "fix": "fix",
    "bugfix": "fix",
    "hotfix": "fix",
    "docs": "docs",
    "chore": "chore",
    "refactor": "refactor",
    "test": "test",
    "perf": "perf",
}
# Items already active this long before the window have an unknown start.
LOOKBACK = timedelta(days=14)
# Clocks of different machines can disagree this much.
SKEW = timedelta(minutes=5)
FIELDS = ("input_tokens", "cached_input_tokens", "output_tokens")
CLAUDE_FIELDS = (
    "input_tokens",
    "cache_creation_input_tokens",
    "cache_read_input_tokens",
    "output_tokens",
)
EFFORTS = {"none", "minimal", "low", "medium", "high", "xhigh", "max"}
# A name with any other word can be a private alias, deployment or account identifier.
PUBLIC_MODEL = re.compile(
    r"(claude|gpt|codex|gemini|o\d)"
    r"([.-]((20\d{6}|\d{1,4})([.]\d{1,3})*[a-z]?|opus|sonnet|haiku|fable|instant|mini|nano|pro|max"
    r"|flash|lite|turbo|ultra|codex|spark|astra|sol|luna|terra|preview|latest|exp"
    r"|thinking|fast|auto|review|oss))*"
)
# What Git writes in the record of a folder and in the message of a revert.
SWITCH = re.compile(r"checkout: moving from (\S+) to (\S+)$")
RENAME = re.compile(r"Branch: renamed refs/heads/(\S+) to refs/heads/(\S+)$")
REBASE = re.compile(r"(?:rebase|pull)\b[^:]*\(start\): ")
RETURN = re.compile(
    r"(?:rebase|pull)\b[^:()]*(?:\((?:finish|abort)\)|finished)?"
    r": (?:returning to refs/heads/|checkout )(\S+)$"
)
REBASED = re.compile(r"[^:]*\(finish\): refs/heads/\S+ onto ([0-9a-f]{40,64})$")
CREATED = re.compile(
    r"@\{([^}]+)\} (?:branch: Created from|commit \(initial\)|fetch\b.*: storing )"
)
REVERT = re.compile(
    r"This reverts commit ([0-9a-f]{40,64})\b"
    r"(?:, reversing\s+changes made to ([0-9a-f]{40,64})\b)?"
)
MERGE_TITLE = re.compile(
    r"Merge (?:pull request #\d+ from (?P<owner>[^/\s]+)/|branch '"
    r"|remote-tracking branch '(?P<remote>[^/\s']+)/)(?P<name>[^\s']+)"
)
# Git shows that a folder changed branch, but not between which ones.
UNCLEAR = object()
COMMANDS = ("<command-", "<local-command-", "<bash-")
ODD = (AttributeError, KeyError, OverflowError, TypeError, ValueError)


def opaque(prefix, *parts):
    # A log can carry text that UTF-8 rejects. It still needs a stable name.
    return prefix + digest("\0".join(parts).encode("utf-8", "surrogatepass"))[:16]


def word(value):
    """Text that can be written again, or None."""
    if not isinstance(value, str) or re.search("[\ud800-\udfff]", value):
        return None
    return value


def moment(value):
    try:
        return stamp(value)
    except (ValueError, OverflowError):
        return None


@contextmanager
def stream(path):
    if path.suffix != ".zst":
        with path.open("rb") as f:
            yield f
        return
    try:
        from compression import zstd
    except ImportError:
        tool = shutil.which("zstd")
        if not tool:
            raise OSError("No zstd support") from None
        with subprocess.Popen(
            [tool, "-dcq", "--", str(path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        ) as p:
            yield p.stdout
            if p.stdout.read(1):
                p.kill()  # The caller stopped early.
            elif p.wait():
                raise OSError("Damaged archive") from None
        return
    try:
        with zstd.open(path, "rb") as f:
            yield f
    except (zstd.ZstdError, EOFError):
        raise OSError("Damaged archive") from None


def turns_in(lines, parser, stats):
    """Feed a log to its parser. An odd record costs its turn the token count, no more."""
    found = []
    for line in lines:
        if parser.skips(line[:200]):
            continue
        try:
            row = json.loads(line)
            if isinstance(row, dict):
                found += parser.feed(row)
        except (*ODD, RecursionError):
            stats["unreadable_lines"] += bool(line.strip())
            parser.spoil()
    return found + parser.close()


class Codex:
    """Pair turn starts and ends. Token totals are cumulative within a session."""

    def __init__(self, stats, owns):
        self.stats, self.owns = stats, owns
        self.meta = self.turn = self.total = None
        self.ours, self.lost = True, False

    def skips(self, head):
        if b'"type":"response_item"' in head:
            return True
        return not self.ours and b'"session_meta"' not in head

    def spoil(self):
        # The next turn opens with the last reading of this one, which may be the
        # line that was lost.
        self.lost = True
        if self.turn:
            self.turn.update(measured=False, damaged=True)

    def close(self):
        turn, self.turn = self.turn, None
        if not turn:
            return []
        used = turn.pop("used")
        # A copy without a usable count can still show that another one is short.
        turn["reached"] = sum(self.total.values()) if self.total else 0
        cached = used["cached_input_tokens"]
        if turn.pop("measured") and cached <= used["input_tokens"]:
            turn["usage"] = {
                "input": used["input_tokens"] - cached,
                "output": used["output_tokens"],
                "cache_read": cached,
            }
            # The session total before the turn. Copies of a turn share it.
            turn["base"] = [self.total[k] - used[k] for k in FIELDS]
        return [turn]

    def feed(self, d):
        p = d.get("payload")
        if not isinstance(p, dict):
            return []
        kind, sub, t = d.get("type"), p.get("type"), moment(d.get("timestamp"))
        if kind == "session_meta":
            return self.header(p)
        if not self.ours:
            return []
        if sub == "task_started":
            return self.start(p, t)
        if sub == "token_count":
            if isinstance(p.get("info"), dict):
                self.read(p["info"], t)
        elif self.turn is None:
            return []
        elif kind == "turn_context":
            turn, policy = self.turn, p.get("sandbox_policy")
            turn["planned_model"] = word(p.get("model"))
            turn["efforts"].add(word(p.get("effort")))
            if isinstance(policy, dict) and policy.get("type"):
                locked = policy["type"] == "read-only"
                turn["phase"] = "read-only" if locked else "writable"
        elif kind == "token_usage_record":
            self.turn["models"].add(word(p.get("model")))
        elif sub == "error":
            self.turn["error"] = True
        elif sub in ("task_complete", "turn_aborted") and t:
            if "codex:" + str(p.get("turn_id")) != self.turn["id"]:
                return []
            silent = self.turn.get("error") and not p.get("last_agent_message")
            stopped = sub == "turn_aborted"
            status = "cancelled" if stopped else "failed" if silent else "ok"
            self.turn.update(end=t, status=status, sure=True)
            return self.close()
        return []

    def header(self, p):
        # A forked session repeats the header of its parent.
        known = self.meta or {}
        name = word(p.get("id"))
        if name and name in (known.get("id"), known.get("forked_from_id")):
            return []
        done = self.close()
        self.meta, self.total, self.lost = p, None, False
        self.place = p.get("git") if isinstance(p.get("git"), dict) else {}
        verdict = self.owns(word(p.get("cwd")))
        self.stats["sessions_" + verdict] += 1
        self.ours = verdict in ("linked", "folder_gone")
        self.began = moment(p.get("timestamp"))
        source = p.get("source")
        helper = source.get("subagent") if isinstance(source, dict) else None
        self.role = "subagent" if helper else "session"
        if isinstance(helper, dict) and helper.get("other") == "guardian":
            self.role = "guardian"
        return done

    def start(self, p, t):
        done = self.close()
        # Copied history is stamped again but keeps its original start.
        first = p.get("started_at")
        if self.meta and self.began and type(first) in (int, float):
            if first < self.began.timestamp() - 1:
                self.stats["turns_copied"] += 1
                return done
        if not t or not self.meta:
            self.stats["unreadable_lines"] += 1
            return done
        branch = word(self.place.get("branch"))
        turn = dict(
            id="codex:" + str(p["turn_id"]) if p.get("turn_id") else None,
            provider="openai",
            role=self.role,
            start=t,
            stays={(word(self.meta.get("cwd")), t, None, ((t, branch, branch),))},
            models=set(),
            efforts=set(),
        )
        if not turn["id"]:
            return [*done, turn]
        self.turn = dict(turn, used=Counter(), measured=None)
        return done

    def read(self, info, t):
        """Add the latest request, when the running total confirms it."""
        try:
            now, last = (
                {k: count(info[s][k]) for k in FIELDS}
                for s in ("total_token_usage", "last_token_usage")
            )
        except ODD:
            self.total = None
            self.spoil()
            return
        before, self.total = self.total, now
        step = last
        if before == now:
            # The same reading again. It proves that none was lost, and counts nothing.
            self.lost = False
            if self.turn:
                self.turn["read"] = t or self.turn["start"]
            return
        if before is None:
            # A file that holds an earlier total lost its beginning.
            step = last if last == now else None
        elif now != last and any(now[k] - before[k] != last[k] for k in FIELDS):
            step = None
        if self.lost:
            step = None
        self.lost = False
        if not self.turn:
            return
        self.turn["read"] = t or self.turn["start"]
        if step is None:
            self.turn["measured"] = False
        else:
            self.turn["used"].update(step)
            self.turn["measured"] = self.turn["measured"] is not False


def prompt_text(message):
    """First text and whether the record only returns tool results."""
    body = message.get("content")
    if isinstance(body, str):
        return body, []
    blocks = [b for b in body or [] if isinstance(b, dict)]
    done = [b.get("tool_use_id") for b in blocks if b.get("type") == "tool_result"]
    text = next((b.get("text") for b in blocks if b.get("type") == "text"), None)
    return text if text is not None else (None if done else ""), done


def agreed(a, b):
    """Two readings of one message. Only the output grows while it is written."""
    if a is None or b is None:
        return b if a is None else a
    return max(a, b) if a and b and a[:3] == b[:3] else ()


class Claude:
    """Group records between prompts. The same message can span several records."""

    def __init__(self, stats, helper, cut):
        self.stats, self.role = stats, "subagent" if helper else "session"
        self.cut, self.lost, self.named = cut, False, False
        self.turn = self.asked = self.home = self.branch = None

    def visit(self, d, t):
        """Note the folder of a record. The turn is there until it is seen elsewhere.

        The session keeps writing the branch it started on after moving elsewhere, so
        that name is trusted only in the folder where the session read it.
        """
        stays = self.turn["stays"]
        cwd, said = word(d.get("cwd")), word(d.get("gitBranch"))
        names = None
        if cwd or not stays:
            if said != self.branch:
                self.branch, self.home = said, cwd
            names = said if cwd == self.home else None, said
        else:
            cwd = stays[-1][0]
            if said and said != self.branch:
                names = said, said
        if stays:
            t = max(t or stays[-1][2], stays[-1][2])
            stays[-1][2] = t
        if not stays or stays[-1][0] != cwd:
            stays.append([cwd, t, t, []])
        read = stays[-1][3]
        if names and (not read or read[-1][1:] != names):
            read.append((t, *names))

    def late(self, t):
        """Work after the cutoff shows only that the turn went on."""
        return bool(t and t > self.cut)

    def skips(self, head):
        return False

    def spoil(self):
        # The line may have been the next prompt, which would join two turns.
        self.lost = True
        if self.turn:
            self.turn["messages"][len(self.turn["messages"])] = None
            self.turn["damaged"] = True

    def close(self, sure=False):
        turn, self.turn = self.turn, None
        if not turn:
            return []
        turn["stays"] = {(*stay, tuple(read)) for *stay, read in turn["stays"]}
        seen = max(stay[2] for stay in turn["stays"])
        if "end" not in turn:
            # Nothing followed this prompt. It is evidence of a request, not of work.
            return [dict(turn, unanswered=True)]
        waiting = bool(turn.pop("pending")) | turn.pop("returned")
        waiting &= turn.get("status") != "cancelled"
        if waiting:
            turn["read"] = max(turn.pop("end"), seen)
        turn.setdefault("status", "ok")
        return [dict(turn, sure=sure and not waiting and not turn.get("damaged"))]

    def open(self, d, t, asked=None):
        name = d.get("uuid") or t.isoformat()
        self.named = False
        self.turn = dict(
            id=f"claude:{name}",
            provider="anthropic",
            role=self.role,
            start=asked or t,
            stays=[],
            messages={},
            models=set(),
            efforts=set(),
            pending=set(),
            returned=False,
        )
        self.visit(d, self.turn["start"])
        self.asked = None

    def feed(self, d):
        kind, m, t = d.get("type"), d.get("message"), moment(d.get("timestamp"))
        if kind not in ("user", "assistant") or not isinstance(m, dict):
            return []
        if kind == "user":
            return self.prompt(d, m, t)
        check(t, "Undated answer")
        if self.turn is None:
            self.open(d, t, self.asked)
            self.turn["damaged"] = self.lost
        turn, key = self.turn, word(m.get("id"))
        if key and not self.named:
            turn["id"], self.named = "claude:" + key, True
        turn["returned"] = False
        turn["end"] = max(t, turn.get("end", t))
        late = self.late(t)
        self.visit(d, t)
        if d.get("isApiErrorMessage"):
            turn["status"] = "failed"
        else:
            turn.pop("status", None)
        body = m.get("content")
        for block in body if isinstance(body, list) else []:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                turn["pending"].add(word(block.get("id")))
                if block.get("name") in ("Edit", "Write", "NotebookEdit") and not late:
                    turn["phase"] = "writable"
        if m.get("model") == "<synthetic>":
            return []
        if not late:
            turn["models"].add(word(m.get("model")))
            turn["efforts"].add(word(d.get("effort")))
        try:
            values = tuple(count(m["usage"][k]) for k in CLAUDE_FIELDS)
        except ODD:
            values = None
        if late:
            values = None
        if not key:
            key, values = t.isoformat(), None
        known = turn["messages"].get(key, values)
        turn["messages"][key] = agreed(known, values)
        return []

    def prompt(self, d, m, t):
        text, done = prompt_text(m)
        turn = self.turn
        if turn and turn["pending"] & set(done):
            turn["pending"] -= set(done)
            turn["returned"] = True
            self.visit(d, t)
            if self.late(t):
                turn["end"] = t
        if text is None:
            return []
        if text.startswith("[Request interrupted by user"):
            if turn and t:
                self.visit(d, t)
                turn.update(status="cancelled", end=t)
            return self.close(sure=True)
        if d.get("isMeta") or d.get("isCompactSummary"):
            self.asked = self.asked or t
            return []
        # A message queued while tools run belongs to the current turn.
        if turn and (turn["pending"] or turn["returned"]):
            return []
        closed = self.close(sure=True)
        self.asked, self.lost = t, False
        if not t:
            self.stats["unreadable_lines"] += 1
        elif not text.startswith(COMMANDS):
            self.open(d, t)
        return closed


def merge(copies):
    """One turn out of its copies, whatever their order.

    Those that saw it end decide. Then the furthest of those without a damaged line.
    """

    def reach(t):
        # At equal times, a call without its result came after the text.
        return t.get("end") or t.get("read") or t["start"], "end" not in t

    whole = [t for t in copies if not t.get("damaged")]
    sure = [t for t in copies if t.get("sure")]
    pool = [t for t in whole if t.get("sure")] or sure or whole or copies
    ties = "status", "phase", "planned_model"
    best = dict(max(pool, key=lambda t: (reach(t), *(t.get(k) or "" for k in ties))))
    ended, furthest = "end" in best, [t for t in pool if reach(t) == reach(best)]
    # A damaged copy that goes further may hold the rest of this turn or the next one.
    doubt = not sure and any(reach(t)[0] > reach(best)[0] for t in copies)
    if doubt or not ended:
        best["read"] = reach(best)[0]
        best.pop("end", None)
    best["start"] = min(t["start"] for t in pool)
    for k in ("stays", "models", "efforts"):
        best[k] = set().union(*(t[k] for t in pool))
    # A copy that stopped earlier cannot supply a count that the furthest one lacks.
    if any("usage" in t for t in furthest) and not doubt:
        read = [t for t in (furthest if ended else pool) if "usage" in t]
        top = max(read, key=lambda t: sum(t["usage"].values()))
        # While a turn runs, its count only grows, from the same session total. Other
        # differences prove nothing.
        short = any(t.get("reached", 0) > top.get("reached", 0) for t in pool)
        agree = not short and all(
            t["usage"] == top["usage"]
            and (ended or t.get("base") == top.get("base"))
            or not ended
            and t.get("base") == top.get("base")
            and all(t["usage"][k] <= v for k, v in top["usage"].items())
            for t in read
        )
        best["usage"] = top["usage"] if agree else {}
    else:
        best.pop("usage", None)
    if "messages" in best:
        # Every copy can show that a reading was not the last one.
        names = {k for t in pool for k in t["messages"]}
        both = {None: None} if doubt else {}
        for t in copies:
            for k in names & set(t.get("messages", ())):
                v = t["messages"][k]
                both[k] = agreed(both[k], v) if k in both else v
        best["messages"] = both
    return best


def settle(turns, stats):
    """Count every Claude message once, in the first turn that carries it."""
    claimed, final = set(), {}
    for t in turns:
        # A copy can show that a reading was not the last one. It cannot supply the
        # rest, which may come from another branch or from after the cutoff.
        for k, v in t.get("messages", {}).items():
            final[k] = agreed(final[k], v) if k in final else v

    def order(t):
        # Of two copies of one prompt, the fuller one comes first.
        return t["start"], -len(read(t.get("messages", {}))), t["id"] or ""

    def genuine(messages):
        # A line that could not be read takes a number instead of a name.
        return [k for k in messages if isinstance(k, str)]

    def read(messages):
        # One from after the cutoff has a name and no value.
        return [k for k in genuine(messages) if messages[k] is not None]

    for t in sorted(turns, key=order):
        if "messages" in t:
            carried = t.pop("messages")
            fresh = {
                k: v if v == final[k] else ()
                for k, v in carried.items()
                if k not in claimed
            }
            shared = claimed & set(genuine(carried))
            if shared and not set(read(carried)) - claimed:
                stats["turns_copied"] += 1
                continue
            claimed.update(genuine(fresh))
            if fresh and all(fresh.values()):
                new, wrote, cached, out = map(sum, zip(*fresh.values()))
                t["usage"] = {
                    "input": new + wrote,
                    "output": out,
                    "cache_read": cached,
                    "cache_write": wrote,
                }
        if not t.get("usage"):
            t.pop("usage", None)
        yield t


class Repository:
    """History of the base, and what proves that a branch reached it."""

    def __init__(self, path, base, cut):
        check((path / ".git").exists(), "Use the repository root")
        self.path, self.cut = path.resolve(), cut
        shallow = self.git("rev-parse", "--is-shallow-repository").strip()
        check(shallow == "false", "Fetch the full history first")
        self.common = self.shared(self.path)
        self.places, self.checkouts = {}, {}
        refs = {}
        for line in self.lines(
            "for-each-ref",
            "--format=%(objectname) %(refname)",
            "refs/heads",
            "refs/remotes",
        ):
            sha, ref = line.split(" ", 1)
            refs[ref] = sha
        check(refs, "The repository has no commits on a branch yet")
        remotes = sorted(self.lines("remote"), key=len, reverse=True)

        def split(ref):
            """Remote, if any, and branch name."""
            if ref.startswith("refs/heads/"):
                return None, ref[11:]
            rest = ref[13:]
            known = next((r for r in remotes if rest.startswith(r + "/")), None)
            remote = known or rest.split("/", 1)[0]
            return remote, rest[len(remote) + 1 :]

        if base:
            names = ["refs/heads/" + base, "refs/remotes/" + base]
        else:
            names = [self.quiet("symbolic-ref", "-q", "refs/remotes/origin/HEAD")]
            names += ["refs/heads/main", "refs/heads/master"]
        chosen = next((n for n in names if n in refs), None)
        check(chosen, "Name the delivery branch with --base")
        self.remote, self.base = split(chosen)
        if not self.remote:
            known = "origin" in remotes or not remotes
            self.remote = "origin" if known else remotes[0]
        self.tips = defaultdict(set)
        for ref, sha in refs.items():
            source, name = split(ref)
            if source in (None, self.remote) and name not in (self.base, "HEAD"):
                self.tips[name].add(sha)
        self.read_history(chosen, refs[chosen])
        self.read_titles()

    def read_history(self, ref, tip):
        self.parents, self.when = {}, {}
        for line in self.lines(
            "log", "--all", "--reflog", "--format=%H %ct %P", tip, "--"
        ):
            sha, at, *up = line.split()
            self.parents[sha] = up
            self.when[sha] = datetime.fromtimestamp(int(at), timezone.utc)
        chain, self.landed, self.jumped, self.since = self.follow(ref, tip)
        while chain and self.when[chain[-1]] > self.cut:
            chain.pop()
        check(chain, "The base has no commits before the cutoff")
        self.tip, self.root = chain[-1], chain[0]
        self.chain, self.order = chain, {sha: i for i, sha in enumerate(chain)}
        # A commit cannot land before its parent. Small clock differences are absorbed.
        # Larger ones leave both dates in doubt.
        self.dated, self.doubtful = {self.root: self.when[self.root]}, set()
        for old, new in zip(chain, chain[1:]):
            before, at = self.dated[old], self.when[new]
            if at < before - SKEW:
                self.doubtful |= {old, new}
            self.dated[new] = max(at, before) if at >= before - SKEW else at
        self.landed = {s: top for s, top in self.landed.items() if top in self.order}
        # The other copy of the base, local or remote, has a record of its own.
        names = "refs/heads/" + self.base, f"refs/remotes/{self.remote}/{self.base}"
        self.elsewhere = {}
        for name in names:
            if name != ref:
                self.elsewhere.update(self.follow(name)[3])

    def brought(self, tip, known=()):
        """Commits a tip holds beyond the known ones."""
        found, todo = set(), [tip]
        while todo:
            sha = todo.pop()
            if sha not in known and sha not in found:
                found.add(sha)
                todo += self.parents[sha]
        return found

    def built_on(self, last, fresh):
        """Those of the fresh commits that contain the last state."""
        children, found, todo = defaultdict(list), set(), [last]
        for sha in fresh:
            for up in self.parents[sha]:
                children[up].append(sha)
        while todo:
            new = [s for s in children[todo.pop()] if s not in found]
            found.update(new)
            todo += new
        return found

    def follow(self, ref, tip=None):
        """Every state a branch is known to have had, oldest first.

        Its own log keeps tips that a later fast-forward took off the first-parent
        line. Also returns the state that brought each commit, the states written
        elsewhere before the branch moved to them, and which move brought each commit,
        with its date.
        """
        tips = []
        log = self.quiet("log", "-g", "--date=iso-strict", "--format=%H %gd", ref, "--")
        for line in reversed(log.split("\n")):
            sha, _, place = line.partition(" ")
            if sha in self.parents:
                tips.append((sha, moment(place[place.rfind("@{") + 2 : -1])))
        if tip:
            tips.append((tip, None))
        states, landed, jumped, since = [], {}, set(), {}
        for move in enumerate(tips):
            sha = move[1][0]
            last = states[-1] if states else None
            if sha == last:
                continue
            fresh = self.brought(sha, landed)
            after = self.built_on(last, fresh) if last else fresh
            if sha not in after:
                # Moved back or rewritten. What it lost never counted.
                held = self.brought(sha)
                since = {s: since[s] for s in held if s in since}
                while states and states[-1] not in held:
                    states.pop()
                last, kept = states[-1] if states else None, set(states)
                landed = {s: top for s, top in landed.items() if top in kept}
                fresh = self.brought(sha, landed)
                after = self.built_on(last, fresh) if last else fresh
            for new in fresh:
                since.setdefault(new, move)
            line, up = [], sha
            while up in after:
                line.append(up)
                up = next(iter(self.parents[up]), None)
            jumped.difference_update(line)
            if line and up != last:
                jumped.add(line[-1])
            for top in reversed(line):
                states.append(top)
                landed.update(dict.fromkeys(self.brought(top, landed), top))
        return states, landed, jumped, since

    def arrived(self, sha):
        """When the base got a commit. None when only its writing is dated."""
        top = self.landed[sha]
        if top != sha and top not in self.jumped:
            return self.dated[top]
        # The base moved to work written elsewhere. Only its log dates that.
        at = self.move(sha)[1][1]
        return at if at and at >= self.when[top] - SKEW else None

    def move(self, sha):
        """The move of the base that brought a commit: its number, target and date.

        The other copy of the base helps when the chosen one has no log.
        """
        own = self.since[sha]
        return own if own[1][1] else self.elsewhere.get(sha, own)

    def read_titles(self):
        """Merges that name a branch of this repository, not of a fork."""
        url = self.quiet("remote", "get-url", self.remote)
        owner = re.search(r"[:/]([^/:]+)/[^/:]+/?$", url)
        self.titled = defaultdict(set)
        for line in self.lines("log", "--merges", "--format=%P %s", self.tip, "--"):
            title = MERGE_TITLE.search(line)
            if not title or title["name"] == self.base:
                continue
            # Without a known owner, a title that names one proves nothing.
            forked = title["owner"] and not (owner and title["owner"] == owner[1])
            if not forked and title["remote"] in (None, self.remote):
                self.titled[title["name"]].add(line.split(" ", 2)[1])
        # The usual title of a squash merge names a request, never the branch.
        self.squashed = {
            line.split(" ", 1)[0]
            for line in self.lines(
                "log", "--no-merges", "--format=%H %s", self.tip, "--"
            )
            if re.search(r"\(#\d+\)$", line) and line.split(" ", 1)[0] in self.order
        }

    def git(self, *args):
        return git(self.path, *args).decode("utf-8", "replace")

    def lines(self, *args):
        return [line for line in self.git(*args).split("\n") if line]

    def quiet(self, *args):
        try:
            return self.git(*args).strip()
        except ValueError:
            return ""

    def shared(self, path):
        where = git(path, "rev-parse", "--path-format=absolute", "--git-common-dir")
        return where.decode().strip()

    def owns(self, cwd):
        """Worktrees share one Git folder. A separate clone has its own branches."""
        if not cwd or not cwd.startswith("/"):
            return "folder_unknown"
        if cwd not in self.places:
            self.places[cwd] = self.locate(Path(cwd))
        return self.places[cwd]

    def locate(self, path):
        if not path.is_dir():
            # Only a folder that was inside the repository can still be told apart.
            return "linked" if path.is_relative_to(self.path) else "folder_gone"
        try:
            if self.shared(path) == self.common:
                return "linked"
            roots = git(path, "rev-list", "--max-parents=0", "HEAD", "--")
            if self.root in roots.decode().split():
                return "other_clone"
        except ValueError:
            pass
        return "other_repository"

    def opened(self, cwd, start, end, read):
        """Branches a folder had open in an interval, None when detached.

        Where Git has no record, the branches that the session read at that time stand
        in. Where the record is unclear, only those that Git names too.
        """
        if cwd not in self.checkouts:
            self.checkouts[cwd] = self.switches(Path(cwd))
        spans = self.checkouts[cwd]

        def said(since, until):
            early = [name for at, name in read if at < since][-1:]
            exact = [name for at, name in read if at == since]
            return {
                *(exact or early),
                *(name for at, name in read if since < at < until),
            }

        found, filled = set(), set()
        after = end + timedelta(microseconds=1)
        if not spans or spans[0][0] > start:
            filled |= said(start, min([after, *(span[0] for span in spans[:1])]))
        for i, (since, name, names) in enumerate(spans):
            until = spans[i + 1][0] if i + 1 < len(spans) else after
            if since <= end and until > start:
                if name is not UNCLEAR:
                    found.add(name)
                else:
                    stated = said(max(since, start), min(until, after))
                    filled |= (stated if names is None else stated & names) or {UNCLEAR}
        return found, filled

    def switches(self, cwd):
        """Since when a folder had each branch open, or the names it may have had.

        A switch notes the name it was given, even when it detaches there, and the
        branch it left. A rebase or a new root can change the branch without a switch.
        An interval is sure when what Git wrote at both ends agrees.
        """
        form = "--format=%H%x00%gd%x00%gs"
        try:
            log = git(cwd, "log", "-g", "--date=iso-strict", form, "HEAD")
        except (OSError, ValueError):
            return []
        spans, renames, rebasing = [], [], None

        def begin(at, into, left=UNCLEAR):
            spans.append(dict(at=at, into=into, left=left, commits=set()))

        for line in reversed(log.decode("utf-8", "replace").split("\n")):
            if not line:
                continue
            sha, place, action = line.split("\0")
            at = moment(place[place.rfind("@{") + 2 : -1])
            if not at:
                return []
            fresh = not spans
            if fresh:
                begin(at, None)
            here = spans[-1]
            moved, renamed = SWITCH.match(action), RENAME.match(action)
            back = RETURN.match(action)
            if moved:
                detached = re.fullmatch("[0-9a-f]{40,64}", moved[1])
                here["left"] = None if detached else moved[1]
                begin(at, moved[2])
                rebasing = None
            elif renamed:
                renames.append((len(spans), at, *renamed.groups()))
                if here["into"] == renamed[1]:
                    here["into"] = renamed[2]
            elif REBASE.match(action):
                rebasing = here
                begin(at, None)
            elif back:
                # A rebase can name another branch than the one that was open. A
                # commit made in the folder tells which one that was.
                name, before = back[1], rebasing or here
                known = before["into"] or name
                if before["into"] == name or before["commits"] & self.made(known):
                    before["left"] = known
                if rebasing:
                    # Conflicts are solved for the branch that the rebase returns to.
                    here.update(into=name, left=name)
                begin(at, name)
                rebasing = None
            elif action.startswith("commit (initial)") and not fresh:
                begin(at, None)
            if action.startswith("commit"):
                spans[-1]["commits"].add(sha)
        if spans:
            try:
                ref = git(cwd, "symbolic-ref", "-q", "HEAD").decode().strip()
                spans[-1]["left"] = ref.removeprefix("refs/heads/")
            except ValueError:
                spans[-1]["left"] = None
        self.rename(spans, renames)
        found = []
        for span in spans:
            into, left = span["into"], span["left"]
            sure = left is None or left is not UNCLEAR and into in (None, left)
            names = {into, left} - {None, UNCLEAR}
            found.append((span["at"], left if sure else UNCLEAR, names or None))
        return found

    def rename(self, spans, renames):
        """Give earlier work the last name of its branch, but not that of a namesake."""
        later = []
        for place, at, old, new in reversed(renames):
            known = next(
                (r for r in later if r[0] == new and (not r[2] or r[2] <= at)), None
            )
            last, born = known[1:] if known else (new, self.born(new))
            if not born or born > at:
                # The branch is gone, and its log with it. A merge that names it tells
                # where an earlier one ended.
                tops = {self.landed.get(sha) for sha in self.titled[old]} - {None}
                ended = [self.dated[t] for t in tops if self.dated[t] <= at]
                born = max(ended, default=None)
            later.insert(0, (old, last, born))
            for span in spans[: place - 1]:
                if not born or span["at"] >= born:
                    for k in ("into", "left"):
                        span[k] = last if span[k] == old else span[k]

    def born(self, branch):
        """When a branch was created, if its log still says so. A rename keeps the log."""
        form = "--date=iso-strict", "--format=%gd %gs"
        log = self.quiet("log", "-g", *form, "refs/heads/" + branch, "--")
        first = CREATED.search(log.split("\n")[-1])
        return moment(first[1]) if first else None

    @cache
    def made(self, branch):
        """Commits this machine recorded as made on the branch."""
        log = self.quiet("log", "-g", "--format=%H %gs", "refs/heads/" + branch, "--")
        kinds = "commit", "cherry-pick", "rebase", "am", "revert"
        return {
            sha
            for sha, _, action in (line.partition(" ") for line in log.split("\n"))
            # A rebase without own commits ends on somebody else's.
            if (action.startswith(kinds) or REBASED.match(action)) and sha not in action
        }

    @cache
    def rewritten(self, branch):
        """Commits that rebases copied for a branch. Some can be of the one below it."""
        log = self.quiet("log", "-g", "--format=%H %gs", "refs/heads/" + branch, "--")
        found = set()
        for sha, _, action in (line.partition(" ") for line in log.split("\n")):
            onto = REBASED.match(action)
            if onto:
                found.update(self.quiet("rev-list", sha, "^" + onto[1]).split())
        return found

    @cache
    def moved(self, branch):
        """Where rebases of a branch above took this one, if it had work of its own."""
        log = self.quiet("log", "-g", "--format=%H %gs", "refs/heads/" + branch, "--")
        if not self.made(branch):
            return set()
        lines = (line.partition(" ") for line in log.split("\n"))
        return {sha for sha, _, action in lines if action.startswith("rewritten")}

    def landed_copies(self, branch):
        """Whether the base has rebased copies that could be this branch's work."""
        copies = (self.rewritten(branch) | self.moved(branch)) & set(self.landed)
        return bool(copies) and not copies <= set().union(
            *(self.made(b) | self.moved(b) for b in self.tips if b != branch)
        )

    def reverts(self, stats):
        """Follow, in base order, how reverts took commits out and brought them back."""
        self.undoing, self.changes = defaultdict(set), defaultdict(list)
        only = "--topo-order", "--grep=^This reverts commit ", "--format=%H%x00%B%x01"
        entries = [
            entry.strip().split("\0", 1)
            for entry in self.git("log", *only, self.tip).split("\x01")
            if entry.strip()
        ]
        entries.reverse()
        entries.sort(key=lambda e: self.order[self.landed[e[0]]])
        done, named = {}, set()
        for sha, body in entries:
            done[sha] = [(sha, True)]
            for target, side in REVERT.findall(body):
                ups = self.parents.get(target)
                if ups is None:
                    continue
                named.add(target)
                taken = [target]
                if len(ups) > 1:
                    # Reverting a merge keeps the side it names and undoes the other.
                    kept = side if side in ups else ups[0]
                    order = "--topo-order", "--reverse"
                    taken = self.lines("rev-list", *order, target, "^" + kept)
                first, last = {}, {}
                for commit in taken:
                    self.undoing[commit].add(sha)
                    for touched, there in done.get(commit, [(commit, True)]):
                        first.setdefault(touched, there)
                        last[touched] = there
                for commit, there in last.items():
                    # What the target added and removed again is not in its difference.
                    if first[commit] == there and self.present(commit) == there:
                        self.changes[commit].append((self.landed[sha], not there))
                        done[sha].append((commit, not there))
        for target in named & set(self.order):
            if self.present(target) and self.order[target]:
                before = self.chain[self.order[target] - 1]
                files = self.files(before, target)
                stats["deliveries_restored"] += not self.gone(files, before, self.tip)

    def present(self, commit):
        """Whether the base still has what a commit did, by what its reverts say."""
        changes = self.changes.get(commit)
        return not changes or changes[-1][1]

    @cache
    def files(self, old, new):
        """Files that differ between two states. None when there are too many."""
        form = "-r", "--no-renames", "--name-only", "-z", "--ignore-submodules=none"
        try:
            return frozenset(self.git("diff-tree", *form, old, new).split("\0")) - {""}
        except ValueError:
            return None

    def gone(self, files, before, state):
        """Whether every one of these files is as it was before."""
        now = self.files(before, state) if files else None
        return now is not None and not files & now

    def brought_by(self, proof, top, branches):
        """What a delivery added to the base, given the commits that prove it.

        None when it only took the base into the branch.
        """
        copied = set().union(*(self.rewritten(b) for b in branches))
        own = set().union(proof, *(self.made(b) | self.moved(b) for b in branches))
        others = set().union(
            *(self.made(b) | self.moved(b) for b in self.tips if b not in branches)
        )
        work = set()

        def below(commits, holds):
            seen, todo = set(), list(commits)
            while todo:
                commit = todo.pop()
                if commit not in seen and holds(commit):
                    seen.add(commit)
                    todo += self.parents[commit]
            return seen

        for sha in proof:
            arrival = self.landed[sha]
            together = self.move(arrival)
            work |= below(
                [sha],
                lambda c: (
                    (at := self.landed.get(c)) == arrival
                    or at
                    and c in copied
                    and self.move(at) == together
                ),
            )
            if sha in self.parents[arrival]:
                work.add(arrival)
        # A branch can carry the work of the one it was built on.
        work = work - (below((others - own) & work, work.__contains__) - own) or work
        # A merge adds nothing of its own, unless it was edited.
        plain = {c for c in work if len(self.parents[c]) < 2}
        if not plain or work & set(self.undoing):
            plain |= {c for c in work - plain if self.edited(c)}
        work = plain
        if not work:
            return None
        # What was taken back before landing added nothing, and neither did its revert.
        work -= {r for c in work for r in self.undoing.get(c, ())}
        first = min(self.order[self.landed[c]] for c in work)
        before = self.chain[max(first - 1, 0)]
        return top, frozenset(work), before, self.touched(work, before, top)

    @cache
    def edited(self, merge):
        """Whether a merge has changes that neither side had."""
        form = "--format=", "--no-renames", "--ignore-submodules=none", merge
        if len(self.parents[merge]) == 2:
            try:
                return bool(self.git("show", "--remerge-diff", *form).strip())
            except ValueError:
                pass  # Git before 2.36 cannot merge again to compare.
        return bool(self.quiet("show", "--cc", *form))

    def touched(self, work, before, top):
        """Files that these commits changed, of those that the delivery changed."""
        if not work & set(self.undoing):
            return None
        form = "--cc", "--no-renames", "--name-only", "-z", "--ignore-submodules=none"
        found, changed = set(), self.files(before, top)
        try:
            log = self.git("log", *form, "--format=%x01%H%x00", top, "^" + before, "--")
        except ValueError:
            return None
        for entry in log.split("\x01")[1:]:
            sha, *names = entry.split("\0")
            if sha in work:
                found.update(name.lstrip("\n") for name in names)
        return changed and frozenset(found & changed)

    def undone(self, delivery, place=None):
        """The state of the base that took back all of a delivery, or None."""
        top, work, before, files = delivery
        place, since = len(self.order) if place is None else place, None
        concerned, todo = set(), list(work)
        while todo:
            fresh = self.undoing.get(todo.pop(), set()) - concerned
            concerned |= fresh
            todo += fresh
        for state in sorted({self.landed[r] for r in concerned}, key=self.order.get):
            if self.order[top] <= self.order[state] <= place:
                # Reverts can cross on two branches. The files settle what is gone.
                out = all(self.out(c, state) for c in work)
                if out or self.gone(files, before, state):
                    since = since or state
                else:
                    since = None
        return since

    def out(self, commit, state):
        """Whether reverts had taken a commit back at one state of the base."""
        last = self.order[state]
        known = [c for c in self.changes.get(commit, ()) if self.order[c[0]] <= last]
        return bool(known) and not known[-1][1]


def pull_requests(path, stats):
    """Read a saved `gh pr list` JSON export. People and titles are ignored."""
    found = defaultdict(list)
    rows = loads(read(path)) if path else []
    check(isinstance(rows, list), "Expected a list of pull requests")
    for r in rows:
        try:
            check(r["state"] in ("OPEN", "CLOSED", "MERGED"), "Unsupported state")
            sha = (r.get("mergeCommit") or {}).get("oid")
            pr = dict(
                opened=stamp(r["createdAt"]),
                merged=stamp(r["mergedAt"]) if r.get("mergedAt") else None,
                closed=stamp(r["closedAt"]) if r.get("closedAt") else None,
                target=word(r.get("baseRefName")),
                sha=word(sha),
                reviews=[
                    (stamp(v["submittedAt"]), v["state"])
                    for v in r.get("reviews") or []
                    if v.get("submittedAt")
                    and v.get("state") in ("APPROVED", "CHANGES_REQUESTED")
                ],
            )
            if not r.get("isCrossRepository"):
                found[r["headRefName"]].append(pr)
        except ODD:
            stats["pull_requests_unreadable"] += 1
    bad = stats["pull_requests_unreadable"]
    check(not bad or bad < len(rows), "Unsupported pull request export")
    return found


def supplied(path):
    """Lines of an optional file. An empty export is an answer, not a mistake."""
    raw = read(path) if path else b""
    return json_lines(raw) if raw.strip() else []


def releases(path, repo, stats):
    """Read when a base commit went live, one `commit` and `at` per line."""
    found = []
    for r in supplied(path):
        at, sha = moment(r.get("at")), r.get("commit")
        known = at and isinstance(sha, str) and sha in repo.order
        # Nothing goes live before it was written.
        if known and repo.when[sha] - at <= SKEW:
            found.append((at, repo.order[sha]))
        else:
            stats["releases_unusable"] += 1
    return sorted(found)


def recorded_waits(path, stats):
    """Read waits someone wrote down. A bad line stops the run instead of vanishing."""
    found = []
    fields = {"item", "started_at", "at", "reason", "evidence"}
    for i, r in enumerate(supplied(path), 1):
        start, end = moment(r.get("started_at")), moment(r.get("at"))
        check(
            set(r) == fields
            and all((word(r[k]) or "").strip() for k in ("item", "evidence"))
            and len(r["evidence"]) <= 300
            and word(r["reason"]) in timeline.REASONS
            and start
            and end
            and start < end,
            f"Wait {i} needs item, started_at, at, a known reason and evidence of up to"
            " 300 characters",
        )
        found.append(dict(r, start=start, end=end, place=str(i)))
        stats["waits_read"] += 1
    return found


def hold(rows, waits, item, source, cut, stats):
    """The part of each wait that falls while its request was open."""
    spans, start = [], None
    for r in rows:
        if r["type"] in ("opened", "reopened"):
            start = stamp(r["at"])
        elif r["type"] in ("published", "discarded") and start:
            spans.append((start, stamp(r["at"])))
            start = None
    if start:
        spans.append((start, cut))
    out = []
    for w in waits:
        parts = [(max(a, w["start"]), min(b, w["end"])) for a, b in spans]
        parts = [(a, b) for a, b in parts if a < b]
        kept = sum((b - a for a, b in parts), timedelta())
        stats["waits_used"] += bool(parts)
        stats["waits_outside_request"] += not parts
        stats["waits_trimmed"] += timedelta() < kept < w["end"] - w["start"]
        for a, b in parts:
            row = dict(id=opaque("w-", item, w["place"], a.isoformat()), type="wait")
            row.update(item=item, started_at=a.isoformat(), at=b.isoformat())
            out.append(row | dict(reason=w["reason"], evidence=source(w["evidence"])))
    # A wait that ends with the delivery comes before it at the same instant.
    return rows[:1] + out + rows[1:]


def deliveries(repo, branch, prs, stats):
    """Every proven arrival of a branch in the base, and what is in doubt.

    Each one has its time, the state of the base that brought it and its proof.
    """
    found, proof, doubts = {}, defaultdict(set), set()
    for sha in repo.titled[branch] | repo.made(branch):
        top = repo.landed.get(sha)
        if not top:
            continue
        at = repo.arrived(sha)
        if not at:
            doubts.add("proof")
            continue
        if repo.when[sha] > at + SKEW:
            doubts.add("dates")
        found[top] = at
        proof[top].add(sha)
    for pr in prs:
        if pr["merged"]:
            if pr["sha"] in repo.landed:
                if repo.when[pr["sha"]] - pr["merged"] > SKEW:
                    doubts.add("dates")
                # A request merged elsewhere lands when that branch does.
                top = repo.landed[pr["sha"]]
                at = pr["merged"] if top == pr["sha"] else repo.arrived(pr["sha"])
                if at:
                    found[top] = at
                    proof[top].add(pr["sha"])
                else:
                    doubts.add("proof")
            elif pr["sha"] in repo.parents:
                stats["pull_requests_outside_base"] += 1
            else:
                stats["pull_requests_unverified"] += 1
                doubts.add("proof")
    if not found and repo.landed_copies(branch):
        doubts.add("proof")
    return [(at, top, frozenset(proof[top])) for top, at in found.items()], doubts


def outcomes(repo, branches, pulls, opened, stats):
    """Deliveries and reverts of one item, and which branches hold newer work.

    Returns a reason instead when the history cannot support a state.
    """
    ends, unproven, conflict = [], False, False
    for branch in branches:
        found, doubts = deliveries(repo, branch, pulls[branch], stats)
        conflict |= "dates" in doubts
        found = [e for e in found if opened < e[0] <= repo.cut]
        ends += found
        if not found:
            tips = repo.tips.get(branch, set())
            # Without a proven arrival, a deleted branch or a tip already in the base
            # can be a delivery, a rename or an abandoned attempt.
            moved = any(t in repo.landed and repo.when[t] >= opened for t in tips)
            lost = not tips or moved or "proof" in doubts
            stats["branches_without_proof"] += lost
            unproven |= lost
    if conflict or any(top in repo.doubtful for _, top, _ in ends):
        return "with_conflicting_dates", None
    if not ends and unproven:
        return "without_proof_of_outcome", None
    last = max((e[0] for e in ends), default=opened)
    pending = {
        b
        for b in branches
        for t in repo.tips.get(b, ())
        if t not in repo.landed and last < repo.when[t] <= repo.cut
    }
    facts = set()
    for at, top, proof in together(repo, ends):
        what = repo.brought_by(proof, top, branches)
        if not what:
            continue
        facts.add((at, repo.order[top], "published", what))
        by = repo.undone(what)
        if by:
            # A push can bring a delivery and its revert, which was written before.
            facts.add((max(repo.dated[by], at), repo.order[by], "reverted", what))
    return sorted(facts, key=lambda e: e[:3]), pending


def together(repo, ends):
    """Join what one merge or one fast-forward brought. Its last state is the version."""
    found = {}
    for at, top, proof in sorted(ends, key=lambda e: (repo.order[e[1]], e[0])):
        merged = len(repo.parents[top]) > 1 and top not in repo.jumped
        key = top if merged else (at, repo.move(top))
        first, _, known = found.get(key, (at, top, frozenset()))
        found[key] = first, top, known | proof
    return found.values()


def replay(item, turns, ends, pending, reviews, opened, first, live, model, stats):
    """Order one item's facts and keep the event contract valid."""
    out = [(opened, 0, dict(first, id=opaque("o-", item), type="opened", item=item))]
    facts = [(t, 0, i, "review", state) for i, (t, state) in enumerate(reviews)]
    facts += [(e[0], 1, i, e[2], e[3]) for i, e in enumerate(ends)]
    facts += [(t["start"], 2, i, "turn", t) for i, t in enumerate(turns)]
    facts.sort(key=lambda f: f[:3])
    final = max((e[0] for e in ends if e[2] == "published"), default=opened)
    closed = version = None
    accepted = False

    def emit(kind, t, **extra):
        name = opaque(kind[0] + "-", item, kind, t.isoformat(), str(len(out)))
        out.append((t, len(out), dict(id=name, type=kind, item=item, **extra)))

    def publish(t):
        at = live(version, t)
        emit("published", t, version=version[0], **({"live_at": at} if at else {}))

    for t, _, _, what, value in facts:
        if what == "turn":
            if closed:
                # New work leads to another delivery or to commits still outside.
                if t >= final and not value["named"] & pending:
                    usage = value.get("usage") or {}
                    stats["turns_after_delivery"] += 1
                    stats["tokens_after_delivery"] += usage.get("input", 0)
                    stats["tokens_after_delivery"] += usage.get("output", 0)
                    continue
                emit("reopened", t)
                closed, accepted = None, False
            row = attempt(value, item, model, stats)
            # At equal times a turn stays after what opened it and before the rest.
            out.append((value.get("end") or value["start"], len(out), row))
        elif what == "review":
            if closed:
                stats["reviews_after_delivery"] += 1
            elif value == "CHANGES_REQUESTED":
                emit("review", t, decision="changes")
                accepted = False
            else:
                emit("review", t, decision="accept")
                if not accepted:
                    emit("approved", t)
                accepted = True
        elif what == "reverted":
            if closed == "published" and version == value:
                emit("reverted", t)
                closed = "reverted"
            else:
                stats["reverts_of_older_deliveries"] += 1
        elif closed == "published":
            stats["merges_without_new_work"] += 1
            version = value
            if out[-1][0] == t and out[-1][2]["type"] == "published":
                # Both merges share the second, so the later one is the delivery.
                out.pop()
                publish(t)
        else:
            if closed:
                # It was delivered again after the revert, without a recorded turn.
                emit("reopened", t)
                accepted = False
            closed, version = what, value
            publish(t)
    rows = []
    for t, _, row in sorted(out, key=lambda e: e[:2]):
        rows.append(row if row["type"] == "attempt" else dict(row, at=t.isoformat()))
    return rows, closed or ("approved" if accepted else "open")


def attempt(t, item, model, stats):
    served = t["models"] - {None}
    efforts = t["efforts"] - {None}
    stats["turns_linked"] += 1
    stats["turns_unfinished"] += "end" not in t
    stats["turns_mixed_route"] += len(served) > 1 or len(efforts) > 1
    stats["turns_with_tokens"] += "usage" in t
    stats["turns_with_model"] += len(served) == 1
    row = dict(
        id=opaque("a-", t["id"]),
        type="attempt",
        at=t["end"].isoformat() if "end" in t else None,
        started_at=t["start"].isoformat(),
        item=item,
        status=t["status"] if "end" in t else "unfinished",
        provider=t["provider"],
        role=t["role"],
        # A guardian only approves or denies what another agent asked to run.
        kind="check" if t["role"] == "guardian" else None,
        phase=t.get("phase"),
        planned_model=model(t.get("planned_model")),
        model=model(next(iter(served))) if len(served) == 1 else None,
        effort=next(iter(efforts))
        if len(efforts) == 1 and efforts <= EFFORTS
        else None,
        usage=t.get("usage"),
    )
    return {k: v for k, v in row.items() if v is not None}


def session_folders(codex_home, claude_home):
    return (
        ("codex", codex_home / "sessions", "*.jsonl*"),
        ("codex", codex_home / "archived_sessions", "*.jsonl*"),
        ("claude", claude_home / "projects", "*.jsonl"),
    )


def session_files(folders, since, stats):
    """Files written since the lookback. Session logs only grow, so older ones cannot help."""
    check(any(g[1].is_dir() for g in folders), "No local agent sessions found")
    for tool, folder, pattern in folders:
        for path in sorted(folder.rglob(pattern)) if folder.is_dir() else ():
            try:
                recent = path.stat().st_mtime >= (since - LOOKBACK).timestamp()
            except OSError:
                stats["files_unread"] += 1
                continue
            if recent and path.is_file():
                yield tool, path


def read_sessions(repo, folders, since, stats):
    turns = defaultdict(list)
    for tool, path in session_files(folders, since, stats):
        found = Counter()
        if tool == "codex":
            parser = Codex(found, repo.owns)
        else:
            parser = Claude(found, "subagents" in path.parts, repo.cut)
        try:
            with stream(path) as lines:
                batch = turns_in(lines, parser, found)
        except OSError:
            stats["files_unread"] += 1
            continue
        stats.update(found, files_read=1)
        for t in batch:
            key = t["id"] or (path, t["start"], len(turns))
            stats["turns_copied"] += key in turns
            turns[key].append(t)
    return list(settle([merge(copies) for copies in turns.values()], stats))


def assign(repo, turns, since, group, aside, stats):
    """Give each turn of this repository one item, or a reason why not."""
    items, early = defaultdict(list), set()
    for t in turns:
        if not since - LOOKBACK <= t["start"]:
            continue
        last = max(t.get(k, t["start"]) for k in ("start", "end", "read"))
        # A copy that starts midway can hold only what came after the cutoff.
        stays = [
            stay for stay in t["stays"] if stay[1] <= repo.cut or t["start"] > repo.cut
        ]
        where = {repo.owns(stay[0]) for stay in stays}
        branches, corrected = set(), False
        for cwd, first, seen, names in stays:
            if repo.owns(cwd) == "linked":
                read = [
                    (at, *(None if b in ("", "HEAD") else b for b in both))
                    for at, *both in names
                ]
                until = max(first, min(seen or last, repo.cut))
                found, filled = repo.opened(
                    cwd, first, until, [(at, trusted) for at, trusted, _ in read]
                )
                said = {name for at, _, name in read if at <= until}
                branches |= found | filled
                corrected |= bool(found) and found != said
        named = set() if UNCLEAR in branches else branches - {None, repo.base}
        stats["turns_with_branch_from_git"] += (
            corrected and since <= t["start"] <= repo.cut and not t.get("unanswered")
        )
        excluded = {b for b in named if aside(b)}
        named -= excluded
        targets = {group(b) for b in named}
        if t["start"] < since:
            # A prompt that nobody answered is not earlier work.
            early |= set() if t.get("unanswered") else targets
            continue
        if t["start"] > repo.cut:
            stats["turns_after_cutoff"] += bool(branches)
            continue
        if t.get("unanswered"):
            stats["prompts_without_answer"] += bool(branches)
            continue
        if not branches:
            stats["outside_" + min(where)] += 1
            continue
        stats["turns_started"] += 1
        if not t["id"]:
            stats["turns_without_identity"] += 1
        elif len(where) > 1:
            stats["turns_in_several_repositories"] += 1
        elif len(targets) > 1:
            stats["turns_on_several_branches"] += 1
        elif excluded:
            stats["turns_on_excluded_branches"] += 1
        elif not named:
            on_base = repo.base in branches and UNCLEAR not in branches
            stats["turns_on_base" if on_base else "turns_without_branch"] += 1
        elif "end" in t and t["end"] < t["start"]:
            stats["turns_with_invalid_times"] += 1
        else:
            if last > repo.cut:
                t.pop("end", None)
                t.pop("usage", None)
            items[targets.pop()].append(dict(t, named=named))
    return items, early


def expression(pattern, option):
    try:
        return re.compile(pattern) if pattern else None
    except re.error:
        raise ValueError(f"Use a valid regular expression with {option}") from None


def grouping(pattern):
    """Name the item of a branch. Without a pattern every branch is its own item."""
    rule = expression(pattern, "--item")

    def group(branch):
        found = rule and rule.search(branch)
        if not found:
            return "branch:" + branch
        return "item:" + (next(filter(None, found.groups()), None) or found[0])

    return group


def shared_numbers(branches):
    """Branches that carry a number, and how many different numbers they carry."""
    found = [re.search(r"(?<!\d)\d{2,7}(?!\d)", b) for b in branches]
    return dict(branches=sum(map(bool, found)), numbers=len({m[0] for m in found if m}))


def collect(
    source,
    since,
    cut,
    codex_home,
    claude_home,
    prs=None,
    base=None,
    scope="product",
    item=None,
    live=None,
    waits=None,
    exclude=None,
):
    check(since < cut, "The window must start before the cutoff")
    stats, states = Counter(), Counter()
    repo = Repository(source, base, cut)
    pulls = pull_requests(prs, stats)
    shipped = releases(live, repo, stats)
    noted = recorded_waits(waits, stats)
    group, rule = grouping(item), expression(exclude, "--exclude")
    folders = session_folders(codex_home, claude_home)
    turns = read_sessions(repo, folders, since, stats)
    items, early = assign(
        repo, turns, since, group, lambda b: rule and rule.search(b), stats
    )
    repo.reverts(stats)
    stream_out, key, aliases, credited = [], {}, {}, set()
    seen, sources, held = set(), {}, defaultdict(list)

    def model(name):
        if not name or PUBLIC_MODEL.fullmatch(name):
            return name or None
        alias = opaque("model-", repo.root, name)
        aliases[alias] = name
        return alias

    def source(text):
        alias = opaque("s-", repo.root, text)
        sources[alias] = text
        return alias

    def went_live(delivery, at):
        place = repo.order[delivery[0]]
        # A release made while a revert was in force did not carry the delivery.
        first = (
            t
            for t, i in shipped
            if i >= place and at <= t <= cut and not repo.undone(delivery, i)
        )
        return next((t.isoformat() for t in first), None)

    def sound(rows):
        """One odd item must not cost the reader the whole file."""
        try:
            return bool(events.measure(rows, cut))
        except ValueError:
            return False

    def leave_out(reason, work):
        stats["items_" + reason] += 1
        stats["turns_of_items_" + reason] += len(work)

    ready = []
    for name, work in sorted(items.items()):
        branches = sorted(set().union(*(t["named"] for t in work)))
        seen.update(branches)
        began = {
            b: min((t["start"] for t in work if b in t["named"])) for b in branches
        }
        mine = defaultdict(list)
        for b in branches:
            for p in pulls.get(b, []):
                ended = p["merged"] or p["closed"]
                if ended and ended < began[b]:
                    # The name was reused. That request belongs to earlier work.
                    stats["pull_requests_of_earlier_work"] += 1
                elif p["opened"] <= cut:
                    mine[b].append(p)
        requests = [p for b in branches for p in mine[b]]
        opened = min([*began.values(), *(p["opened"] for p in requests)])
        if name in early or opened < since:
            leave_out("started_before_window", work)
            continue
        found = Counter()
        ends, pending = outcomes(repo, branches, mine, opened, found)
        if isinstance(ends, str):
            leave_out(ends, work)
            stats["branches_without_proof"] += found["branches_without_proof"]
            stats["pull_requests_unverified"] += found["pull_requests_unverified"]
            continue
        reviews = [r for p in requests for r in p["reviews"] if opened <= r[0] <= cut]
        reviews.sort(key=lambda r: r[0])
        alias = opaque("i-", repo.root, name)
        kinds = {
            CLASSES.get(b.split("/")[0].lower()) if "/" in b else None for b in branches
        }
        kind = kinds.pop() if len(kinds) == 1 else None
        first = dict(scope=scope, **({"task_class": kind} if kind else {}))
        rows, state = replay(
            alias, work, ends, pending, reviews, opened, first, went_live, model, found
        )
        # Closing every request without a merge ends the item only if nothing followed.
        aimed = [[p for p in mine[b] if p["target"] == repo.base] for b in mine]
        stopped = [max(p["closed"] or cut for p in v) for v in aimed if v]
        final = max(stopped, default=cut)
        if (
            state in ("open", "approved")
            and not any(p["merged"] for p in requests)
            and all(p["closed"] for p in requests)
            and len(stopped) == len(branches)
            and all("end" in t and t["end"] <= final for t in work)
            and all(r[0] <= final for r in reviews)
            and final < cut
        ):
            state = "discarded"
            name_ = opaque("d-", alias)
            rows.append(dict(id=name_, type=state, item=alias, at=final.isoformat()))
        if not sound(rows):
            leave_out("rejected", work)
            continue
        ready.append((name, alias, branches, work, rows, state, ends, found))
    # A wait names a request by its name in the private key or by one of its branches.
    owners = defaultdict(set)
    for name, _, branches, *_ in ready:
        for known in {name.split(":", 1)[1], *branches}:
            owners[known].add(name)
    for w in noted:
        fits = owners.get(w["item"], set())
        held[min(fits) if len(fits) == 1 else None].append(w)
        stats["waits_fitting_several_requests"] += len(fits) > 1
    for name, alias, branches, work, rows, state, ends, found in ready:
        rows = hold(rows, held[name], alias, source, cut, found)
        if not sound(rows):
            leave_out("rejected", work)
            continue
        tips = set().union(*(repo.tips.get(b, ()) for b in branches))
        found["open_without_own_commits"] += (
            state in ("open", "approved") and tips <= repo.landed.keys()
        )
        stats.update(found)
        states[state] += 1
        credited |= {e[3][0] for e in ends if e[2] == "published"}
        key[alias] = dict(name=name.split(":", 1)[1], branches=branches, state=state)
        key[alias]["turns"] = len(work)
        stream_out += rows
    merges = {
        sha
        for sha in repo.order
        if since <= repo.dated[sha] <= cut and len(repo.parents[sha]) > 1
    }
    squashes = sum(since <= repo.dated[sha] <= cut for sha in repo.squashed)
    stats["waits_without_request"] = (
        len(noted)
        - stats["waits_used"]
        - stats["waits_outside_request"]
        - stats["waits_fitting_several_requests"]
    )
    coverage = dict(
        schema="flow.collection/v1",
        version=VERSION,
        since=since.isoformat(),
        cut=cut.isoformat(),
        base_commit=repo.tip,
        base_commit_at=repo.when[repo.tip].isoformat(),
        pull_requests=sum(map(len, pulls.values())) if prs else None,
        releases=len(shipped) if live else None,
        items=dict(total=len(key), **states),
        grouping=dict(
            by="pattern" if item else "branch",
            branches=len(seen),
            numbered=shared_numbers(seen),
        ),
        merges_in_window=dict(total=len(merges), linked=len(merges & credited)),
        squash_merges_in_window=squashes,
        not_collected=[
            "waits beyond the ones supplied"
            if waits
            else "waits and who they were for",
            "test results",
            "checks after delivery",
            "human minutes",
            "cash cost",
        ],
        counts={k: v for k, v in sorted(stats.items()) if v},
    )
    secret = dict(base=repo.base, items=key, models=aliases, sources=sources)
    return stream_out, secret, coverage


def warnings(coverage):
    """What the reader should settle before trusting the counts."""
    shape, counts = coverage["grouping"], coverage["counts"]
    carried = shape["numbered"]
    if shape["by"] == "branch" and carried["branches"] > carried["numbers"]:
        yield (
            f"each branch counts as one item. {carried['branches']} branches carry only"
            f" {carried['numbers']} different numbers. If the number names the item,"
            " run again with --item."
        )
    if coverage["pull_requests"] is None and coverage["squash_merges_in_window"]:
        yield (
            f"{coverage['squash_merges_in_window']} commits have the title of a squash"
            " merge. If they are, their branches look open. Run again with --prs."
        )
    if counts.get("items_without_proof_of_outcome"):
        yield (
            f"{counts['items_without_proof_of_outcome']} items were left out because"
            " nothing proves how they ended. --prs can settle them."
        )
    lost = counts.get("waits_without_request", 0)
    late = counts.get("waits_outside_request", 0)
    many = counts.get("waits_fitting_several_requests", 0)
    if lost or late or many:
        yield (
            f"{lost + late + many} of {counts['waits_read']} recorded waits were not used."
            f" {lost} name no request in this collection, {many} fit more than one and"
            f" {late} fall outside the time their request was open. Compare the names"
            " with private-key.json."
        )
