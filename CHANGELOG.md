# Changelog

Changes follow [Semantic Versioning](https://semver.org/). Machine-readable contracts carry their own schema identifiers.

## Archived — 2026-12-28

The project is read-only. Version 0.6.0 is the last release. Later versions were tested against an agent without the plugin, did not do better and were not released. See the notice in the [README](README.md).

## [0.6.0] — 2026-12-27

- `collect` is new and **experimental**. Reports built from it say so, and its [known limits](skills/agent-flow-metrics/references/inputs.md#collect) are listed. The rest of the release does not depend on it.
- `collect` builds v1 events from local Codex and Claude Code sessions, Git history, an optional pull request export and an optional release record. It credits a delivery only with proof that the work was the item's, leaves out and counts what it cannot prove, and never supplies its own controls.
- `collect` dates each delivery by the state of the base that first held it, read from the base's own log. Taking the base into a branch and fast-forwarding the base to it no longer moves earlier deliveries to a later date or hides their merges.
- `collect` asks Git which branch a folder had open during each turn. Sessions can keep writing the branch they started on after the agent moves or switches, which credited work to the wrong request or to none. A name that Git's own record contradicts is not used.
- New workflow guide, one request per branch, with commands for Claude Code and Codex and a short rule for the agent. The report points to it when most turns could not be tied to a request.
- The report says how many open requests have branches without commits.
- `collect --item REGEX` counts one request that used several branches as one item. Without it, the report says that each branch counts as one request.
- `collect --waits FILE` reads recorded waits with their start, end, reason and source, and the report splits them out of the unexplained time. Sources stay in the private key. Waits that match no request, or more than one, are counted and not used.
- Two new wait reasons, `paused` and `next_step`. Each reason shows how many requests it held. A group without recorded waits shows no data, even when another group has them.
- `collect --exclude REGEX` leaves out branches that are not requests, such as release bundles, and counts their turns.
- Event reports have charts. They show what entered the report, how many requests were delivered and how soon with the unfinished ones counted, where the tokens went, which events surround the unexplained time, how long open requests have been quiet, the time from merge to live and the share of automatic permission checks.
- A percentage needs at least 20 cases and always comes with its count. A small part never reads as 0% and an incomplete one never reads as 100%.
- `show` prints a finished report as Markdown with text charts. The new `flow-report` skill brings it into the conversation in Claude Code and Codex.
- Attempts accept the kind `check` and `published` accepts `live_at`.
- The main finding names the product or process it belongs to. A file without wait events shows no data for documented waits in every section.
- While coverage or timing is incomplete, the event report keeps that check first and now shows the main finding below it, marked as provisional. `data.provisional` carries it.
- A file without wait events now says so. The report no longer lets a zero documented wait read as nobody waited, and `collect` lists waits among what it does not collect.
- Five checks before any recommendation: meaning of the field, origin of the count, what already exists, how many cases the change could reach and whether the measure can show its effect.
- An attempt that began before its item closed may now end after it. Such streams were rejected before. The timeline counts only the part before the closure, while effort totals keep the whole attempt.
- Attempts accept the status `unfinished`, without an end time. `attempts.unfinished` counts them and their items stay out of the timeline.
- `--expected` and `observed_attempts` count work attempts only. Permission checks have their own total.
- Metrics saved by an earlier version without recorded waits now show no data for them instead of zero when reissued.
- An approved request without a recorded delivery is no longer described as a queue.
- Git has three minutes to answer each question instead of 45 seconds. When that is not enough, the command stops without writing and says so.
- Two consecutive reviews without blockers no longer count as an identical blocker set.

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

[0.6.0]: https://github.com/marcuscavalcanti/moonshot-skills/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/marcuscavalcanti/moonshot-skills/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/marcuscavalcanti/moonshot-skills/compare/v0.3.0...v0.4.0
