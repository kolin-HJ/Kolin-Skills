# Workflows

The policy owns approvals. Use the smallest path that proves the requested outcome.

## Resume or start

Use the latest request, approvals and handoff. Read local branch status and the relevant diff, or PR head, base, checks and unresolved reviews together. Reuse unchanged evidence. Read back uncertain writes before retrying.

| Request | Next action | Stop at |
|---|---|---|
| Investigate | Reproduce, trace the cause and propose the smallest fix | Evidence and recommendation |
| Let's do it | Implement the approved scope and verify the real outcome | Next unapproved decision |
| Continue | Resume the first unfinished authorized step | Existing boundary |
| Status | Give the change, risk and owner in three lines | Keep authorized work moving |
| Full send | Follow the full-send skill through review and CI | Green PR before merge |
| Merge and apply | Verify target and approvals, merge green PRs in order, sync the named environment and check the installed artifact | Report the verified environment |

Bundle decisions. Interrupt for a blocker, changed risk, needed choice or verified milestone. Inspect targeted lines first. Use `gate-run -- <command>` for noisy gates and `wait-ready` for readiness. Keep full evidence outside chat. After a failure change one hypothesis and rerun the affected check.

At handoff stop only servers started for this task, confirm exit and remove only owned scratch files. Preserve evidence, shared services and anything the user wants running. Report leftovers. For recurring corrections, collect two independent examples and propose one regression check with its expected failure.

## Evidence before edits

Name the exact assertion and artifact first. Reproduce the failure, fix the originating example, then replay the same input. Drive UI interactions at both widths, compare API denials and persisted writes, reconcile data fixtures, or capture CLI status, output and cleanup. Cold-start new drivers in an isolated checkout.

For a clean committed revision run these from the repository root with a fresh private directory outside the checkout.

```sh
proof=$(mktemp -d)
gate-run --evidence "$proof/check.json" -- python3 bin/kolin-skills check
pr-body origin/main --feature Tools=bin/ --evidence "$proof/check.json" 'python3 bin/kolin-skills check'
```

Only pass publishable commands. The receipt records a command digest, exit status and revision. The PR generator checks all three. The shared validator compares the reported revision with the PR head. A body alone cannot authenticate execution. Keep raw logs private. For manual checks use the result word `passed` and put observations on the next line.

## Managed verification

For a repo with approved foreground `dev` and `smoke` scripts that honor HOST and PORT, use `wait-ready --port 127.0.0.1:4173 --smoke npm` on a fresh port. Inspect both scripts first. Both get a temporary directory via TMPDIR. Save evidence elsewhere. The timeout applies to each stage separately and defaults to 30 seconds. The wrapper stops both process groups and removes scratch on completion, readiness failure or normal interruption. Use plain readiness probes for shared services.

## One-page shape

Show the user outcome, the best design from scratch, the smallest viable change, the benchmark and what to cut. Include affected roles, visible behavior, state transitions, ownership, files, boundaries and first slice when relevant. Ask only questions whose answers change the work. Bundle the decisions, recommended option first. Run structure-review on the blueprint and first slice. Wait for approval before copying the pattern.

For a new UI screen, before locking the blueprint, list the ten most common designs and ignore them. In a scratch worktree, build three to five rough throwaway variants behind one local development switcher (entropy switcher). After the user picks one, delete the switcher and the unused variants. Ship the chosen direction in small slices. Throwaway variants never merge.

## Structure

A blueprint and its first slice get a `structure-review`. Any other diff gets one only when it does one of these:

- **Owner.** Adds a writer for stored state that another module already writes, or moves who writes it.
- **Boundary.** Makes one module import another in a new direction, or moves a rule from one module to another.
- **Path.** Adds a second way to carry out a task that already has one.

Answer from the diff and one search for existing writers. Line count, file count and repeated code are not triggers. With no trigger, move on without a note.

Run one structure pass per diff, before the final proof. When `senior-reviewer` will run, put the trigger in its brief, and its structure pass is the one. Otherwise read the skill and run it yourself, with no subagent. Reuse a pass while its code is unchanged. After fixes, recheck only the changed code, once.

Record the result under `## Verification` in the PR, for example: `Structure: second writer of request status. Fixed: bulk accept now calls decideRequest. Stays: two grace periods, because contracts and payment terms change apart.` The line is a record, not a gate.

