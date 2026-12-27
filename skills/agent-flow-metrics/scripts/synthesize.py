"""Reissue frozen event metrics with explicitly scoped evidence and paired trials."""

import argparse
from datetime import datetime, timezone
from pathlib import Path

import actions
import evidence
import flow
import insights
import read_reports
import views
from common import VERSION, check, digest, loads, read, stamp, label


def checked_sources(notes, attachments):
    sources = notes["sources"]
    check(
        bool(sources) and set(sources) == set(attachments),
        "Supply each listed attachment exactly once",
    )
    for ref, row in sources.items():
        label(ref)
        check(
            set(row) == {"sha256", "locator"} and row["locator"].strip(),
            "Each source needs a locator",
        )
        check(
            digest(read(attachments[ref])) == row["sha256"],
            "Attachment changed. Reconcile the review again",
        )

    def refs(obj):
        check(
            obj.get("refs") and set(obj["refs"]) <= set(sources),
            "Missing source for finding",
        )

    refs(notes)
    check(
        notes.get("chapters") or notes.get("sensitivity") or notes.get("checks"),
        "Include at least one evidence-backed finding",
    )
    for chapter in notes.get("chapters", []):
        refs(chapter)
        check(
            set(chapter)
            <= {"refs", "title", "base", "notes", "rows", "columns", "placement"}
            and chapter["title"].strip()
            and chapter["base"].strip(),
            "Incomplete chapter",
        )
        check(
            chapter.get("placement", "operations")
            in ("operations", "trials", "before-time"),
            "Invalid placement",
        )
        check(
            ("columns" in chapter) == ("rows" in chapter)
            and ("rows" not in chapter or chapter["rows"]),
            "Incomplete table",
        )
    if notes.get("sensitivity"):
        refs(notes["sensitivity"])


