# A first measurement for a team using agents

Choose one work class, a fixed period and the person responsible for the next decision. Start with the first question whose answer could change that decision. Keep the original request as the unit across retries.

| Order | Question | Minimum evidence and action |
| --- | --- | --- |
| 1 | Can we trust the population? | Reconcile original starts and exclusive attempts with an independent queue count. Include cancelled, failed and untimed work. Investigate omissions first. |
| 2 | Where does elapsed time go? | Record starts and ends for attempts, evidenced waits, proof, review and publication. Split elapsed time per item into active work, documented waiting and uncovered time. Instrument the largest unknown gap before blaming a queue. |
| 3 | Did the outcome hold up? | Match the version to independent evidence after a declared horizon, seven days by default. Count known failures immediately. Keep pending and missing checks visible. A correct stop is a separate outcome. |
| 4 | Are retries making progress? | Store stable blocker IDs on each review. Distinguish shrinkage, persistent sets, replacements, and newly discovered issues. A repeat can still supply new evidence. Compare redesign with another attempt on similar cases. |
| 5 | How much work buys a verified outcome? | Include setup and failed attempts. Sum measured input excluding cached reads, output and agent seconds separately. Divide only when counts, coverage and follow-up reconcile. Report work the system retained for reuse. |
| 6 | Who had to intervene? | Keep human, delegated, automatic and unknown actions distinct. Record actual human minutes. A person can spend three minutes approving something that waited an hour. |
| 7 | Where did the failure originate? | Require a reference for request, evaluation, tool, context, model or environment attribution. Leave unknowns open. Rejudge frozen artifacts before buying another generation. |

## Choose a decision

- **Queue or model.** Measure the verification interval before attributing time between coding and review. Remove the single longest wait as a sensitivity check. Separate test runs and product work. Inspect open requests separately to avoid selecting only fast completions.
- **Settings or instructions.** Use paired trials within comparable tasks. Hold the reviewer and acceptance criteria fixed. Repeat the current setting to gauge instability. Show how many pairs move each way and whether omitting one base changes the conclusion.
- **Fewer reviews.** Replay the votes in both orders on identical versions. Inspect missed defects and clean-control alarms. A retrospective replay is insufficient authority to remove a review.
- **Reliability.** Fix the minimum required before looking at retries. Inspect dates where a retry changed that threshold. Remove one observed role at a time. Shared availability is a clue. Provider independence needs separate evidence.
- **Value.** Keep quota consumed, human minutes and operating cash separate. Collect quota readings on the same account and window and identify unrelated usage. Do not convert tokens to quota. Calculate financial return only with the complete basis in the [method](method.md).

## Verify the change

Pick one reversible experiment. Write down an expected direction, affected population, independent check, minimum coverage, observation horizon and a stop rule before trying it. Record the decision, actual use and later verification separately in the [proposal ledger](outputs.md). Compare the new period to the same team's prior period within a work class. Keep demand, staffing, task mix and reviewer changes visible. A descriptive shift is a reason to investigate. Do not infer causality or rank teams.

On a sparse first run, return the most useful measurement to add and a concrete example of the missing record. On a rich run, name the strongest counterexample and which decision would change if it were repeated.
