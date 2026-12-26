# Local outputs · v1

Each run creates a **new** directory. Keep real reports private. Never commit raw evidence by default.

| File | Purpose |
| --- | --- |
| `metrics.json` | Stable English keys, schema, version, input SHA-256, policy, cutoff and mode-specific data. A repo fingerprint covers tracked names, not file contents. |
| `brief.json` | Localizable report copy with underlying values. |
| `report.html` | Decision, evidence, limits and experiment. Only the bundled font link can request external resources in a browser. Block network access for sensitive viewing. |
| `report.md` | Same brief for a project note. |
| `actions.json` | One local proposal bound to the metrics file digest. |
| `checker.txt` | Design checker output and exit code. Visual checks remain separate. |

`null` means no defensible measurement. Fractions provide k, n and ratio, null when n is zero. A subtotal reports known_sum, observed and total. Inspect `data.scopes`, `data.flows`, `data.comparisons`, `data.grouped` or `data.segments` for the relevant level. Display the denominator and any excluded cases in the response.

## Reading the evidence

For events, start with `data.priority` and the reconciliation controls. Inspect `scopes.*.timeline.cohorts` for delivered, open and other outcomes. Use `eligible_after_window`, `too_recent` and `verified_after_window` together. Scores apply only to assessed labels. Check `unscored_labels` before relying on accuracy. Human minutes apply only to timed decisions.

For a study, `data.insights.experiments` reports variant pairs, distinct bases, unmatched rows and coverage per measure. Read the independent result on its own subset. Known sums are subtotals. For trends, a missing rate difference means at least one period could not support it. Compare only runs with compatible cohorts, clocks and measurement contracts.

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
