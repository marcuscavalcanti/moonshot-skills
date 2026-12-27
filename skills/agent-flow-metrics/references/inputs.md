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
- `attempt` requires status ok, failed, cancelled or unfinished. An unfinished attempt has no `at` and leaves the timeline of its item open. An attempt that began before its item closed may end after it. Options include phase, role, cycle, attempt, started_at, seconds, kind (run, recovery, work, check), model (confirmed served only), provider, planned_model, effort. Preserve original positive indices within phase, role and cycle. Omit unknowns. Untimed records contribute counts and any observed usage, never invented intervals. A `check` is an automatic permission check. It has its own totals and stays out of every count of attempts, `--expected` included.
- Link a child with `parent` pointing to an attempt on the same item. Set the parent's `inclusive` to true for a roll-up, false for separately measured overhead. Require all exclusive children. Reconcile inclusive totals independently. Any missing component makes the subtotal a lower bound.
- `usage` carries input (new tokens), output, cache_read and cache_write separately. Token totals include input plus output only. `cost` contains kind (same bases as cases), amount and currency. Alternatively use kind and usd. Provide `before`, `after`, `new_evidence` (boolean) and an opaque `evidence` reference to assess progress.
- `review` has decision changes or accept. `approved` is distinct from `published`. Use `version` on publication, plus the same version, check good or bad, independent true and evidence on `verify`. A publication can carry `live_at`, when that version reached its users, never earlier than the delivery itself. Use `reverted` and `reopened` explicitly. A new delivery restarts the verification clock. Other outcomes are discarded, held and abstained. Attach independent decision evidence to an outcome, and `edited:false` for a correct stop.

## collect

**Experimental.** Four rounds of review by an independent model found 53 serious defects, most of them cases in which the collector gave a wrong number. Each round found new ones. Those that could be reproduced are corrected and have tests. The corrections made after the last round were tested, not reviewed again. Most cases involved a rebase of stacked branches, a revert of part of a delivery, or several incomplete copies of one session file. Check the deliveries and tokens of the requests that matter against Git and your own tracker before a decision rests on them.

Known limits, each explained further down:

- A rebase copies commits, and Git does not record which copies belong to a lower branch or to the part of a branch that landed. Such a request is left out and counted in `items_without_proof_of_outcome`.
- Work taken back by hand, without a commit that says `This reverts commit`, still counts as delivered.
- When the branch below was deleted, its commits count as part of the delivery above it.
- A Codex file that lost exactly its beginning looks like a new session, so one turn can receive the tokens of the lost part.
- Work in another folder counts in the folder where the Codex session started.
- Work on other machines, in hosted sessions or outside branches is invisible.

`collect REPOSITORY --out NEW_DIR` builds the event file from sessions that Codex and Claude Code already keep on this machine, plus local Git history. It makes no network request and changes neither the logs nor the repository. Session logs hold prompts and code. Run it only when the user asks to read them.

