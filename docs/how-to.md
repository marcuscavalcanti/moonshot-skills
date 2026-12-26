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
  --selection all-starts --expected 3 --out "$OUT/events"
python3 scripts/flow.py reviews examples/reviews.jsonl --out "$OUT/reviews"
python3 scripts/flow.py daily examples/daily.json --out "$OUT/daily"
echo "$OUT"
```

For a supported HTML export use `python3 scripts/flow.py dashboard snapshot.html --out "$OUT/dashboard"`. The parser reads recognized structures and rejects ambiguous layouts. It never opens the supplied page in a browser. Read the [contracts](../skills/agent-flow-metrics/references/inputs.md) before mapping a new source.

## Interpret the examples

- **Teams.** In this illustration, signal is the fraction of eligible requests receiving the current instructions before the first attempt. Delivery is completed items per week. Across eight teams the rank correlation is positive. Within each segment it is negative. Ask what changed within comparable teams.
- **Cases.** The reference spent 38 dollars, the alternative spent 33 and setup cost 10. The net result is −5. Only one pair passed both quality checks and had elapsed time recorded. The available sample cannot support expansion.
- **Routes.** Use [the configuration decision guide](../skills/agent-flow-metrics/references/model-choice.md) for the trade-off between effort, stalled transitions, failed tests and token use. Compare by task class before choosing a default.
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
