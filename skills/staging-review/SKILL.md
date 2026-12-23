---
name: staging-review
description: Only when Kolin invokes /staging-review or asks to review the open PRs into staging. List them, ask which one to three to review, prove each is ready for production before it merges, and keep each release at three PRs or fewer.
disable-model-invocation: true
---

# Staging review

A PR is finished before it merges into `staging`. Staging confirms it, and is not where it gets fixed. Review as if the merge deploys to production that day.

Read only until Kolin answers the question in step 4. A finding never becomes a commit, a comment or a merge without that answer.

## 1. List

Run `staging-queue` in the repo Kolin named, or the current one. Give each open PR one or two sentences in plain words: what changes for the user, then its author, size and anything that stops it now (draft, conflict, failed check). Read the diff when the title and body do not say what it does. Say which PRs depend on each other or edit the same files.

Then give the release line: how many PRs wait on staging, and how many more fit under the cap of three. Over the cap, say that the next step is a release, not a merge. Reviews can still go ahead.

Ask which to review, one to three, with your recommendation first. End the turn. Skip the question when Kolin already named them.

## 2. Check out what would land

For each picked PR, fetch GitHub's own merge of it into staging:

```sh
git fetch origin staging
git fetch origin "pull/$PR/merge"
git worktree add --detach "$(mktemp -d)/pr-$PR" FETCH_HEAD
```

In the worktree, `HEAD^1` must be `origin/staging` and `HEAD^2` the PR head. If not, or if the PR conflicts, its base must be updated first: that is a blocker, and you review `origin/staging...<head>` meanwhile. The diff is `git diff HEAD^1 HEAD`. Record the head SHA. The verdict holds for that SHA only.

## 3. Review

Read the request behind the PR (issue, task, body), the repo's `AGENTS.md` and its own review procedure, and the module next to the change. Then answer each of these with evidence:

1. **Right fix.** Does it solve the cause, or hide the symptom? List each special case, hard-coded value, longer timeout, retry, one-off script, copied block and new standalone file. For each, name the cause and the existing module where the proper change belongs. A workaround blocks, even when it works.
2. **Correct and safe.** Over 300 changed lines, or for money, access, schema or data deletion, or when this thread wrote the PR, start one fresh `senior-reviewer` with the request, base, head and PR body, and tell it that structure is covered here. Otherwise work through "Pass one" of [senior-reviewer](../../agents/senior-reviewer.md) yourself. Query `hj-brain` when a schema, contract or business rule changes.
3. **Structure.** Read [structure-review](../structure-review/SKILL.md) and run every check on the diff, for every PR, whatever its size. Its `Fix first` and `Redesign` block.
4. **Works.** Run the app from the worktree on isolated local data and drive the changed behavior, plus the nearest flow it could break. Use the repo's verify tool. For UI apply `ui-bar`. For a write, repeat it and reload. Trust a green required check on this head and do not rerun it. Anything you could not run is a gap in the report, never a pass.
5. **Production.** Name each migration, environment variable, secret, index, permission, job or other app the change needs, whether production has it, the deploy order, and how to undo it. A migration must work with the code that is live before and after it.
6. **One task.** A PR that does several unrelated things, or is too large to verify whole, blocks. Name the split.

Open the cited lines and confirm each finding before you report it. Drop style notes. When two or three PRs were picked, say what changes when they land together, and the order to merge them.

## 4. Report and ask

For each PR lead with the verdict:

- **Ready**: no blocker, every changed behavior seen working, required checks green, no conflict.
- **Fix first**: the blockers, each with `path:line`, how it fails and the proper fix.
- **Redesign**: the approach is wrong. Say what the right one is, and what to keep.
- **Incomplete**: a check in step 3 could not run. Say what is needed to finish it.

Then the strongest proof, the production steps and what you did not test. Keep it to one screen per PR.

End with one question that covers every PR: which to merge, which to fix, and which findings to post. Fix on the PR's branch when it is Kolin's. For someone else's PR, show the draft review comment and post it only after a yes.

## 5. After the answer

- **Fix.** Fix the cause in its owner module, prove it, push, then recheck only the changed code against the new head.
- **Merge.** Merge only the PRs Kolin named, one at a time, with `gh pr merge <number> --match-head-commit <reviewed SHA>` and the repo's merge method. Run `staging-queue` first. When the PR does not fit under the cap, stop and propose the release instead. After each merge, compare the next PR with the new staging before you merge it.
- **Release.** With one to three PRs merged and confirmed on staging, propose the release and follow [Release](../../docs/workflows.md#release). It needs its own yes. A repo that is already over the cap gets a plan first: groups of one to three PRs, in order, that can each ship and be undone alone.

Remove the worktrees and stop the servers you started.
