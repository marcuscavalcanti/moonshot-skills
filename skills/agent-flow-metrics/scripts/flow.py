#!/usr/bin/env python3
"""Measure local evidence and prepare a decision. Never send data or modify the source."""

import argparse
import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import actions
import contrasts
import sessions
import timeline
import reach
import events
import read_reports
import report
import sources
import studies
import views
from common import (
    VERSION,
    check,
    csv_rows,
    digest,
    dump,
    json_lines,
    loads,
    read,
    stamp,
)


def collect(a, cut):
    mode = a.mode
    policy = {}
    if a.policy:
        check(
            mode in ("cases", "repo", "inventory"),
            "Policy applies only to cases or inventory",
        )
        policy = loads(read(a.policy))
        check(isinstance(policy, dict), "Policy must be an object")
    if mode == "sessions":
        try:
            fingerprint, data = sessions.extract(a.source)
        except (OSError, TypeError, ValueError, KeyError, AttributeError):
            raise ValueError(
                "Invalid or inconsistent telemetry. Check the sessions contract."
            ) from None
    elif mode == "repo":
        fingerprint, data = sources.repository(a.source, policy)
    else:
        raw = read(a.source)
        fingerprint = digest(raw)
        if mode == "study":
            data = contrasts.study(loads(raw))
        elif mode == "graph":
            data = dict(layout="graph", graph=reach.graph(loads(raw)))
        elif mode == "trends":
            data = timeline.trends(csv_rows(raw))
        elif mode == "inventory":
            data = sources.inventory(raw.decode("utf-8-sig").splitlines(), policy)
        elif mode == "teams":
            data = studies.association(csv_rows(raw))
            data["outcome"] = a.outcome
            if a.unit:
                check(
                    1 <= len(a.unit) <= 64
                    and all(c.isalnum() or c in " -/." for c in a.unit),
                    "Use a short unit",
                )
                data["unit"] = a.unit
            check(not a.unit or a.outcome, "Specify outcome with the unit")
        elif mode == "cases":
            data = studies.cases(csv_rows(raw), cut, a.window, a.baseline, policy)
        elif mode == "events":
            data = events.measure(
                json_lines(raw), cut, a.selection, a.expected, a.window, a.starts
            )
        elif mode == "reviews":
            data = studies.reviews(json_lines(raw))
        elif mode == "daily":
            data = sources.daily(loads(raw))
        else:
            data = read_reports.parse(raw.decode("utf-8-sig"))
    check((not a.unit and not a.outcome) or mode == "teams", "Use units with teams")
    check(a.baseline is None or mode == "cases", "Baseline requires cases")
    check(
        mode == "events"
        or (a.expected is None and a.starts is None and a.selection == "unknown"),
        "Use selection and expected counts with events",
    )
    return dict(
        schema="flow.metrics/v1",
        version=VERSION,
        mode=mode,
        cut=cut.isoformat(),
        source_sha256=fingerprint,
        policy=policy or None,
        data=data,
    )


def deliver(metrics, brief, out, when):
    check(not out.exists(), "Choose a new output directory")
    out.parent.mkdir(exist_ok=True, parents=True)
    body = dump(metrics)
    item = actions.create(brief["action"], digest(body.encode()), when)
    with tempfile.TemporaryDirectory(prefix=".flow-", dir=out.parent) as work:
        tmp = Path(work)
        for name, value in [
            ("metrics.json", body),
            ("actions.json", dump(item)),
            ("brief.json", dump(brief)),
            ("report.md", report.markdown(brief)),
            ("report.html", report.render(brief)),
        ]:
            (tmp / name).write_text(value, encoding="utf-8")
        message = report.verify(tmp / "report.html")
        (tmp / "checker.txt").write_text(message, encoding="utf-8")
        check(not out.exists(), "Do not replace a report")
        tmp.rename(out)
    print(message.strip())
    print(out / "report.html")


