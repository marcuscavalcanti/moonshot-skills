# How to measure an agent workflow

## Installation options

Choose one installation per assistant. The [README](../README.md#install) covers the release ZIP.

- **Codex** uses the [portable skill directory](../skills/agent-flow-metrics). Copy it to `~/.agents/skills/agent-flow-metrics` for one user, or `.agents/skills/agent-flow-metrics` inside a trusted project. Start a new session. [Codex skill documentation](https://developers.openai.com/codex/skills/)
- **Claude Code** accepts that directory under `~/.claude/skills/` or `.claude/skills/`. Alternatively, run `claude --plugin-dir .` from a clone and invoke `/moonshot-skills:agent-flow-metrics`. [Claude Code skills](https://code.claude.com/docs/en/skills)
- **ChatGPT or Claude with file-based skills**. Where uploads are enabled, import the release ZIP into the skill manager. The archive contains one directory with `SKILL.md` at its root. A hosted environment must support Python, Node and the input files to run the full workflow. A web upload does not grant access to your local repository. Use a local runner if those capabilities are missing. [ChatGPT guide](https://learn.chatgpt.com/docs/build-skills) · [Claude guide](https://support.claude.com/en/articles/12512180-use-skills-in-claude)

## Ask in your own language

```text
$agent-flow-metrics Read this repository at HEAD. Which measurement would
let us tell whether agents got the review rules before implementation?
Keep the analysis local. Give me one reversible experiment.
```

```text
/agent-flow-metrics A equipe passou a entregar mais por semana?
Use teams.csv. O sinal é a parcela dos pedidos que receberam as
instruções antes da primeira execução. Compare trabalhos semelhantes.
Gere o relatório em português e diga o que ainda falta provar.
```

## Choose one starting point

| What you have | First action | Evidence to add next |
| --- | --- | --- |
| A repository | Run `repo` to locate candidate practices | Log eligibility and actual use on an original request |
| Sessions on this machine and branches named after items | Run [`collect`](#start-from-the-sessions-you-already-have), then `events` | Export pull requests if you squash. Add test results and delayed checks |
| Selected session exports | Run `sessions` on the selected file or folder | Join an opaque request ID to its outcome and version in your own evidence store |
| Workflow events | Use `events` with independent queue and attempt totals | Add evidenced waits, blocker sets, decision authors and delayed checks |
| Experiments | Use `study` to compare matched input versions and rechecks | Repeat the baseline and test the same work independently |
| Multiple teams | Use `trends` on equal periods within a team and task class | Record mix, exposure, paid cost and human time separately |

Start with [seven questions](../skills/agent-flow-metrics/references/first-study.md). Keep local session exports private. `sessions` never links activity to a commit or infers a release. `collect` links them through Git and reports a merge, which is not proof of a release. [Input examples and limits](../skills/agent-flow-metrics/references/additional-inputs.md).

## Reproduce the studies

Run these examples from `skills/agent-flow-metrics`. Use a fresh directory each time. All sample records are fictional.

```sh
OUT="$(mktemp -d)"
AT=2026-02-01T00:00:00Z
python3 scripts/flow.py repo ../.. --out "$OUT/repository"
python3 scripts/flow.py inventory examples/inventory.txt --out "$OUT/inventory"
python3 scripts/flow.py teams examples/teams.csv --outcome throughput \
  --unit "entregas por semana" --lang pt-BR --out "$OUT/teams"
python3 scripts/flow.py cases examples/cases.csv --at "$AT" \
  --baseline native --policy examples/policy.json --out "$OUT/cases"
python3 scripts/flow.py cases examples/routes.csv --at "$AT" \
  --baseline M-high --out "$OUT/routes"
python3 scripts/flow.py events examples/events.jsonl --at "$AT" \
  --selection all-starts --starts 2 --expected 3 --out "$OUT/events"
python3 scripts/flow.py events examples/handoffs.jsonl --at 2026-03-12T00:00:00Z \
  --selection all-starts --starts 1 --expected 2 --out "$OUT/handoffs"
python3 scripts/flow.py sessions examples/session.jsonl --out "$OUT/sessions"
python3 scripts/flow.py trends examples/trends.csv --out "$OUT/trends"
python3 scripts/flow.py study examples/study.json --out "$OUT/study"
python3 scripts/flow.py graph examples/graph.json --out "$OUT/graph"
python3 scripts/flow.py reviews examples/reviews.jsonl --out "$OUT/reviews"
python3 scripts/flow.py daily examples/daily.json --out "$OUT/daily"
echo "$OUT"
```

For a supported HTML export use `python3 scripts/flow.py dashboard snapshot.html --out "$OUT/dashboard"`. The parser reads recognized structures and rejects ambiguous layouts. It never opens the supplied page in a browser. Read the [contracts](../skills/agent-flow-metrics/references/inputs.md) before mapping a new source.

## Start from the sessions you already have

`collect` is experimental. Read its [known limits](../skills/agent-flow-metrics/references/inputs.md#collect) and check the requests that matter before a decision rests on its numbers.

Codex and Claude Code keep session logs on your machine. `collect` joins them to local Git history and writes the event file for you. It makes no network request. If one request uses several branches, `--item` groups them by a pattern in their names.

```sh
python3 scripts/flow.py collect ~/code/my-project --out ~/agent-flow/first-run
```

Read the notes it prints and `coverage.json`, then run the `events` command it prints. The report opens with how many turns and merges entered it and why the others did not. Add `--starts`, `--expected` and `--selection` only from your own tracker. If your team squashes pull requests, [export them first](../skills/agent-flow-metrics/references/inputs.md#collect). Otherwise their branches look open. If you record when each version goes live, pass it with `--releases` to see the time from merge to live. If something records why requests stood still, such as a queue log, [pass it with `--waits`](../skills/agent-flow-metrics/references/inputs.md#collect). Leave out branches that are not requests with `--exclude`.

The report then shows time to merge, split into agent work and the time before, between and after agent turns, plus tokens. `metrics.json` adds work by model, effort and class. Unexplained time is not proof of waiting. Test results, causes of waits and checks after delivery still have to come from you.

## Read a report without leaving the conversation

```sh
python3 scripts/flow.py show ~/agent-flow/first-report
```

This prints the report as Markdown with text charts. With the plugin installed, ask for it by name.

| Product | Command |
| --- | --- |
| Claude Code, terminal or desktop | `/moonshot-skills:flow-report ~/agent-flow/first-report` |
| Codex, terminal or desktop | `$moonshot-skills:flow-report ~/agent-flow/first-report` |

The portable ZIP contains only the main skill. There, ask `agent-flow-metrics` to show the report here.

## Interpret the examples

- **Teams.** In this illustration, signal is the fraction of eligible requests receiving the current instructions before the first attempt. Delivery is completed items per week. Across eight teams the rank correlation is positive. Within each segment it is negative. Ask what changed within comparable teams.
- **Cases.** The reference spent 38 dollars, the alternative spent 33 and setup cost 10. The net result is −5. Only one pair passed both quality checks and had elapsed time recorded. The available sample cannot support expansion.
- **Routes.** Use [the configuration decision guide](../skills/agent-flow-metrics/references/model-choice.md) for the trade-off between effort, stalled transitions, failed tests and token use. Compare by task class before choosing a default.
- **Handoffs.** One request waited 60 minutes. Remove the wait event and rerun on a copy. The recommendation changes to investigating the unexplained interval. Omit the independent starts count and the first priority becomes coverage.
- **Events.** Two original requests generated three attempts. One request shipped and passed follow-up. One correctly stopped. They produced two correct decisions and one delivery.
- **Reviews.** Four defective versions were blocked. One reason was unrelated to the target defect. One extra correct diagnosis came with an extra false alarm on a clean control.
- **Daily.** A summary counts two timed attempts. The rows include a third attempt without duration. It failed. Measure the size and direction of the omission before acting.

## Use it in a project

Freeze a denominator and comparison plan in a design record before the roll-out. Write untracked inputs to an access-controlled location. Send only the reviewed decision note and opaque evidence references through your normal review process.

A suggested operating rhythm is to review coverage first, then compare equivalent cohorts, then select one experiment. Use [the action workflow](../skills/agent-flow-metrics/references/outputs.md#project-review) for human or model feedback. Record actual use separately from release. Rerun against a later window to validate the benefit. Keep the earlier results and failed experiments.

## Common questions

**Can I use just a repository?** Yes. You get an inventory and the next questions. To estimate delivery impact, join run data to actual requests and compare against a baseline.

**What if we pay subscriptions?** Report quota pressure and freed capacity separately. Enter invoices only if you can allocate them consistently without double counting.

**Can the tool conclude there is no effect?** It reports observed differences and gaps. Equivalence requires a justified margin, adequate independent data and a suitable statistical design.

**How should I share a case?** Generate a minimal synthetic reproduction. A report can expose identifiers and business figures even when the raw logs stay local.