def synthesize(raw, product, lang, panel=None, notes=None, attachments=None):
    m = loads(raw)
    cut = stamp(m["cut"])
    check(
        m["schema"] == "flow.metrics/v1"
        and m["mode"] == "events"
        and "synthesis" not in m,
        "Use original event metrics",
    )
    d = m["data"]
    check(stamp(d["cut"]) == cut, "Conflicting event cutoffs")
    pt = lang.lower().split("-")[0] == "pt"
    check(
        pt or lang.lower().split("-")[0] == "en", "Use translation for other languages"
    )
    check(
        product.strip()
        and len(product) <= 70
        and "<" not in product
        and ">" not in product,
        "Invalid product",
    )
    when = cut.strftime("%d/%m/%Y · %H:%M UTC" if pt else "%Y-%m-%d · %H:%M UTC")
    b = views.build("events", d, lang, product, when)
    t, _ = insights.language(b)
    meta = dict(
        version=VERSION,
        events_sha256=digest(raw),
        panel_sha256=digest(panel) if panel else None,
    )
    trials = []
    if panel:
        data = read_reports.parse(panel.decode("utf-8-sig"))
        check(
            data.get("layout") == "embedded-panel",
            "Expected a paired experiment dashboard",
        )
        meta["panel"] = data["insights"]
        trials = evidence.lab(b, meta["panel"])
        check(trials, "No comparable panel evidence")
        b["limits"].append(
            t(
                "Panel trials describe matched tasks only. Their counts, tokens and clocks are separate from operations.",
                "Os ensaios do painel usam tarefas pareadas. Seus volumes, tokens e tempos ficam separados da operação.",
            )
        )
    if notes is not None:
        check(
            notes["schema"] == "flow.review/v1"
            and notes["events_sha256"] == meta["events_sha256"]
            and notes["panel_sha256"] == meta["panel_sha256"]
            and notes["lang"] == lang,
            "Review and evidence do not match",
        )
        checked_sources(notes, attachments or {})
        meta["review"] = notes
        if d["priority"] in ("coverage", "quality", "timing"):
            check(
                not any(
                    k in notes
                    for k in ("title", "action", "cards", "details", "situation")
                ),
                "Resolve outstanding coverage, quality or timing gaps before changing the main recommendation",
            )
        for key in ("title", "situation", "source", "excluded", "label"):
            if key in notes:
                check(notes[key].strip(), "Empty review text")
                b[key] = notes[key]
        if "action" in notes:
            check(set(notes["action"]) == actions.FIELDS, "Use all six action fields")
            b["action"] = notes["action"]
        if "cards" in notes:
            b["cards"] = notes["cards"]
        if "details" in notes:
            b["details"] = notes["details"]
        for key, value in notes.get("labels", {}).items():
            check(key in b["labels"] and value.strip(), "Invalid report label")
            b["labels"][key] = value
        for ch in b["chapters"]:
            scope = ch.get("coverage_for")
            if scope and scope in notes.get("names", {}):
                names = notes["names"][scope]
                group = d["scopes"][scope]["by"]["task_class"]
                check(
                    set(names) == set(group) and len(set(names.values())) == len(names),
                    "Class names must map one to one",
                )
                ch.update(insights.coverage(group, b, names))
        sensitivity = notes.get("sensitivity")
        head = []
        if sensitivity:
            g = d["scopes"][sensitivity["scope"]]["timeline"]["cohorts"][
                sensitivity["cohort"]
            ]
            check(
                g["items"] == g["timed"] and g["timed"] == sensitivity["items"],
                "Check sensitivity cohort",
            )
            head.append(
                insights.partition(
                    g, b, sensitivity["title"], sensitivity, sensitivity.get("names")
                )
            )
        extra = {"before-time": [], "operations": [], "trials": []}
        for chapter in notes.get("chapters", []):
            extra[chapter.get("placement", "operations")].append(chapter)
        # The original time reconciliation and coverage remain visible in every synthesis.
        if sensitivity:
            b["chapters"] = [
                ch
                for ch in b["chapters"]
                if ch.get("partition_for")
                != [sensitivity["scope"], sensitivity["cohort"]]
            ]
        b["chapters"] = (
            head
            + extra["before-time"]
            + b["chapters"]
            + extra["operations"]
            + trials
            + extra["trials"]
        )
        if "checks" in notes:
            check(
                1 <= len(notes["checks"]) <= 10
                and all(
                    isinstance(pair, list)
                    and len(pair) == 2
                    and all(isinstance(w, str) and w.strip() for w in pair)
                    for pair in notes["checks"]
                ),
                "A check needs a label and an explanation",
            )
            b.setdefault("checks", [])[0:0] = notes["checks"]
        if "limits" in notes:
            check(
                len(notes["limits"]) >= 2 and all(v.strip() for v in notes["limits"]),
                "Provide scoped limitations",
            )
            b["limits"] = notes["limits"] + b["limits"]
    else:
        check(not attachments, "Attachments need a review")
        b["chapters"] += trials
    m["synthesis"] = meta
    return m, b


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("events", type=Path)
    p.add_argument("--panel", type=Path)
    choice = p.add_mutually_exclusive_group()
    choice.add_argument("--notes", type=Path)
    choice.add_argument(
        "--draft",
        action="store_true",
        help="Write a review template with source fingerprints to --out",
    )
    p.add_argument("--source", action="append", default=[], metavar="ID=PATH")
    p.add_argument("--product", required=True)
    p.add_argument("--lang", default="en")
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()
    files = {}
    for entry in args.source:
        key, sep, path = entry.partition("=")
        check(sep and key not in files, "Use unique ID=PATH references")
        files[key] = Path(path)
    raw = read(args.events)
    panel = read(args.panel) if args.panel else None
    if args.draft:
        from common import dump

        check(files, "Include a source for the review")
        synthesize(raw, args.product, args.lang, panel)
        draft = dict(
            schema="flow.review/v1",
            lang=args.lang,
            events_sha256=digest(raw),
            panel_sha256=digest(panel) if panel else None,
            sources={
                label(k): dict(sha256=digest(read(path)), locator="")
                for k, path in files.items()
            },
            refs=list(files),
            chapters=[dict(refs=list(files), title="", base="", notes=[])],
        )
        with args.out.open("x", encoding="utf-8") as fh:
            fh.write(dump(draft))
        return
    m, b = synthesize(
        raw,
        args.product,
        args.lang,
        panel,
        loads(read(args.notes)) if args.notes else None,
        files,
    )
    flow.deliver(
        m, b, args.out, datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    )


if __name__ == "__main__":
    main()
