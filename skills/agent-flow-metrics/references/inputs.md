# Input contracts · v1

UTF-8, up to 32 MiB per source. All examples are synthetic. Open files locally and keep records free of prompts, personal details and credentials. Use opaque identifiers of up to 120 ASCII characters, starting with a letter or digit. Following characters may also include `._+/:-` (use ASCII hyphen). Use a dot for decimal data and ISO timestamps with an explicit UTC offset. Empty optional CSV cells and absent optional JSON keys mean unknown. Preserve zero when it was observed.

For timelines, sessions, paired trials, periods and graphs, see [additional inputs](additional-inputs.md). The [first study](first-study.md) explains which evidence to collect first.

## repo / inventory

Pass the root of a trusted local Git checkout or a UTF-8 inventory with one repository-relative path per line. Git mode resolves HEAD once, then lists tracked names at that commit. It does not read working tree changes or execute hooks. For untrusted repositories use a supplied list of names. Common dependency and generated folders are excluded. Category patterns match path suffixes, case-insensitively. Pass `--policy` to extend matching, for example `{"telemetry":["internal/runs/*.jsonl"]}`. Valid keys are `instructions`, `routines`, `evaluations`, `tests`, `integration`, `review` and `telemetry`. A match suggests a question to ask.

## teams

[Example](../examples/teams.csv). Exactly `team,segment,signal,delivery`. One row per unique team during the same period. Supply a nonnegative, explicitly defined adoption signal and a nonnegative delivery measure. Use comparable exposure and opportunity. Define the direction and units of both in your decision note. Keep teams missing either measure in a separate exclusion count. See [method](method.md).

## reviews

[Example](../examples/reviews.jsonl). Exactly `base,case,rep,truth,first,second` in each JSON object. Base identifies the original task, case the version, rep a positive repeat number. Truth is independently labeled `clean`, `defect` or `unknown`. Each review is `pass`, `missing`, `flag` (blocked, diagnosis unknown), `hit` (confirmed target defect) or `other` (different reason on defective code). Missing pairs are counted and excluded. Only defects with two classified reasons enter diagnostic rates. Always report clean controls and missing reasons.

## cases

[Example](../examples/cases.csv). One row per original case per flow as of `--at`. A matched pair must share case, kind and base. Use `--baseline NAME` and supply the reference alongside alternatives.

| Columns | Contract |
| --- | --- |
| `case,flow,kind,state` | Required. State is open, dropped, delivered, held, abstained or reverted. |
| `base,cohort,reviewer` | Task family, exposure protocol and judge IDs. Absent base defaults to case. |
| `elapsed_min,human_min,rounds,stalls,progress_ref` | Minutes and counts. Stalls require evidence and cannot exceed transitions. |
| `check,delivery_at,checked_at,check_ref,verifier` | good, bad or unknown. Require independent verifier, dates and a reference tied to the delivered version. Default window 168 hours. |
| `expected,observed,edited,decision_ref` | deliver or stop, yes or no edits, independent evidence. Stopping correctly requires held or abstained with no edits. |
| `first_pass,tests,failures,open_issues` | First-pass 0 or 1, other fields nonnegative counts. |
| `tokens,cost,stall_cost,cost_kind,currency,cost_ref` | Totals including failures. Basis paid, measured, estimated or allocated. Three-letter currency code. |

A financial comparison requires complete matching, all costs paid with distinct attributable evidence, one currency, and an explicit [policy](../examples/policy.json). Declare the observation horizon, full operating cost and all cases. Supply the separate investment, incremental benefit and their references to compute cash ROI. The runner cannot authenticate external evidence or infer missing ledger rows. Review the source before relying on declarations.

## events

[Example](../examples/events.jsonl). One object per line. Pass `--at`, an independent count of original requests `--starts N`, the independent exclusive attempt total `--expected N`, and `--selection all-starts|published-only|unknown`. The default selection is unknown. Without a complete reconciled all-starts sample the completion fraction stays null. Supply only untimed attempts known to belong to the cutoff. The cutoff excludes later timed events.

- All events have `id` (unique), `item`, `type` and `at`. Only attempts may lack a timestamp. Order ties in the intended sequence. Use one `opened` with scope `product` or `factory` per original request. Optional `expected` is deliver or stop.
- `attempt` requires status ok, failed or cancelled. Options include phase, role, cycle, attempt, started_at, seconds, kind (run, recovery, work), model (confirmed served only), provider, planned_model, effort. Preserve original positive indices within phase, role and cycle. Omit unknowns. Untimed records contribute counts and any observed usage, never invented intervals.
- Link a child with `parent` pointing to an attempt on the same item. Set the parent's `inclusive` to true for a roll-up, false for separately measured overhead. Require all exclusive children. Reconcile inclusive totals independently. Any missing component makes the subtotal a lower bound.
- `usage` carries input (new tokens), output, cache_read and cache_write separately. Token totals include input plus output only. `cost` contains kind (same bases as cases), amount and currency. Alternatively use kind and usd. Provide `before`, `after`, `new_evidence` (boolean) and an opaque `evidence` reference to assess progress.
- `review` has decision changes or accept. `approved` is distinct from `published`. Use `version` on publication, plus the same version, check good or bad, independent true and evidence on `verify`. Use `reverted` and `reopened` explicitly. A new delivery restarts the verification clock. Other outcomes are discarded, held and abstained. Attach independent decision evidence to an outcome, and `edited:false` for a correct stop.

## Existing exports

`daily` reads a published-day aggregate with `days` and `rows`. Each day includes day, n (valid roles), attempts, active and after (seconds). Rows use day, k (role), i (original attempt), reason (ok or failure code), optional dur, usage, cost and verified model. Compare the raw rows with day-level counts. [Example](../examples/daily.json).

`dashboard` reads known snapshots without running scripts. Supported layouts are a labeled configuration guide, a versioned workflow map, a review panel (`d`), an overlapping-window report (`janela-dados`) and a paired comparison (`numbers`). These adapters are format-specific. Verify the source window manually. The report time is the reading timestamp. Export normal events or cases for other layouts. Never treat an aggregate as reconstructed event history.