def run(a):
    if a.mode == "advance":
        item = actions.advance(
            loads(read(a.source)), a.state, a.actor, a.ref, a.reason, a.at
        )
        with a.out.open("x", encoding="utf-8") as f:
            f.write(dump(item))
        print(a.out)
        return
    if a.mode == "translate":
        original = loads(read(a.source / "brief.json"))
        b = views.localize(original, loads(read(a.copy)), a.lang)
        deliver(
            loads(read(a.source / "metrics.json")),
            b,
            a.out,
            datetime.now(timezone.utc).isoformat(),
        )
        return
    cut = stamp(a.at) if a.at else datetime.now(timezone.utc).replace(microsecond=0)
    metrics = collect(a, cut)
    lang = a.lang.lower()
    check(
        lang.split("-")[0] in ("pt", "en"),
        "Generate a base and use translate for other languages",
    )
    check(
        a.product.strip()
        and len(a.product) <= 70
        and not any(c in a.product for c in "\r\n<>[]"),
        "Use a short plain product name",
    )
    when = cut.strftime(
        "%d/%m/%Y · %H:%M UTC" if lang.startswith("pt") else "%Y-%m-%d · %H:%M UTC"
    )
    b = views.build(a.mode, metrics["data"], a.lang, a.product, when)
    if (
        a.example
        or a.source.resolve().parent
        == Path(__file__).resolve().parent.parent / "examples"
    ):
        b["label"] = (
            "Exemplo sintético" if lang.startswith("pt") else "Synthetic example"
        )
        metrics["synthetic"] = True
    deliver(
        metrics, b, a.out, datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    )


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    sub = parser.add_subparsers(dest="mode", required=True)
    for mode, desc in [
        ("repo", "Inspect tracked path names at local HEAD"),
        ("inventory", "Read one relative path per line"),
        ("teams", "Explore team associations in CSV"),
        ("cases", "Compare original cases in CSV"),
        ("events", "Reconcile event JSONL"),
        ("reviews", "Check review pairs in JSONL"),
        ("study", "Compare matched trials, effort, rechecks and preparation"),
        ("graph", "Trace declared dependencies and reconcile the queue"),
        ("trends", "Compare each team to its own previous period"),
        ("sessions", "Audit selected Codex or Claude JSONL exports"),
        ("daily", "Reconcile a daily aggregate JSON export"),
        ("dashboard", "Read a supported HTML snapshot"),
    ]:
        p = sub.add_parser(mode, help=desc)
        p.add_argument("source", type=Path)
        p.add_argument("--out", type=Path, required=True, help="New directory")
        p.add_argument(
            "--starts", type=int, help="Independent count of original starts for events"
        )
        p.add_argument("--product", default="Agent Flow Metrics")
        p.add_argument("--lang", default="en", choices=["en", "pt", "pt-BR"])
        p.add_argument(
            "--at",
            help="As-of timestamp with UTC offset. Required for cases and events.",
            required=mode in ("cases", "events"),
        )
        p.add_argument(
            "--window", type=int, default=168, help="Minimum follow-up in hours"
        )
        p.add_argument(
            "--expected",
            type=int,
            help="Exclusive source attempts for events at cutoff",
        )
        p.add_argument(
            "--selection",
            choices=["all-starts", "published-only", "unknown"],
            default="unknown",
        )
        p.add_argument("--unit", help="Display unit in the report language, for teams")
        p.add_argument(
            "--outcome",
            choices=["throughput", "lead-time"],
            help="Direction of delivery for teams",
        )
        p.add_argument(
            "--example", action="store_true", help="Mark a synthetic example"
        )
        p.add_argument("--baseline", help="Reference flow in cases")
        p.add_argument(
            "--policy",
            type=Path,
            help="Financial basis for cases, extra patterns for inventory",
        )
    p = sub.add_parser("translate", help="Render a localized copy of an existing brief")
    p.add_argument("source", type=Path)
    p.add_argument("--copy", type=Path, required=True)
    p.add_argument("--lang", required=True)
    p.add_argument("--out", required=True, type=Path)
    p = sub.add_parser(
        "advance", help="Record a supplied review or outcome in a new JSON file"
    )
    p.add_argument("source", type=Path)
    for k in ("state", "actor", "ref", "reason", "at"):
        p.add_argument("--" + k, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        run(args)
    except (
        KeyError,
        AttributeError,
        IndexError,
        TypeError,
        RecursionError,
        OverflowError,
        UnicodeError,
        subprocess.TimeoutExpired,
    ):
        parser.error("Inconsistent or unsupported input. Check references/inputs.md")
    except (ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
