# Work that can be measured

`collect` ties agent work to a request through one fact: the branch that was open in the folder where the agent worked. When every request has its own branch, the report shows how long it took, how many tokens it used and whether it reached the base, the branch that receives deliveries. When everything happens on the base, usually `main`, the collector can only count the turns. There is no request to report.

The collector is experimental. Read its [known limits](inputs.md#collect) before a decision rests on its numbers. This guide only improves the records from now on. It cannot recover a past in which several requests shared one branch.

## The rule

**One request, one branch, open in the folder where the agent works.** A session may be long, short, resumed or shared by several agents. It may also switch branches between requests in the same folder. Git records each switch unless `core.logAllRefUpdates` is off, and the collector reads that record instead of trusting the branch the session wrote down when it started.

| Habit | What the report loses |
| --- | --- |
| Everything on the base | Every request. Only the coverage and the private key are written, without events |
| Two requests in one branch | The split between them. They count as one |
| Two requests in the same turn | That turn. It belongs to neither. The base does not count as a second one |
| A branch or folder deleted right after the merge | Its local record. The delivery may need a pull request export to be proven |
| A detached folder | The branch. Create one before the first change |
| A separate clone made by the agent | The work, unless that clone is the one measured |

## Start a request

Create the branch first and open the tool in its folder. This works with any tool.

```sh
git worktree add -b 142-login .worktrees/142-login main
```

Add `.worktrees/` to `.gitignore`. Keep these folders inside the repository, because the collector can still recognize one of them after it is deleted.

| Tool | How to open it there |
| --- | --- |
| Claude Code in a terminal | `cd .worktrees/142-login && claude`. Or `claude --worktree 142-login`, which makes the folder and names the branch `worktree-142-login` |
| Claude Code in the desktop app | Turn on Worktree before the first message |
| Codex in a terminal | `codex -C .worktrees/142-login`. `--worktree` opens a folder without a branch, so it does not replace this step |
| Codex in the desktop app | Choose Worktree, then Create branch here before the first change. Until then the folder has no branch |

For one request at a time, `git switch -c 142-login` in the usual folder is enough. Use separate folders when two agents work at once.

Put the request number in the name. If one request needs several branches, repeat the number and collect with `--item '(?<!\d)\d{3}(?!\d)'`, adjusted to your numbers.

## Finish it

1. Bring the branch to the base with a pull request, or in the usual folder with `git switch main` and then `git merge --no-ff 142-login`. For squash and rebase merges, collect with `--prs`.
2. Run the tests again on the base. Two branches can each pass and still break together.
3. Collect. Then delete the branch and its folder.

Merge small finished pieces soon. A branch that stays open for weeks counts as an open request for weeks. One that began before the window is left out and counted in `items_started_before_window`. The collector knows that from agent work in the 14 days before the window, or from the opening date of a pull request given with `--prs`. Without either, a request that was quiet for longer counts as opened at its first turn in the window. An earlier `--since` corrects both.

## Let the agent keep the rule

Offer this text for the project's `CLAUDE.md` or `AGENTS.md`. Never add it without the user's approval. Replace `main` when the base has another name.

```markdown
## One request, one branch

Run `git branch --show-current` before the first change of every request.

- If it prints `main`, stop. Do not edit or commit there. Create a branch for the request in this same folder with `git switch -c 142-login`, using its own number or name.
- If Git refuses to write, ask the person to run that command. Never make a clone or another folder instead.
- Commit on that branch. Do not mix two requests in one branch.
- Keep the branch after the merge, until the flow report has been collected.
```

An instruction is a request, not a lock. In a small check on throwaway repositories, a softer text that only described the habit failed in both sessions that tried it. One committed on `main` and the other made a clone. This text kept `main` clean in all six sessions that tried it. Claude Code created the branch in the same folder. Codex ran in a sandbox that could not write to `.git`, so it stopped and asked for the command.

The text keeps the agent in the same folder on purpose. Codex logs only the folder where a session starts, so work in a folder that the agent opens halfway counts as work in the first one. For parallel work, open each tool in its own folder yourself. To enforce the rule, protect the base branch on the server.

## Check that it worked

Collect after the first request and read "What entered this report?". The share of turns tied to a request should rise, and its merge commit should count as tied to one. A squash or a fast-forward counts as a delivery and not as a merge. `coverage.json` counts why turns were left out. It does not explain a merge that no request claimed.

| Count | Likely cause |
| --- | --- |
| `turns_on_base` | The agent worked on the delivery branch |
| `turns_without_branch` | The folder was detached or not known to Git |
| `turns_on_several_branches` | One turn touched two requests |
| `turns_in_several_repositories` | One turn touched two projects |
| `sessions_other_clone`, `outside_other_clone` | A Codex session or a Claude turn worked in another clone |
| `outside_folder_gone` | The folder was outside the repository and no longer exists |

## When this does not fit

Trunk-based work with direct commits to `main` can be healthy. Do not add branches only to feed a report. Measure it with the project's own event records through [the event contract](inputs.md), where each start and publication names its request.

Very large fleets of agents may need another model. Anthropic describes [Scion](https://www.anthropic.com/research/redesigning-source-control), its internal version control, as discouraging branches other than the main and release ones, and it says the system does not suit general use. Two of its habits carry over to ordinary Git: land small changes quickly, and test again after they land. Its scale does not.