| Fact | Source and rule |
| --- | --- |
| Item | One branch with agent work, other than the base. With `--item REGEX`, all branches whose names give the same match form one item. The first group counts, or the whole match without groups. Its identifier is a hash. |
| `opened` | The first agent turn on any of its branches, or the pull request if earlier. Time spent before that is unknown. |
| `attempt` | One agent turn, from prompt to final answer. `ok` means the turn ended, `failed` that it ended in an error, `cancelled` that it was interrupted, `unfinished` that no end was recorded by the cutoff. None of them says the work was correct. Time includes waiting for permission during the turn. |
| `usage` | Codex totals are cumulative, so each turn gets the difference. Repeated and copied Claude messages count once. `input` is every token not read from cache, including cache writes, so both tools share one basis. A turn with a missing or contradictory reading has no usage. When several files hold the same turn, those that saw it end decide, then the furthest one without a damaged line. If only a damaged copy goes further, the turn counts as unfinished and without usage. Codex copies that disagree about how far the session total had gone leave the turn without usage. A total that only repeats the previous one is no reading. Records after the cutoff show that a turn went on and nothing else. |
| `kind` | `check` for the turns in which one Codex agent approves what another wants to run. |
| `model`, `effort` | The model in each response record and the configured effort. Names outside the public model families become a hash. Turns that used several models or efforts leave the field empty. |
| `phase` | `read-only` or `writable` from the Codex sandbox. For Claude, `writable` when an edit tool ran. Otherwise unknown. |
| `published` | The base commit that brought in work proven to be the item's. The proof is a commit recorded as made on that branch in the local Git record, a merge title that names the branch, or a merged request in `--prs`. This is a merge. Going live can come later. |
| `live_at` | Only from `--releases`, a file with one `{"commit": "<full base commit>", "at": "<time with timezone>"}` per line. A delivery went live with the first release of that commit or a later one, unless a revert was in force in that release. A release dated more than five minutes before its commit is not used. |
| `wait` | Only from `--waits`, a file someone wrote or exported. See below. |
| `reverted` | Base commits that say `This reverts commit` and together take back everything the current delivery brought, unless they were reverted too. Reverting a merge takes back the side that Git's message does not keep. Every file of the delivery being back to what it was before counts as well, when a revert touched the delivery. That settles reverts that cross on two branches. A delivery with any commit left stays `published`. A merge inside the branch counts as its work only when it was edited. Commits that this machine recorded as made on another branch belong to that branch. Without that record, for example after the other branch was deleted, they count as part of the delivery. The date is when the revert was written, and never earlier than the delivery. |
| `review`, `approved`, `discarded` | Only from `--prs`, a saved GitHub export. Needed for squash and rebase merges too. A merged request counts once its merge commit is in the local base. `discarded` needs every request closed without a merge, at least one per branch with a `baseRefName` that names the base, and no later work. |

```sh
gh pr list --state all --limit 1000 --json headRefName,state,createdAt,mergedAt,closedAt,mergeCommit,reviews,isCrossRepository,baseRefName > prs.json
python3 scripts/flow.py collect ../my-project --prs prs.json --item 'issue-([0-9]+)' --releases releases.jsonl --out ../collected
```

The window is the last 30 days, up to now. Change its start with `--since`. There is no past cutoff, because Git does not keep every state a branch had. Keep each collection if you want to compare dates. Items with agent work in the 14 days before the window are left out, because their start is unknown. Files last written before those 14 days are not opened. `--base` names the branch that receives deliveries. The default is the local copy of `origin/HEAD`, then `main` or `master`. Fetch first if it is old. `--codex` and `--claude` point to other data folders. Compressed Codex sessions need Python 3.14 or the `zstd` command.

**When it arrived.** A delivery is dated by the merge commit that first brought the work into the base. With `--prs`, the merge date of a request replaces it when that request landed directly in the base. The base's own log in the local Git record keeps its earlier tips, so taking the base into a branch and then moving the base to that branch does not change the date of earlier deliveries. A fast-forward has only that log for a date, and it tells when this machine saw the base move. The local and the remote copy of the base can move at different times. The one chosen as the base decides, and the other is used only when the chosen one has no log. In a fresh clone, which has no such log, earlier deliveries can take the date of that later merge.

**No proof, no credit.** A stacked branch contains the commits of the branch below it, and two names can point at the same commit. A delivery counts only with one of the proofs above. A merge title from another remote or a fork is not proof, nor is one that names an owner when the repository has no remote to compare it with. When the local record cannot tell how an item ended, such as a deleted branch or a tip that is already in the base, the item is left out and `items_without_proof_of_outcome` counts it, with its turns. `--prs` can settle many of them. Items whose merge dates contradict the history by more than five minutes are left out as `items_with_conflicting_dates`.

**One item, several branches.** Without `--item`, the report says that each branch counts as one request. `coverage.json` shows how many branches carry a number and how many different numbers there are. If several branches share a number and it names the request, collect again with `--item`.

A branch that the pattern misses is still a request of its own, and a release bundle such as `bundle101` matches a pattern that looks for numbers. Read `private-key.json` once to see which names became requests. Leave the others out with `--exclude REGEX`. Their turns are counted as `turns_on_excluded_branches`, including those that also touched a request.

**Waits you recorded.** Session logs never say why a request stood still. If a queue log, a decision log or a tracker does, pass it with `--waits`, one line per interval.

