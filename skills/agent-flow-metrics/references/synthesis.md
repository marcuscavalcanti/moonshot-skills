# From several sources to one decision

Keep one primary cohort. Use distinct comparisons for the ledger, tests and follow-up. Write all display text in the reader's language. The reviewer can be a human or an agent. This process does not require a remote model.

## Read the evidence first

1. Inventory the files the user supplied. For each, record its cutoff, population, units, completion rule and selection. Inspect individual PDF pages and the visible text of HTML as well as supported embedded data. Never execute scripts from an export. A diagram shows an intended handoff. Verify that handoff with an event before attributing latency.
2. Reconcile the original count of requests and exclusive attempts. Map retries to original requests and keep preparation, execution and review distinct. Entered the main branch, deployed, used and still working after follow-up are different outcomes. A field listing exceptions can omit routine approvals by design.
3. Look up existing controls, the date each became effective and the events each could have affected. An alert that fires after four hours cannot prevent the threshold crossing. Count delivery of the alert and remaining time after it. Include pending, deferred and suppressed cases separately.
4. Try to reverse the headline. Show the raw and adjusted figures for one influential request or one measured interval. Keep the rest of the request. Count overlapping intervals once for wall time. A request can be closed while another is open and waiting. Neither clock measures human labor or spare capacity.
5. Compare the selection of calls with and without usage, including failures. Distinguish task families from repeated trials. Reassess the same outputs before spending more to regenerate them. Include setup, matched baselines, independent failures and repeat variability.
6. Trace a concrete case to its source. Resolve disagreements where possible. Otherwise quantify the disagreement, state what missing event would reconcile it and keep the two clocks separate. Never recommend a redundant control. Put any caveat that changes a decision directly in the HTML and Markdown.

## Reissue a frozen report

Run from the skill directory. Use a new output path. A normal events run already reports closed time, overlapping request lifetimes, sensitivity to the largest per-request human wait total, and failed-call coverage where measured.

```sh
python3 scripts/synthesize.py runs/current/metrics.json \
  --product "Delivery" --lang en --panel paired-trials.html --out runs/combined
```

The original must be an events-mode `flow.metrics/v1` file. The optional `--panel` flag reads the supported embedded experiment panel offline. It adds comparable rechecks, effort, guide, second-review, setup and sensitivity results. It never adds their totals to the event cohort. Unknown panel layouts fail. For another layout, inspect the attachment separately and cite verified facts using a review.

## Add reviewed findings from other sources

The agent running this skill prepares the review for the user. Never require them to handcraft JSON. Pin only the sources that informed a decision. Do not include raw messages, individual scores, identities or file paths in the text. When the input is mutable, take a private snapshot before reading it.

```sh
python3 scripts/synthesize.py runs/current/metrics.json --product "Delivery" \
  --lang en --source ops=notes.md --source check=weekly.pdf \
  --draft --out review.json

# After reconciling the sources, fill each locator, title, base and note.
python3 scripts/synthesize.py runs/current/metrics.json --product "Delivery" \
  --lang en --source ops=notes.md --source check=weekly.pdf \
  --notes review.json --out runs/reviewed
```

Supply the same optional panel on both invocations. Each source needs a concrete locator such as a page, section or event range. The template records SHA-256 fingerprints. A changed input requires a fresh review. Fingerprints verify identity only. Independently recompute the numbers and check the interpretation.

A `flow.review/v1` file holds the generated source map, language, event and panel digests, and the following review fields.

- `refs` lists sources behind the overview. Each chapter and sensitivity check has its own `refs`. Mention the source and cohort visibly in its base or explanation.
- `chapters` contains objects with `title`, `base`, `refs` and optional `notes` (paragraphs), `columns` with `rows` (2–5 columns, up to 15 rows, null for unavailable), and `placement` (`before-time`, `operations` or `trials`). Use a question or conclusion as the title and a short source and denominator as the base.
- `checks` is an optional list of [label, explanation] pairs for the limits section. `limits` adds plain paragraphs. State the decision each gap blocks, the next eligible date and how to verify it.
- `sensitivity` can specify a measured interval. The following synthetic example removes only a 50-minute subset of recorded person wait in one fully timed delivery.

```json
{"scope":"product","cohort":"delivered","items":1,"reason":"person",
 "seconds":3000,"title":"What depends on one interval?",
 "caption":"The review log identifies one 50-minute wait. Keep the rest of the request.",
 "refs":["ops"]}
```

- `names` can map all task classes in a given scope to unique display names. Sensitivity `names` can relabel a wait reason only when the source identifies what it means.
- Optional `title`, `situation`, `label`, `source`, `excluded`, `cards`, `details`, `labels` and `action` use the same shapes as the original brief. An action needs change, hypothesis, measure, guardrail, stop and rollback. Unresolved source, outcome or timing priorities block replacement of the main recommendation. Keep original warnings and disclose uncertainty.
- `metrics.json` keeps the primary measurement and its original version. An additive `synthesis` contains the renderer version, frozen input fingerprints, panel aggregates and review. Keep this file private. The new proposal begins in `proposed` state and points to this combined evidence. Prior approvals never transfer.

Run the design checker and visual review. Compare HTML, Markdown and the proposed action against the same evidence. Deliver the report, provenance, checks and the most important decision in the user's language.