## Brief

Give the original request, owned files, constraints, observed result that proves success and exclusions. Keep small or sequential tasks with one builder. Use a script for mechanical work. Delegate only a substantial independent unit with disjoint files, proof and useful concurrent work. Budget handoff and integration time. Report unresolved risks directly. Reserve cross-model opinions for an explicit council request. Keep mandatory reviews. Start independent review without the builder's conversation. Provide base, head, PR draft and evidence locations. Separate the code verdict from outstanding checks.

## Pull request

Use the repo's template or `pr-body <base> --feature NAME=PATHS`. Aim for 1,500 characters. Lead with what changed for the user and where the reviewer should look first. Include net lines, tested head, evidence and gaps. Put final outcomes under Verification. Keep the initial failing case and fix under Regression. For UI drive the changed interaction and inspect both widths. For permissions check denial and unchanged data. For writes repeat the action and read back after reload. For money reconcile exact totals and rounding on a fixture. Use isolated data and disclose every untested path.

Before handoff, compare the published title and body with the final diff. Correct stale claims on a PR you own when edits are authorized. For a stack, describe only the changes since each PR's base.

## Handoff examples

**Order export is fixed locally.** The failing CSV now imports. The staging check is still running and I’m watching it.

**Decision needed on refunds.** I recommend preserving the old records so finance can reconcile them. That adds one migration. Approve the migration?

**Search is ready for review.** PR 42 passed CI. I verified the empty and populated states on desktop. Mobile Safari is still untested.

## Release

About every ten merged PRs or weekly, generate the release body from merged PRs. A fresh senior-reviewer reads the release as a structural diff. Release approval stays separate.

## Isolated replays

Run `kolin-skills verify` with one target. Capture verbose output with the tested revision. These local fixtures never publish a PR or rewire the live home.

| Target | Entry point and observable result |
|---|---|
| `pr-proof` | Execute a gate in a temporary Git repo, generate its body and exercise the hook and CI event. Both reject the same proof after a new commit. |
| `install` | Apply generated settings twice in a temporary home. Foreign hooks and settings survive and the second pass is unchanged. |
| `smoke` | Start a loopback fixture, reach readiness, then complete, interrupt or time out. Check the exit code, released port and removed scratch path. |

## Project verification

Use `kolin-skills verify discover` from the project root. The short replay names above always use the installed toolkit. The commands below use the current project's [verification map](../.kolin-verify.json). Review its commands before running them. Discovery and PR generation never launch project checks.

1. Choose the changed behavior and the observable result. Each map entry names exact repository paths or directory prefixes ending in a slash. Every matching target applies. Run `kolin-skills verify doctor TARGET` to check executable availability.
2. Commit the candidate on a work branch. Use `kolin-skills verify run TARGET` on a clean checkout. The command must succeed and produce the expected output. For verbose unittest, Node test and Vitest, select a named passing test. Keep checks safe for local use and output free of secrets.
3. For independent acceptance, freeze input, exit status and exact output in the trusted baseline before implementation. Run `kolin-skills verify accept smoke --baseline FULL_SHA`. A mismatch identifies the first counterexample. Review its input against the original request. Sensitive and irreversible work still requires independent judgment.
4. `kolin-skills verify evidence TARGET` returns the line for the current revision. `pr-body` includes it automatically or lists missing runs. The PR validator checks declarations against mapped paths. A manually edited body cannot authenticate execution. Keep the actual artifacts.
5. After a separately authorized local install, use `kolin-skills verify observe install --revision FULL_SHA` in the wired checkout. It checks the installed executable's source and the observed result. Repeat after recovery. A failed observation leaves rollout unverified.
6. Export `kolin-skills verify outcomes TARGET` outside the repository before changing commits. Timing and exits are automatic. Repeat `--intervention` on a run for each manual correction. Zero reported corrections can mean missing reports. Preserve evidence before using `kolin-skills verify cleanup TARGET` to remove the target's local receipt.

The [state model](../templates/state-machine/state.ts) expects a fresh operation ID on every submission. Late completions for other IDs leave the pending operation unchanged. The executable model covers two IDs, seven reachable states and seven event variants. It cannot prove the caller generates fresh IDs.
