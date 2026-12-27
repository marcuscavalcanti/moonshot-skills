# Local outputs · v1

Each run creates a **new** directory. Keep real reports private. Never commit raw evidence by default.

| File | Purpose |
| --- | --- |
| `metrics.json` | Stable English keys, schema, version, input SHA-256, policy, cutoff and mode-specific data. A repo fingerprint covers tracked names, not file contents. |
| `brief.json` | Localizable report copy with underlying values. |
| `report.html` | Decision, evidence, limits and experiment. Only the bundled font link can request external resources in a browser. Block network access for sensitive viewing. |
| `report.md` | Same brief for a project note. |
| `actions.json` | One local proposal bound to the metrics file digest. |
| `coverage.json` | Written by `collect` next to the events. The report shows it first when its `events_sha256` matches the file measured, and says so when it does not. |
| `checker.txt` | Design checker output and exit code. Visual checks remain separate. |

`null` means no defensible measurement. Fractions provide k, n and ratio, null when n is zero. A subtotal reports known_sum, observed and total. Inspect `data.scopes`, `data.flows`, `data.comparisons`, `data.grouped` or `data.segments` for the relevant level. Display the denominator and any excluded cases in the response.

## Reading the evidence

For events, start with `data.priority` and the reconciliation controls. If the priority is `coverage` or `timing`, report `data.provisional` as a finding that complete records can still change. Inspect `scopes.*.timeline.cohorts` for delivered, open and other outcomes. Use `eligible_after_window`, `too_recent` and `verified_after_window` together. Scores apply only to assessed labels. Check `unscored_labels` before relying on accuracy. Human minutes apply only to timed decisions.

For a study, `data.insights.experiments` reports variant pairs, distinct bases, unmatched rows and coverage per measure. Read the independent result on its own subset. Known sums are subtotals. For trends, a missing rate difference means at least one period could not support it. Compare only runs with compatible cohorts, clocks and measurement contracts.

### Charts in event reports

| Section | What it counts | What it does not say |
| --- | --- | --- |
| What entered this report | Every agent turn that started in the window, once, linked or with the reason it was left out. Merges linked to a request. | Work the machine never saw. |
| How many were delivered, and how soon | `delivered_within`. Requests opened at least 24 hours, 3 days or 7 days before the cutoff, unfinished ones included. | An agreed deadline. Each line has its own base, so a later line can hold fewer deliveries. |
| Where did the tokens go | `tokens_by_end`. Recorded tokens in requests delivered, reverted or failed in a later check (`undone`), ended without delivery and still open. `null` means that no attempt of the group recorded tokens. | Value. This is efficiency. It rises when only easy requests are taken, and work redone under another request looks lost. |
| How the time is split | `timeline.cohorts.*.seconds`. Agent work, recorded waits by reason and the rest. `wait_requests` counts the requests behind each reason `with_waits` the timed ones with any recorded wait and `with_waits_untimed` those whose waits cannot be counted for lack of complete times. | That the other requests never waited. A group without recorded waits shows no data. |
| Where the unexplained time falls | `timeline.cohorts.*.gaps`. The event on each side of every gap. | Why. A gap is never called a queue. |
| How long open requests have been quiet | `idle`. Time since the last recorded turn. | Abandonment. |
| How long from merge to live | `live`. Only deliveries with a release record. | Which part was a chosen wait. |
| Automatic permission checking | `checks`. Turns, time and tokens of one agent checking whether another may run something. | Whether the checks were worth it. |

A percentage appears only with 20 cases or more, always beside its count. Shares of time and tokens are parts of a stated total. The report compares nothing between groups and claims no cause.

### Show it without the HTML

`python3 scripts/flow.py show REPORT_DIR` prints the same numbers as Markdown with text charts, up to about 7,500 bytes. It says how many sections are only in the HTML and where the HTML is. Add `--ascii` if the bars look broken. The plugin also has a command for it: `/moonshot-skills:flow-report FOLDER` in Claude Code and `$moonshot-skills:flow-report FOLDER` in Codex.

## Before recommending a change

A correct count can still support bad advice. Answer these five questions from the source, not from the report. Give the answers with the recommendation.

| Check | Question | If it fails |
| --- | --- | --- |
| Meaning | What does each field record and leave out? Read the code or the contract that writes it. | Rename the finding to what the field measures. An empty list of exceptions is not an absence of approvals. A source without wait events cannot show that nobody waited. |
| Origin | Does the summary match the events that produced it? Recount at least one case by hand. | Fix the count first. |
| Current state | Does the remedy already exist, live or planned? Search the rules, the backlog and past decisions. | Drop it, or measure the one in use. |
| Eligibility | How many past cases could the change have reached? Set aside rehearsals and deliberate delays, and count them separately. | With a handful of cases, describe them one by one. Do not propose a comparison of rates. |
| Effect | Can the chosen measure move if the change works? | Pick a measure that starts where the change can act. An alert that fires after four hours cannot keep that wait under four hours. Measure the time that remains after it could fire. |

If you cannot answer a check, say which one and offer the recommendation as a question. List what you dropped and why. A discarded recommendation is a result.

## Project review

Use one directory per study, for example `.agent-flow/2026-01-31-review-policy/`. Keep it outside the checkout until authorized. Link the decision note and action ID from the existing issue or design record through your normal review process. Prefer a reference to controlled evidence over raw logs.

1. Review the baseline, expected change, metric, quality guardrail, stop rule and rollback with a human or LLM. Record dissent. The proposal is inert.
2. Save a separate snapshot for each event. Example from the skill directory, replacing paths and time with actual evidence.

```sh
python3 scripts/flow.py advance study/actions.json --state reviewed \
  --actor human --ref decision-42 --reason "Approve a local trial only" \
  --at 2030-02-01T10:00:00Z --out study/reviewed.json
```

3. Allowed transitions are proposed → reviewed → released → used → benefit_verified. A human or LLM can record reviewed or rejected before release. Only a human can attest release, actual use, a verified benefit or rolled_back. Use an independent release receipt, usage trace, and repeat comparison with unchanged guardrails. Reuse of the same evidence reference across transitions is rejected.
4. Keep unadopted releases and negative results visible. Compare equivalent new observations to the frozen baseline. A change in a judge, model, effort, cohort or exposure requires a separate analysis. An operator declaration is not a digital signature. Verify the cited record manually. The command never applies the proposal.
