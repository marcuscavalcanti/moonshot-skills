# Moonshot Skills

[![Checks](https://github.com/marcuscavalcanti/moonshot-skills/actions/workflows/ci.yml/badge.svg)](https://github.com/marcuscavalcanti/moonshot-skills/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/marcuscavalcanti/moonshot-skills)](https://github.com/marcuscavalcanti/moonshot-skills/releases/latest)
[![License](https://img.shields.io/badge/license-MIT-154bb0)](LICENSE)

> [!WARNING]
> **This project is archived and experimental.** It gets no updates, fixes or support.
>
> In December 2026, two later versions that were never released were compared blind with an agent that had the same data and no plugin. Neither did better. In the second comparison, the answers written with the plugin had more errors that would change a decision (16 against 9). A later version of the experimental `collect` command also made more mistakes than an agent that read the raw records alone. These were small tests, three runs on each side. Version 0.6.0 itself was not part of them.
>
> Ask your agent the questions directly, give it your project's own records and check every number before you act on it.

**Did a change in your agent workflow help the team deliver better work?**

Agent Flow Metrics is a portable skill for Codex and Claude from [Moonshot Factory](#design-and-privacy). It reads local evidence, checks what the numbers can support and produces a decision brief with a reversible experiment. Ask in your language. Keep the evidence on your machine.

[Download the skill](https://github.com/marcuscavalcanti/moonshot-skills/releases/latest) · [Copy a prompt](#run-your-first-analysis) · [How to use it](docs/how-to.md) · [Measurement method](skills/agent-flow-metrics/references/method.md) · [Inputs](skills/agent-flow-metrics/references/inputs.md) · [Outputs](skills/agent-flow-metrics/references/outputs.md)

## Where did the 80 minutes go?

A request took **80 minutes** to ship. The agents spent 15 minutes on two attempts. The request waited 60 minutes for a person. Five minutes remain unexplained by the recorded intervals. The person reported **three minutes of work**. Those minutes do not extend the 80-minute clock.

The [synthetic trace](skills/agent-flow-metrics/examples/handoffs.jsonl) includes the failed attempt and a later independent check on the delivered version. A faster model could affect only part of that timeline. Try one notification when a decision is ready. Check response time, operator minutes and quality seven days after delivery. Keep approvals in place.

![An 80-minute synthetic delivery, including 15 minutes of work and a 60-minute wait](docs/handoffs.png)

Reproduce the report from the root of a clone.

```sh
cd skills/agent-flow-metrics
python3 scripts/flow.py events examples/handoffs.jsonl \
  --at 2026-03-12T00:00:00Z --starts 1 --expected 2 --selection all-starts \
  --product "Delivery Engineering" --out ../../reports/handoffs
```

For a first pilot, use [seven questions in order](skills/agent-flow-metrics/references/first-study.md). Reconcile starts, separate work from waits, check lasting outcomes, inspect open blockers, count all attempts, measure human effort and trace failures to evidence. Start with one work class in one team.

## When the dashboard tells only part of the story

> The report says requests are waiting for people. Check the ledger and our operating notes. Is one request driving that result? We already send an alert. Could it have affected any of these waits?

The event report checks how concentrated the wait is, where requests overlap and which failures are missing from token counts. With multiple attachments, the agent can add matched trials and a [source-linked review](skills/agent-flow-metrics/references/synthesis.md). The HTML, Markdown and proposed action travel with the same evidence. Changed inputs require a new review.

## Try the question that motivated it

> Teams using more agent automation seem to ship more each week. Does the pattern hold for teams doing similar work? What should we try next?

In the [synthetic example](skills/agent-flow-metrics/examples/teams.csv), rank correlation is **+0.52** across eight teams and **−1.00** in each of two groups of four. The higher-volume group also uses more automation. A pooled chart hides the reversal. Four teams per group make this a question for the next study, far too little evidence to set policy.

![Synthetic decision brief showing a reversal in the relationship between adoption and delivery within each group](docs/preview.png)

## Install

Requires Python 3.10+ and Node.js 20+ on the machine generating the report. Git is needed for repository scans. The analysis uses only the Python standard library and the included design checker. No API key, hosted database or background collector is required.

Download `agent-flow-metrics-v0.6.0.zip` and `SHA256SUMS` from the [v0.6.0 release](https://github.com/marcuscavalcanti/moonshot-skills/releases/tag/v0.6.0). From your downloads directory, verify the package, then choose the relevant install lines.

```sh
shasum -a 256 -c SHA256SUMS

# Codex
mkdir -p "$HOME/.agents/skills"
unzip -n agent-flow-metrics-v0.6.0.zip -d "$HOME/.agents/skills"

# Claude Code
mkdir -p "$HOME/.claude/skills"
unzip -n agent-flow-metrics-v0.6.0.zip -d "$HOME/.claude/skills"
```

These commands are for **first installation**. For an upgrade, move the existing skill directory to a backup outside the skills root first. Open a new session. Use `$agent-flow-metrics` in Codex or `/agent-flow-metrics` in Claude Code. See [other installation options](docs/how-to.md#installation-options) for plugins and hosted environments.

For Claude Code versions supporting the marketplace shortcut, the plugin can also be installed with the following command.

```text
/plugin install moonshot-skills --marketplace marcuscavalcanti/moonshot-skills
```

The plugin form uses `/moonshot-skills:agent-flow-metrics`. To read a finished report without opening the HTML, use `/moonshot-skills:flow-report FOLDER` in Claude Code or `$moonshot-skills:flow-report FOLDER` in Codex.

## Run your first analysis

Open the project in a new session after installation. For a short first run, ask “Where does one request spend its time? Include open work, show what you cannot measure and propose one change with a follow-up check.” Use one of the prompts below for a broader review. If you have [run records or matched cases](skills/agent-flow-metrics/references/inputs.md), attach them so the skill can compare time, cost and quality.

**Codex**

```text
$agent-flow-metrics
Assess how this project uses agents and where the workflow could improve.

Where do we spend the most time and money? Which model and effort setting
works best for each type of task? Which retries made no progress?
Which changes have a measurable benefit after adoption?

Recommend up to three decisions, in order of impact. For each, show the
evidence, your confidence, what is missing and one experiment that could
change your recommendation.

If you only have the repository, tell me what to measure first.
Write the HTML report and proposals for review outside the project.
Leave the project unchanged.
```

<details>
<summary>Claude Code · copy the prompt</summary>

For a marketplace installation, use `/moonshot-skills:agent-flow-metrics` on the first line.

```text
/agent-flow-metrics
Assess how this project uses agents and where the workflow could improve.

Where do we spend the most time and money? Which model and effort setting
works best for each type of task? Which retries made no progress?
Which changes have a measurable benefit after adoption?

Recommend up to three decisions, in order of impact. For each, show the
evidence, your confidence, what is missing and one experiment that could
change your recommendation.

If you only have the repository, tell me what to measure first.
Write the HTML report and proposals for review outside the project.
Leave the project unchanged.
```

</details>

<details>
<summary>Exemplo em português · Codex e Claude Code</summary>

No Claude Code, troque a primeira linha por `/agent-flow-metrics`. Se instalou pelo marketplace, use `/moonshot-skills:agent-flow-metrics`.

```text
$agent-flow-metrics
Analise a maturidade e a eficiência dos fluxos agênticos deste projeto.

Onde estamos gastando mais tempo e dinheiro? Quais modelos e níveis de
esforço têm a melhor relação entre qualidade e custo por tipo de tarefa?
Quais repetições não trouxeram progresso? Que melhorias já demonstraram
benefício depois que passaram a ser usadas?

Priorize até três decisões por impacto. Para cada uma, mostre os dados,
o grau de confiança, o que falta saber e um experimento que possa mudar
a recomendação.

Se só houver dados do repositório, indique o que medir primeiro.
Gere o relatório HTML em português e as propostas para revisão fora
da pasta do projeto. Não altere o projeto.
```

</details>

Open `report.html` for the decision, check `metrics.json` for the underlying counts and review the proposed experiment in `actions.json`. With repository access alone, expect an inventory and a measurement plan. Comparisons require evidence of actual runs. If your team works on branches, [the sessions already on your machine](docs/how-to.md#start-from-the-sessions-you-already-have) can supply the first event file. That collector is experimental, so read its [known limits](skills/agent-flow-metrics/references/inputs.md#collect) first. [A short workflow guide](skills/agent-flow-metrics/references/workflow.md) shows how to keep requests apart so that the next report can tell them from each other.

## Run without an assistant

From the root of a clone, run the synthetic example locally.

```sh
cd skills/agent-flow-metrics
python3 scripts/flow.py teams examples/teams.csv \
  --outcome throughput --unit "deliveries per week" \
  --product "Delivery Engineering" --at 2026-02-01T00:00:00Z \
  --out ../../reports/example
```

Open `reports/example/report.html` from the repository root. Each run writes a fresh directory. To reproduce another study, change the input and use a new output path.

## What can you decide?

| Decision | Evidence to supply | Look for |
| --- | --- | --- |
| Where do we lack visibility? | Git checkout or path inventory | Candidate controls and gaps in usage evidence |
| Does exposure track delivery? | One row per team in a fixed period | Rank correlation, segment reversal and coverage |
| Should we adopt a different workflow? | Matched cases and a cost policy | Discordant outcomes, missing checks, operating cash and investment |
| Where did delivery time go? | Events and independent counts of starts and attempts | Work, explicit waits, unexplained gaps, open items and verified outcomes |
| Which data can I use today? | A selected local Codex or Claude Code export | Usage, repeated counters, missing telemetry and remaining links to outcomes |
| Did the same team improve? | Equal periods within one work class | Verified output per staffed day, exposure and human minutes |
| Did extra instructions or checks pay off? | Matched trials, original artifacts and rechecks | Preparation cost, changed judgments and sensitivity to one task |
| What else might a change affect? | Declared dependencies and a queue snapshot | Distinct dependents, cycles, repeated work items and unknown states |
| Is a second reviewer worth it? | Same version, two decisions, independent labels | Additional diagnoses, new justified blocks and false alarms |
| Can we recover a prior measurement? | Supported aggregate or HTML export | Reconciled totals and the limits of the source population |

The distinctive part is the chain from **repository signal → observed exposure → delivery → follow-up → use → benefit**. Stop at the last link supported by the data. A correct refusal can be a good decision even when nothing ships. A release can sit unused. A cheaper attempt can increase the total cost of an accepted change.

## What if using fewer tokens leads to more retries?

In the [model and effort example](skills/agent-flow-metrics/references/model-choice.md), medium effort uses 33,700 tokens versus 68,500 on high. It also has four transitions without progress out of eight, compared with one out of seven. One change involving state only passes follow-up on high. Both documentation tasks pass on both routes.

A sensible next experiment is a replay of new documentation tasks with the reviewer fixed. Keep the current route for state changes while investigating the missed case. These are fictional inputs and there is no price evidence.

## Bring the result back into the project

Each study produces `report.html`, `report.md`, `metrics.json`, `brief.json`, `actions.json` and `checker.txt`. The proposal has a test, a stop condition, a quality guardrail and a rollback. A human or another model can review it. The local ledger keeps release, adoption and verified benefit separate. It cannot open an issue, change code or authorize a deployment.

[Walk through a reviewed change](skills/agent-flow-metrics/references/outputs.md#project-review) · [See the example data](skills/agent-flow-metrics/examples)

## Design and privacy

Moonshot Skills is part of Moonshot Factory. Reports use the measured product’s name and the original [design kit](skills/agent-flow-metrics/assets/kit-design/DESIGN.md). The kit and its checker retain their original Portuguese text. The example prompt points to the portable asset directory. The runner has built-in English and Brazilian Portuguese copy. For other languages the assistant localizes a structured brief before rendering.

The scripts process local files. Opening an HTML report may request Barlow from Google Fonts. The browser falls back to system fonts offline. Assistant conversations follow your provider’s data settings. Use opaque identifiers, keep real inputs and outputs out of source control, and share only reviewed aggregates.

## Development

```sh
python3 -m unittest discover -s tests -v
node --test skills/agent-flow-metrics/assets/kit-design/conferir.test.mjs
python3 tools/package_skill.py
```

The package is built from committed files at HEAD. See [Contributing](CONTRIBUTING.md), [Security](SECURITY.md), [Changelog](CHANGELOG.md) and the [MIT license](LICENSE).
