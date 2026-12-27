# Changelog

Changes follow [Semantic Versioning](https://semver.org/). Machine-readable contracts carry their own schema identifiers.

## [0.5.0] — 2026-12-26

- Account for closed intervals, concentration, concurrent request lifetimes and failed-call coverage in ordinary event reports. Replace the default notification suggestion with a check of the actual handoff and existing controls.
- Reissue a frozen event measurement with matched panel trials and a reviewed source map using `scripts/synthesize.py`. Keep source fingerprints, separate denominators and a fresh action in the output. The original event contract is unchanged.
- Render multiple findings, sensitivity tables and decision-specific limits in both HTML and Markdown. See the [review workflow](skills/agent-flow-metrics/references/synthesis.md).

## [0.4.0] — 2026-12-26

- Start with seven measurements and one reversible experiment. Event recommendations now depend on observed gaps, waits, blockers and outcome evidence.
- Separate open work at the cutoff from deliveries, timed activity from evidenced waits, and decisions from measured human minutes. Show the population old enough for follow-up.
- Add paired studies, independent rechecks, attempt accounting, setup costs, local session counters, within-team trends and dependency reach. Extend historical dashboard, daily and review readers.
- **Migration for events** — supply independent `--starts` and `--expected` controls with `--selection all-starts` for completion. Previously an attempt count alone could pass reconciliation. Use opaque display labels without slashes. Review [input changes](skills/agent-flow-metrics/references/additional-inputs.md) before comparing runs.

## [0.3.0] — 2026-12-26

- Compare model and effort settings on matched tasks, broken down by work class. Added a synthetic replay and a decision guide.
- Show observed stalls, test failures, token coverage, elapsed time and human effort in the report.
- Surface outcomes exclusive to each route, preserving unchecked cases. The v1 contracts gained additive transition and task-class totals.

## [0.2.0] — 2026-12-26

First public release of Agent Flow Metrics.

- Local repository inventory, team associations, paired workflows, review diagnostics, event traces and dashboard imports.
- Attempt reconciliation, verification windows, correct stops, independent task bases and traceable financial comparisons.
- English skill instructions, localized decision briefs and the bundled HTML design checker.
- A reviewable experiment with separate states for release, observed use and verified benefit.

### Migration from private prototypes

Use `scripts/flow.py` and map inputs to the [v1 contracts](skills/agent-flow-metrics/references/inputs.md). Preserve original evidence and run into a new output directory. Existing wrapper names, column names and summary keys may differ. Never merge old and new totals without checking the cohort.

[0.2.0]: https://github.com/marcuscavalcanti/moonshot-skills/releases/tag/v0.2.0

[0.3.0]: https://github.com/marcuscavalcanti/moonshot-skills/compare/v0.2.0...v0.3.0

[0.5.0]: https://github.com/marcuscavalcanti/moonshot-skills/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/marcuscavalcanti/moonshot-skills/compare/v0.3.0...v0.4.0
