"""Read project evidence as data only. Expose aggregates, never raw paths or logs."""

import os
import subprocess
from collections import Counter
from pathlib import PurePosixPath
from statistics import median

from common import check, count, digest, number, tag
from events import work
from reach import quorum
from contrasts import effort_budget


def daily(data):
    days = data["days"]
    rows = data["rows"]
    labels = {q["day"] for q in days}
    check(days and rows and len(labels) == len(days), "Expected one record per day")
    keys = set()
    selected = []
    slots = set()
    valid = set()
    errors = Counter()
    failed_by_day = {d: set() for d in labels}
    for r in rows:
        key = tag(r["day"]), tag(r["k"]), count(r["i"])
        check(
            key[0] in labels and key not in keys and key[2] > 0,
            "Unmatched or duplicate daily attempt",
        )
        keys.add(key)
        slots.add(key[:2])
        ok = tag(r["reason"]) == "ok"
        if ok:
            valid.add(key[:2])
        else:
            errors[r["reason"]] += 1
            failed_by_day[key[0]].add(key[1])
        selected.append(
            dict(
                status="ok" if ok else "failed",
                seconds=r.get("dur"),
                usage=r.get("usage"),
                cost=r.get("cost"),
                model=r.get("model") if r.get("verified") is True else None,
            )
        )
    for q in days:
        check(
            count(q["attempts"])
            in (
                sum(i[0] == q["day"] for i in keys),
                sum(r.get("dur") is not None and r["day"] == q["day"] for r in rows),
            ),
            "Day and attempt count disagree",
        )
        check(
            count(q["n"]) == sum(i[0] == q["day"] for i in valid),
            "Successful slot count disagrees",
        )
    gaps = sum(max(i for a, b, i in keys if (a, b) == s) for s in slots) - len(keys)
    active = [number(r["active"]) for r in days if r.get("active") is not None]
    after = [number(r["after"]) for r in days if r.get("after") is not None]
    paired = [
        r for r in days if r.get("active") is not None and r.get("after") is not None
    ]
    timed = [r for r in selected if r["seconds"] is not None]
    return dict(
        layout="daily-aggregate",
        quorum=quorum(data, gaps),
        days=len(labels),
        selection="published-only",
        completion=None,
        source_day_attempts=sum(count(q["attempts"]) for q in days),
        slots=len(slots),
        available=len(valid),
        index_gaps=gaps,
        attempts=work(selected),
        timed=work(timed),
        reasons=dict(errors),
        active_days=len(active),
        after_days=len(after),
        median_active_s=median(active) if active else None,
        median_after_s=median(after) if after else None,
        paired_days=len(paired),
        longer_after=sum(number(r["after"]) > number(r["active"]) for r in paired),
        multiple_role_failures=sum(len(v) > 1 for v in failed_by_day.values()),
        run_modes=dict(Counter(tag(r["mode"]) for r in data.get("runs", []))),
        cash_roi=None,
    )


def benchmark(data):
    out = {}
    for name, src in data["h"].items():
        rows = {}
        for arm in ("on", "off"):
            v = src[arm]
            k, n, prices = (
                count(v["accepted"]),
                count(v["pairs"]),
                count(v["usd_coverage"]),
            )
            check(n > 0 and k <= n and prices <= n, "Invalid paired totals")
            secs = number(v["wall_sum"])
            rows[arm] = dict(
                k=k,
                n=n,
                seconds=secs,
                seconds_per_accept=secs / k if k else None,
                priced=prices,
                estimated_usd_per_accept=number(v["usd"]) / k
                if prices == n and k and v.get("usd") is not None
                else None,
            )

        def consistent(a, b, x, y, n):
            check(
                a <= n and b <= n and a - x == b - y and a >= x and a + y <= n,
                "Impossible discordances",
            )

        x, y = map(count, src["discordant"])
        check(rows["on"]["n"] == rows["off"]["n"], "Unequal pair counts")
        consistent(rows["on"]["k"], rows["off"]["k"], x, y, n)
        s = data["h_sensitivity"][name]
        i, j, m, c, d = [
            count(s[k])
            for k in ("on_accepted", "off_accepted", "pairs", "on_only", "off_only")
        ]
        consistent(i, j, c, d, m)
        check(0 < m <= n, "Invalid sensitivity set")
        rows.update(
            on_only=x,
            off_only=y,
            median_paired_delta_s=float(src["paired_delta_median_s"]),
            sensitivity=dict(on=i, off=j, n=m, on_only=c, off_only=d),
        )
        rows["break_even"] = effort_budget(src, rows)
        out[tag(name)] = rows
    check(out, "Empty benchmark")
    return dict(layout="paired-benchmark", arms=out, cash_roi=None)


