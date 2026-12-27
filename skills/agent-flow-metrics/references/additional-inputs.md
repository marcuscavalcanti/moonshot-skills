# Additional inputs and evidence checks

All examples are synthetic. Run commands from the skill directory. Supply only the explicitly authorized data. Input IDs, route names, trial labels, team codes and group names must be opaque and safe to display. Use one snapshot per file.

## Events and elapsed time

Start with [a worked handoff](../examples/handoffs.jsonl).

```sh
python3 scripts/flow.py events examples/handoffs.jsonl \
  --at 2026-03-12T00:00:00Z --starts 1 --expected 2 --selection all-starts \
  --out /tmp/flow-handoffs
```

`--starts` is the independent count of original items at the cutoff. `--expected` counts exclusive attempt records. Do not calculate these controls from the export being checked. Missing controls leave coverage unverified. An event of type `wait` requires `started_at`, `at`, `evidence` and a `reason` of `person`, `queue`, `provider`, `ci`, `capacity`, `paused`, `next_step` or `other`. [What each one means](inputs.md#collect). Use an attempt for work such as running tests. Record waits separately only when their cause is observed.

In the timeline, overlapping attempts count once per item. The scope-wide `attempts.active_s` is a different clock. It counts overlapping work across all requests in that scope just once. Work takes precedence over simultaneous waits. The overlap is reported separately. Multiple simultaneous wait causes share a separate bucket. The partition separates deliveries, requests open at the cutoff and other outcomes. It requires bounded attempts with no index gaps. Declare only active intervals as attempts. An inclusive parent contributes to the interval union while its exclusive children carry the bill. Time closed before reopening stays separate. Partial sources remain partial. It measures the sum of item timelines, which can exceed calendar time. The unexplained remainder includes human activity without timed intervals. Time to approval or time after the last agent cannot be assumed idle.

- On a review, `blockers` is the full set of open issue IDs at that point. Include `evidence`. An omitted set breaks continuity. A newly visible issue need not have been caused by the previous fix.
- On a failed attempt or change request, `origin` can be `request`, `evaluation`, `tool`, `context`, `model`, `environment` or `unknown`. Attach evidence. These are events rather than unique defects.
- On review, approval, publication, hold, discard or abstention, an optional `actor` is `human`, `automatic`, `delegated` or `unknown`. Supply `evidence`. Use `human_min` only for a human actor. Omit an unmeasured duration.
- Work per verified result includes all exclusive attempts within the scope. It requires a complete all-starts observation, known start and attempt totals, no open or approved work, verified published results and complete coverage of the particular resource. Results in other terminal states remain in the effort numerator.
- The priority is a triage heuristic. Coverage problems, post-release failures and incomplete timing take precedence. Then check large gaps, waits, repeated blockers, missing follow-up, pending approval and failed attempts. A recommendation is a proposed test. While coverage or timing is incomplete, that check stays first. `provisional` then names the next finding in the same order, and the report shows it right below with the groups it holds for and what is missing. It is null when the records are complete or nothing stands out.

## Paired trials and accounting

`study` takes a JSON object with `schema` equal to `flow.study/v1` and at least one section. See [the fixture](../examples/study.json). Each section can have a different population. Do not sum across sections.

| Section | Required records |
| --- | --- |
| `experiments` | Map of a safe experiment name to rows. One row per `case`, positive `rep` and `arm` (reference or candidate). Provide `base` and at least one observed value from `seconds`, `tokens`, `passed` (boolean). Use one class and protocol per comparison. |
| `attempts` | Globally unique `attempt`, logical `execution`, timestamp `at`, boolean `valid`, optional `seconds` and `tokens`. Distinct timestamps are required within an execution. Two simulations discard invalid rows or keep only the last. They overlap. |
| `stages` | One exclusive row per `base`, `phase` (setup or build), `slot` and `arm`. Both phases and matched slots are required. Include observed work and optional boolean `passed` on builds. |
| `blockers` | Disjoint open-issue bins with a safe `group` label, `approved`, `observations` and total `hours`. Each approval and hour must belong to the same group. These data do not establish how many items to cut. |
| `decisions` | Unique `decision` and `actor` as in events. Supply the real decision maker, independent of the account that ran the command. |

Use nonnegative seconds and new input plus output tokens throughout. The experiment shows matched differences per covered measure. Each base is omitted once to test sensitivity. Repetitions share a base. This check is descriptive. For an independent recheck, supply an opaque immutable `artifact` reference and a `recheck` object with the very same `artifact`, a shared `suite` ID, `independent: true`, and the full list `failed` of distinct failed check IDs. An empty list means all checks ran and passed. Omit unobserved rechecks. The caller must verify artifact identity, suite completeness and independence. The runner checks the supplied links.

## Sessions

`sessions` reads an explicitly selected local JSONL file or a directory of up to 2,048 directly contained JSONL files. No implicit home directory scan, Git access, transcript output or upload. To link sessions to branches and merges, use [`collect`](inputs.md#collect) instead. Prefer a small export for one product. [Codex example](../examples/session.jsonl).

Codex needs a session header and cumulative `event_msg/token_count` readings. The final reading per file contributes input minus cached input plus output. Repeated snapshots are counted once. A reset or repeated session ID is rejected. Claude Code uses assistant message input plus cache creation plus output. Cache reads stay separate. Require an explicit `cache_creation_input_tokens` (including a measured zero) and a stable request or message identifier. Missing write counters count as gaps. Missing usage is unknown. The collector reports Codex and Claude separately. Observed time spans are neither active work nor queue time. A session export alone cannot measure task acceptance, actual served effort, independent checks or financial return. Use linked events for those questions.

## Trends and dependencies

`trends` uses [this CSV](../examples/trends.csv). For each team and class, supply two or more non-overlapping windows of equal length, using the same follow-up horizon and original starts. Report observed starts in `covered`, eligible starts, actual exposures, delivered items, items with follow-up, durable outcomes, positive staffed days and optional human minutes. A delivery counts in the cohort of its original start. Output shows within-team adjacent changes. Incomplete coverage suppresses the rate comparison. Never pool rows into an independent team count.

`graph` uses [this JSON](../examples/graph.json). Up to 2,000 unique features with `id`, `area` and `depends_on` list, and 20,000 distinct edges. Items have `item`, optional `feature`, and `state` in live, blocked, pending, in_progress or unknown. Repeated items must agree. A missing source is unknown. The report uses one-based feature positions in source order for local lookup. Reverse reach counts distinct dependents, excluding the origin even on cycles. It is a test selection hypothesis.

## Extended existing modes

Reviews accept optional `first_seconds`, `second_seconds`, `first_tokens`, `second_tokens`. Both orders use recorded decisions on the same versions. Daily replay uses the first observed attempt per role versus final coverage only when the observed role grid is balanced and there are no attempt gaps. A static role removal leaves the other roles unchanged. A threshold crossing measures availability alone.

Cases show open-issue groups. A supplied quality tolerance is compared to the observed point difference only with fully matched and independently checked cases under an unchanged reviewer and cohort. It is not an equivalence test. A paired benchmark reports the smallest integer number of acceptances needed at a fixed total time or estimated price to match the reference per acceptance. An unattainable result stays explicit.

For recognized dashboard snapshots the parser accepts only known layouts, joins independent checks to the original version and preserves separate cohorts for product and test timelines. A displayed pre-review gap can include uninstrumented proof steps. The historical display is not a substitute for explicit wait events. For experiment exports, valid paired effects exclude invalid attempts. Inspect per-arm coverage and pre-filter effort before drawing conclusions. Timelines for other outcomes are counted separately when only completions have a comparable breakdown.