```json
{"item":"101","started_at":"2026-03-02T09:00:00Z","at":"2026-03-02T11:30:00Z","reason":"capacity","evidence":"queue log, line 88"}
```

`item` is the exact name in `private-key.json` or a branch listed there. A name that fits two requests is counted and not used. All five fields are required, and `evidence` takes up to 300 characters.

| Reason | The request could not move because |
| --- | --- |
| `person` | someone had to answer or approve |
| `queue` | it was ready and its turn had not come |
| `capacity` | every slot for agents or machines was taken |
| `ci` | checks were running or waiting to run |
| `provider` | an outside service was down or over its limit |
| `paused` | someone stopped the work on purpose |
| `next_step` | nobody had set what to do next, for example after a rejected attempt |
| `other` | the source gives another cause |

Write a wait only when a source shows its start, end and cause. A long silence is not a source. The collector keeps the part that falls while the request was open, and work at the same moment counts as work. The text in `evidence` stays in `private-key.json` under `sources`, and the events carry its hash. `coverage.json` counts `waits_read`, `waits_used`, `waits_trimmed`, `waits_outside_request`, `waits_fitting_several_requests` and `waits_without_request`. An incomplete line stops the collection with its number.

**Output.** Write outside the repository and the session folders. `events.jsonl` has hashes, times, public model names and commit hashes, without prompts, paths or branch names. `private-key.json` maps each item to its branch, each hidden model to its name and each wait to its source. Keep it private. `coverage.json` counts what was left out and why. Read it before the report. Every turn that started in the window appears once: `turns_started` equals the linked turns plus each reason for leaving one out. `files_*`, `sessions_*`, `outside_*`, `turns_copied`, `prompts_without_answer` and `unreadable_lines` cover every session file read, including other projects. When nothing can be linked, only the coverage and the key are written.

**Controls.** The collector never vouches for its own completeness. It cannot see a request that no agent touched or a turn on another machine. The `events` command it prints has no `--starts`, `--expected` or `--selection`. Take those from your own tracker. Until then the report keeps reconciliation first and shows the main finding below it.

Test results, checks after delivery, human minutes and cash cost are not collected. Session logs never say who an item was waiting for, so time without an agent shows up as unexplained unless `--waits` covers it. That is a property of the source and no evidence of a queue. An open item may be an abandoned branch. Check it with the owner before counting its age as delay.

Work outside branches, on other machines or in hosted sessions is invisible. **Which branch a turn was on.** Sessions often keep writing the branch they started on. The collector therefore asks Git which branches the folder had open while the turn was there. `turns_with_branch_from_git` counts the turns where that differs from what the session wrote, including the base and folders without a branch. When Git has no record of that time, for example in a deleted folder or with `core.logAllRefUpdates` off, the branch in the log stands in, only for the folder where the session read it. That name can be out of date. The record can also be unclear, because a rebase that names another branch and a new root change the branch without a switch. Then the name in the log counts only when Git gives it too. Otherwise the turn is left without a branch. Codex logs only the folder where a session starts, so work it does by commands in another folder counts in the first one. A branch renamed after the folder had moved on keeps its old name for that earlier work, because Git notes the new name only in folders that have the branch open. If a renamed branch no longer exists under its last known name, work on an earlier branch that had the same first name can be counted with it. [The workflow guide](workflow.md) shows how to keep requests apart. A Claude turn that worked on two items or two repositories belongs to neither. A turn that touched one branch and the base belongs to that branch. A session whose folder no longer exists cannot be told apart from another clone, so it is left out and counted. `prompts_without_answer` are not attempts.

## Existing exports

`daily` reads a published-day aggregate with `days` and `rows`. Each day includes day, n (valid roles), attempts, active and after (seconds). Rows use day, k (role), i (original attempt), reason (ok or failure code), optional dur, usage, cost and verified model. Compare the raw rows with day-level counts. [Example](../examples/daily.json).

`dashboard` reads known snapshots without running scripts. Supported layouts are a labeled configuration guide, a versioned workflow map, a review panel (`d`), an overlapping-window report (`janela-dados`) and a paired comparison (`numbers`). These adapters are format-specific. Verify the source window manually. The report time is the reading timestamp. Export normal events or cases for other layouts. Never treat an aggregate as reconstructed event history.
