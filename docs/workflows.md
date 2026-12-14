# Workflows

The policy owns approvals. Use the smallest path that proves the requested outcome.

## Returning to a task

Read the request and the last handoff. Check what moved before acting. For local work, one `git status --short --branch` plus the relevant diff usually suffices. For PR work read the head, base, checks and outstanding reviews together. Reuse this snapshot until a write or outside change can invalidate it.

- A status question gets the result, remaining work and next owner. Keep authorized work moving.
- “Continue” resumes the approved scope. Reuse an explicit yes for the exact action. No new merge, release, deployment or message authority follows from it.
- After a failure, isolate the cause, change one thing and retry the affected check. Use `gate-run -- <command>` for noisy gates and `wait-ready` for local readiness. Preserve exit codes and full logs.
- For unattended PR work, explicit `full send` covers implementation, proof, independent review where required, fixes and watching through green. Stop before merge. A normal coding request never grants those extra permissions.

## One-page shape

Show the user outcome, the best design from scratch, the smallest viable change, the benchmark and what to cut. Include affected roles, visible behavior, state transitions, ownership, files, boundaries and first slice when relevant. Ask only questions whose answers change the work. Bundle the decisions, recommended option first. Run structure-review on the blueprint and first slice. Wait for approval before copying the pattern.

## Brief

Give the original request, owned files, constraints, observed result that proves success and exclusions. Keep small sequential tasks with the parent. Start independent review without the builder's conversation. Provide base, head, PR draft and evidence locations. Separate the code verdict from outstanding checks.

## Pull request

Use the repo's template or `pr-body <base> --feature NAME=PATHS`. Aim for 1,500 characters. Lead with what changed for the user and where the reviewer should look first. Include net lines, tested head, evidence and gaps. A passing build alone cannot prove the user flow.

Before handoff, compare the published title and body with the final diff. Correct stale claims on a PR you own when edits are authorized. For a stack, describe only the changes since each PR's base.

## Handoff examples

**Order export is fixed locally.** The failing CSV now imports. The staging check is still running and I’m watching it.

**Decision needed on refunds.** I recommend preserving the old records so finance can reconcile them. That adds one migration. Approve the migration?

**Search is ready for review.** PR 42 passed CI. I verified the empty and populated states on desktop. Mobile Safari is still untested.

## Release

About every ten merged PRs or weekly, generate the release body from merged PRs. A fresh senior-reviewer reads the release as a structural diff. Release approval stays separate.
