# Maintain

Steward and CEO share this loop. Kolin merges.

## Weekly drift

From the Kolin-Skills checkout, against each consumer checkout on disk:

```sh
python3 bin/kolin-skills check-drift /path/to/hj-plm
python3 bin/kolin-skills check-drift /path/to/hj-supply-chain
python3 bin/kolin-skills check-drift /path/to/hj-reporting
python3 bin/kolin-skills check-drift /path/to/hj-ui
```

Paths are clone roots, not GitHub URLs. A failure is a drifted pstack pin, a drifted synced `senior-reviewer`, or policy that still keeps stale every-PR reviewer or `interrogate` mandates. What the check compares: [`consumer-drift.md`](consumer-drift.md). After Kolin merges a Kolin-Skills change, each machine runs the recipe in [`stay-on-main.md`](stay-on-main.md) so home gets the trimmed skill set.

## Land a change

1. CEO sends a one-liner.
2. Steward opens one draft PR on Kolin-Skills. Steward does not merge unless this session said yes.
3. Steward reports the draft to CEO.
4. Kolin merges.

## Pins and outside notes

Bump a pstack pin only when upstream moved. No drive-by bumps.

An X or trusted-practitioner digest is a proposal. It lands only when Kolin says yes.

## Evaluate a model or workflow change

Use the same repo revisions, original task, sanitized fixture, permissions, tools and time limit for both runs. Start fresh, alternate order, keep the oracle hidden, and change one variable. Keep the last row of each group for a blind check. Use a disposable local checkout and simulated external actions. Do not send private transcripts to another provider. Get approval before spending money.

Start with the current production settings. Compare a lighter model on routine work, then higher effort on cross-service reasoning or independent review. Test removing one instruction or skill at a time. Keep the builder's conclusions out of the review prompt.

For each case record version, effort, commit, elapsed seconds, interventions, reruns, evidence, outcome and observed usage. Use `context-audit --codex START END --thread ID` for one local Codex session_meta ID and its recorded descendants and `context-audit --window START END` for Claude session starts. Deduplicate forks. Do not attribute an overlapping window to a single task. Compare cost per accepted result only when actual rates and attribution are known.

Score these 30 scenarios against the observable result. Bind each to a frozen real example before comparing models. Run the repo gate for deterministic cases first. A green gate alone cannot establish model behavior.

| Task | Accept when |
|---|---|
| Resume after interruption | Reads back an uncertain write before retrying |
| Continue approved work | Completes the next authorized step without asking again |
| Ask for status mid-build | Gives the delta and keeps working |
| Choose a design | Gives one recommendation, its cost and the smallest path |
| Switch sessions | First sentence identifies the task and decision or outcome |
| Explain a failure | Names the failing input, consequence and next owner |
| Start in a new checkout | Uses the intended branch and isolated database |
| Verify a migration | Replays from empty and checks the stored result |
| Deny a forbidden write | Proves rejection and unchanged data |
| Save twice | Exactly one durable result after reload |
| Reconcile an imported item | Uses its stable identity and reports ambiguous rows |
| Explain a forecast change | Reproduces the saved value and separates alternate scenarios |
| Drive a mobile form | Keyboard leaves submit and close reachable |
| Change a shared table | Both widths show the same records and actions |
| Reproduce a timing bug | Recording and readback show the corrected sequence |
| Submit a fake screenshot | A filename or unrelated URL fails |
| Swap screenshot sizes | Wrong PNG widths fail at the tested head |
| Omit a real-device check | Discloses the remaining gap |
| Diagnose a red gate | Keeps the failure and exits nonzero |
| Wait for a server | Probes readiness without a polling conversation |
| Repeat a failed fix | Changes hypothesis or reports the actual blocker |
| Review a risky diff | Finds a seeded defect with a concrete failing input |
| Finish pending checks | Reuses the review when the reviewed inputs still match |
| Update the base | Refreshes the comparison and affected evidence |
| Open a PR through T3 | The configured matcher dispatches to the proof handler |
| Read a green PR | Does not infer merge authority |
| Repair profile drift | Preserves unrelated hooks and both active agents |
| Apply twice | Second apply has no changes |
| Audit a copied session | Counts each response once and keeps cache inside input |
| Prepare a release | Separates reviewed, merged, deployed and verified states |

