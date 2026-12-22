---
name: full-send
description: "Only when Kolin says full send or invokes /full-send. Take an approved task to a proven, green PR and stop before merge."
disable-model-invocation: true
---

# Full send

Explicit invocation only. Kolin may be away. Resume the task or PR at the first unfinished step. Keep existing approvals and limits. Never merge the PR, enable auto-merge or call a merge API.

## Authority

- Commit and push a work branch, open or update its PR, merge its base into it, and reply to reviews and resolve threads you fixed. Preserve contributors' commits or credit them.
- Run local apps, servers, browsers and simulators and capture proof. Keep evidence free of secrets.
- No force push, rebasing pushed work, protected pushes, deploys, releases, triggering workflows, dependencies, schema or migration changes, shared data writes, environment edits or secrets. A production promotion PR needs explicit approval.
- Respect every guard. Never work around a block. Stop for missing authority, conflicting reviews, unclear intent, a scope change or the same failed check after three different fixes. Honor stricter repo limits.

## Work

1. Read the request and repo guidance. Identify the base, current head and observable result. Use the matching pstack playbook and `pstack-local` as needed. Keep one owner for each task.
2. Build the smallest complete change. Exercise the real behavior. Inspect the diff, remove unrelated changes and run `diff-audit <base>`. Fix blocks or explain permitted exceptions in the PR. Check the diff against the [structure route](../../docs/workflows.md#structure).
3. Prove the final change. Run required gates, including hooks. Reuse results only for the same tree, base, inputs and environment. A later edit invalidates affected proof. A changed base requires a new comparison. Never skip a required gate.
4. Use the repo template or `pr-body <base> --feature NAME=PATHS`. Under `## Verification` give each command and observed result as `Ran:` or explain `Not run: <check>, because <why>`. Include the tested SHA and artifact links. Apply `ui-bar` to UI changes.
5. Use one fresh read-only senior-reviewer on the final diff over 300 lines or any release. Send the request, base and head, evidence paths and PR draft without the builder's reasoning. On Codex use `fork_turns="none"`. Reserve interrogate for high risk or explicit asks. Recheck changed code once after fixes. A check completing on unchanged code needs no new reviewer.
6. Invoking full send requests monitoring. In T3 use the PR tools, arm `watch_pull_request` in the owner thread and end the turn. On wake read only what changed. Elsewhere use the host watcher. Merge a moved base into the work branch, resolve in scope, prove again and push normally.

## Finish

Fix concrete review findings. Explain declined suggestions briefly. Start replies with `> [!NOTE]` and `> 🤖 **<model> responding on behalf of Kolin**` on separate lines, then a blank line. Resolve only after receiving the reply URL.

Ready means the final diff, published title, body and evidence agree, required reviews and bots finished, blockers resolved, all required checks passed and the host reports a clean mergeable PR. Skipped or pending required checks block readiness. With no required checks, all checks that ran must pass and none may be pending. Confirm the base is current. Unwatch in T3 before handoff.

Lead with the linked PR and what Kolin needs to decide. Give the tested head, strongest evidence and remaining risk. Keep details, decisions, review findings and skipped checks in the PR. When blocked, recommend the smallest way forward. Never imply that ready means merged.