def windows(data):
    result = {}
    for key, val in data["janelas"].items():
        item = val["medidas"]["itensNoAr"]["c"]
        result[tag(key)] = {
            k: count(item[k]) if item.get(k) is not None else None for k in ("v", "n")
        }
    check(result, "Empty snapshot")
    return dict(layout="windows", published=result)


PATTERNS = {
    "instructions": [
        "AGENTS.md",
        "CLAUDE.md",
        "GEMINI.md",
        ".github/copilot-instructions.md",
        ".cursor/rules/*.mdc",
    ],
    "routines": [
        "SKILL.md",
        ".claude/agents/*.md",
        ".codex/agents/*.toml",
        ".github/agents/*.agent.md",
    ],
    "evaluations": [
        "evals/*.jsonl",
        "evals/*.yaml",
        "evals/*.py",
        "promptfooconfig.yaml",
        "agent-evals/*.jsonl",
    ],
    "tests": [
        "test_*.py",
        "*_test.*",
        "*Test.java",
        "*Tests.cs",
        "*.test.*",
        "*.spec.*",
        "*_spec.rb",
    ],
    "integration": [
        ".github/workflows/*.yml",
        ".github/workflows/*.yaml",
        ".gitlab-ci.yml",
        "bitbucket-pipelines.yml",
        "Jenkinsfile",
    ],
    "review": [
        "CODEOWNERS",
        "pull_request_template.md",
        ".github/pull_request_template/*.md",
    ],
    "telemetry": [
        "agent-events.jsonl",
        "agent-traces.jsonl",
        "traces/*.jsonl",
        "otel-collector*.yaml",
        "agent-events.schema.json",
    ],
}


def inventory(names, extra=None):
    extra = extra or {}
    check(
        isinstance(extra, dict) and extra.keys() <= PATTERNS.keys(),
        "Unknown inventory category",
    )
    patterns = {}
    for k, base in PATTERNS.items():
        values = extra.get(k, [])
        check(
            isinstance(values, list)
            and len(values) <= 50
            and all(0 < len(p) <= 128 and "**" not in p for p in values),
            "Bad patterns",
        )
        patterns[k] = [p.lower() for p in base + values]
    counts = Counter()
    found = ignored = duplicates = 0
    seen = set()
    for name in names:
        if not name:
            continue
        if name in seen:
            duplicates += 1
            continue
        seen.add(name)
        p = PurePosixPath(name.lower())
        check(
            not p.is_absolute() and ".." not in p.parts and "\\" not in name,
            "Supply repository-relative paths",
        )
        if set(p.parts[:-1]) & {
            ".git",
            ".venv",
            "venv",
            "node_modules",
            "vendor",
            "__pycache__",
            ".next",
        }:
            ignored += 1
            continue
        matches = [k for k, pat in patterns.items() if any(p.match(t) for t in pat)]
        counts.update(matches)
        found += bool(matches)
    n = len(seen) - ignored
    check(n, "No paths to inspect")
    return dict(
        scanned=n,
        matched=found,
        ignored=ignored,
        duplicates=duplicates,
        signals={k: counts[k] for k in patterns},
        adoption=None,
        delivery_effect=None,
        custom_patterns=bool(extra),
    )


def repository(path, extra=None):
    check((path / ".git").exists(), "Use the repository root or a plain inventory")
    env = {
        "PATH": os.defpath,
        "LC_ALL": "C",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_ALLOW_PROTOCOL": "",
        "GIT_NO_LAZY_FETCH": "1",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_OPTIONAL_LOCKS": "0",
    }

    def git(*args):
        p = subprocess.run(
            [
                "git",
                "--no-pager",
                "--no-replace-objects",
                "-c",
                "core.fsmonitor=false",
                "-c",
                "core.hooksPath=" + os.devnull,
                "-C",
                str(path.resolve()),
                *args,
            ],
            env=env,
            capture_output=True,
            timeout=45,
        )
        check(
            p.returncode == 0 and len(p.stdout) <= 32 * 1024**2,
            "Cannot read a bounded local Git inventory",
        )
        return p.stdout

    commit = git("rev-parse", "--verify", "HEAD^{commit}").decode().strip()
    raw = git("ls-tree", "-rz", "--name-only", commit)
    return digest(raw), dict(inventory(raw.decode().split("\0"), extra), commit=commit)
