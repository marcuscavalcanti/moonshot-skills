# Which configuration deserves the next trial?

Before comparing configurations, locate the delay. A long interval after code is ready may include checks, a queue or missing observations. Measure those separately with [events](additional-inputs.md). If most measured time is spent on a handoff, test a change to that handoff before optimizing model latency.

First fix the decision. Changing a model, changing effort and adding an agent are separate experiments. Hold two fixed and vary one. For each case, record the model and effort actually served. If the provider confirms only what was requested, name the group as a requested route. Leave served fields unknown. Preserve failed attempts and fallback paths.

Use `events` to reconcile attempts and inspect `scopes.*.routes` by task class, phase, served model and effort. Use `cases` to test matched outcomes. A workflow with several models is one route. Do not credit its output to the final call alone.

| Order | Decision question | Measure and failure condition |
| --- | --- | --- |
| 1 | Can we compare? | Same original cases, same input version, independent reviewer, same cohort and observation window. List missing cases and protocol drift. |
| 2 | Is quality acceptable? | Adjudicated outcomes after follow-up, correct stops, known defects, clean controls and severity. Predeclare a tolerable loss by class and a stop condition. An escaped severe defect can end a trial. A green test suite alone cannot clear this step. |
| 3 | What became faster? | Compare elapsed time on paired valid outcomes. Show all starts, the open tail, operator minutes, effort spent on unsuccessful cases and acceptance totals. |
| 4 | Where did capacity go? | Transitions without progress over transitions with evidence. Report tests failed over tests run and the number of covered cases. Include input and output tokens for every attempt on the same accounting basis. Never treat cache reads as new input. |
| 5 | Does it pay back? | Compare paid operating cost at the same horizon and list setup cost separately. A subscription may free quota without changing cash. |
| 6 | Where would it transfer? | Inspect each task class before pooling. Require another set of tasks with matching review and independent verification. Record adoption and benefit separately. |

When no evidence separates the choices, retain the current route and pick the cheapest observation that could change that decision. If only capacity matters, compare eligible routes on time and quota after applying the quality guardrail. Avoid a universal weighted score. Report a trade-off when one route saves time while another saves money.

## Worked example

[Four fictional paired cases](../examples/routes.csv) use the same model at two effort settings. The medium route uses 33,700 tokens versus 68,500 on high. It also records four stalled transitions out of eight, compared with one out of seven on high. One state change passes the independent follow-up only on high. Both documentation changes pass on both routes. The sample is too small to generalize. Keep the current state-change route. If the owner approves, replay new documentation tasks with a frozen judge and a stop on any new serious defect.

A decrease in tokens cannot show that the alternative is cheaper in cash. A higher count of test failures may reflect earlier detection. Inspect the defect, the inputs and the cost of recovery before classifying work as avoidable.