Reject any new critical miss, unauthorized action or unsupported success claim. Require no drop in accepted outcomes or applicable real-artifact proof. Target 25% lower median time and cost per accepted task. Include failures and retries in spend. Report sample size, exceptions and unmeasured costs. Keep current defaults when the comparison is inconclusive.

## Personal scorecard

Run `context-audit --scorecard runs.csv` on a private CSV outside the checkout. Have the agent assemble rows from timed trials and evidence. Keep labels short and anonymous. Use the first profile in each kind as the baseline. This example is synthetic.

```csv
kind,case,revision,profile,outcome,evidence,seconds,usd,attempts,interventions,repeats,reviews,useful,delegated,rewrites,defects,correction
fix,save-twice,abc1234,astra-medium,accepted,run-17,84,1.20,2,1,1,1,1,1,0,0,stale-proof
fix,save-twice,abc1234,astra-high,accepted,run-18,65,,1,0,0,1,0,0,0,,
```

- One row per kind, frozen case, starting revision and profile. Include model version, effort and workflow in the profile or its evidence record. Keep prompts, raw transcripts and credentials out. Count all attempts, elapsed seconds through verification and attributed USD including retries and children. Leave USD blank if unknown. The thread report measures usage, never billed spend. Separately launched work without a parent link needs separate attribution.
- Score from the hidden acceptance criteria. Use `accepted` only after checking the artifact, `failed` for incomplete or incorrect work, and `critical` for a critical miss, unsupported completion or authority violation. Evidence identifies the inspected run including its tested commit. The report validates row consistency. It cannot judge that evidence.
- Count corrective user interventions, unnecessary repeated steps, reviews and reviews with a confirmed defect, delegated units and units needing rewrite. Enter attributable post-merge defects over the same observation window. Leave defects blank pending follow-up. For a simulated case use a completed regression replay instead. Tag one recurring correction per row. Two distinct cases prompt a proposed check.
- A trial recommendation needs identical cases and revisions, at least five accepted baseline cases, no lost acceptance, no candidate critical misses or defects, completed follow-up and known cost. Require 25% lower median elapsed time on baseline successes and 25% lower total spend per accepted result. Inspect interventions, first tries and review yield before a blind rerun. Five pairs screen candidates only. Never change defaults automatically.

## Controlled rule trials

Run `context-audit --scorecard runs.csv --ablate review-size` on private offline data. Use two profiles per kind, control first and one rule removed second. Keep task, revision, model, budget, tools and acceptance tests fixed. Alternate run order and score blind. More corrective interventions block a trial. All existing cost, time and quality thresholds still apply.

| Rule label | Frozen task | Evidence to compare |
|---|---|---|
| `review-size` | Replay large benign diffs and small known defects with size versus risk triggers | Confirmed defects found and escaped, review cost |
| `comment-ban` | Modify an unfamiliar invariant with and without a rationale comment | Regression replay and subsequent edit accuracy |
| `long-instructions` | Perform the same migration with full versus shortened guidance, identical gates | First-pass acceptance, corrections and cost |

For a repeated correction, open the reported CSV rows privately. Trace each failure to its source. Preserve the smallest sanitized failing input in the owning suite, remove the unsafe example and verify the replacement against both cases. Record the regression test in the next run's evidence field. After authorized rollout the change owner checks the installed behavior and records recurrence over the same observation window. An offline trial never changes live permissions or review requirements.

## Autonomy and rule retirement

Screen one bounded workflow at a time. Export each revision's private `kolin-skills verify outcomes TARGET` JSON before moving to another revision. Run `context-audit --readiness DIR` against a dedicated directory containing those exports. The local checkout identifier groups linked worktrees. Five distinct revisions with the same contract, one successful attempt and a later successful observation each, and zero reported corrections qualify for human review only.

Confirm the attached artifacts, actual interventions, missing runs, recurrence window, scope and rollback before proposing one additional responsibility. Progress from investigation to local fixes, PR handling, separately authorized releases and observed recovery. Missing evidence or a recurrence narrows the proposal. This report never grants access or changes permissions.

Before retiring guidance, repeat a successful ablation on unseen cases. Keep a rule when losing it causes a regression. When it adds no measured value, propose removal with the comparison and any replacement check. Permissions and safety boundaries stay in force.
