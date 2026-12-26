# How to decide what changed

Start with a question someone can act on. Choosing a review policy, buying additional capacity and changing an effort setting need different evidence.

## What counts

| Layer | Evidence | What remains open |
| --- | --- | --- |
| Availability | Named control in a repository snapshot | Did the agent receive that version before work? |
| Exposure | Trace linking a request, rule revision and first attempt | Was the rule followed? |
| Behavior | Independent decision, including warranted stops | Did the output survive real use? |
| Delivery | Original request linked to release and later check | Was the change adopted? |
| Benefit | Observed use, comparison, costs and guardrails | Does it transfer beyond the observed group? |

Different practices can sit at different layers. Keep this as a map of evidence and gaps. Adding files cannot raise a team score.

## A repeatable management study

1. Write a one-line hypothesis before inspecting outcomes. For example, early validation reduces median request-to-release time without increasing escaped failures. Set the observation period, baseline, maximum acceptable quality loss and stop condition first.
2. Define exposure per eligible request. Example signal = requests receiving the current rules **before** the first attempt divided by eligible starts. Reconcile the denominator with the queue. Document external tooling and missing traces. A file count cannot substitute for exposure.
3. Define one outcome. Throughput might be deliveries still verified seven days later per staffed week. Lead time runs from the original request to delivery. A lower lead time and higher throughput have opposite signs. Show the open tail and observation coverage alongside either. Keep person time, summed agent work, union of timed intervals and elapsed time separate.
4. Use one comparable period per team. Match work type, risk, size, team capacity and reviewer protocol before pooling. `teams` calculates Spearman correlation on average ranks, overall and by segment. No coefficient for fewer than four teams or no variation. Fewer than ten is exploratory. The reversal flag requires every segment to oppose the overall sign. Mixed or missing signs can still mask confounding. Avoid individual leaderboards.
5. For a stronger test, compare the same cases under two workflows, keep failures and report missing pairs. Keep the judge blind, change one variable and randomize order where feasible. Pair repeated variants by task base. For staged adoption, compare within team over time against a contemporaneous comparison group and inspect prior trends. Do not feed repeated team-weeks to the single-period estimator.
6. Diagnose missingness before interpreting movement. Recalculate with a stable task mix. Recheck after removing test-only work, after excluding contaminated controls and after grouping by base. If a reviewer, model or policy changed at the same time, name it. A small observed difference cannot establish equivalence. A margin is a decision input, never a retroactive test result.

## Read the numbers

- **Delivery.** Count original starts once. Preserve reopened items and failed checks. A delivery with no follow-up remains unchecked. Good evidence must arrive after the configured horizon, match the version and come from an independent source. A recorded failure counts immediately. A successful trial acceptance can still fail in use.
- **Decisions.** A justifiable refusal with no edits can succeed when delivery would be incorrect. Keep expected stop, observed stop, actual edits, evidence and judge separate. Report correct decisions and shipped work separately.
- **Rework.** A retry, an additional review and a recovery have different causes. Calling a transition stalled requires comparable state before and after plus explicit absence of new evidence. Even then, investigate whether a required check ran again after a change. Recalculate by phase, task class, served model and effort. A requested model alone never proves service.
- **Review.** Pair two decisions on the same version. Measure correct diagnosis, a new justified block after a pass, a new false alarm on a clean change and added time. Agreement can be wrong twice. Per-base Wilson intervals summarize whether *any* observed variant triggered within a base. They assume independent bases and comparable opportunities. They describe a different estimand from the row fractions. Repeating the same control does not multiply the number of bases.
- **Economics.** Divide all comparable work, including failed attempts, by accepted outcomes when studying cost per acceptance. A shorter successful attempt can coexist with higher cost per accepted outcome. Report observed subtotals with coverage. Keep list prices, measured usage, allocations, invoices and freed minutes in different columns. Never price missing calls at zero. A fixed subscription can free quota without changing spend.
- **Cash.** Compare equal horizons, one currency, paid and fully allocated operating cost for all original cases, including failures. Cash return = (reference operating cost − alternative operating cost + separately evidenced net incremental benefit − incremental investment) / incremental investment. Exclude the investment from operating costs. Zero additional benefit requires an explicit value and source. The calculation is conditional on supplied evidence, does not attribute causation and is separate from a quality decision.
- **Transfer.** Report task bases, discordant pairs, quality coverage, price coverage, operator time, reviewer changes and unverified follow-up before recommending expansion. Escalate to an independent trial when the proposed effect depends on one project, a few cases or a change in mix.

## Closing the loop

Prefer the smallest falsifiable change. Early checks need known failures and healthy controls while retaining the full final check. A second reviewer needs clean controls. A routing change needs matched tasks with fixed review and effort. Include detection of any new serious defect, a concrete rollback and an owner for the decision. An initial pilot establishes feasibility only.
