---
name: repo-standard
description: Kolin's 7-pillar deterministic-engineering standard and repo audit — Codebase Shape, Static Analysis, Testing, Formal Methods, Runtime, Feedback Loop, and Agent Judgment. Use when setting up gates, budgets or layout, planning a rebuild/port/migration, auditing one pillar or a full repo, or when Kolin says "audit", "harden", "what is it missing", "bring it up to standard", "close the gaps" or "make it agent-ready". Detailed per-pillar prompts, matrices and acceptance criteria live in references/pillars.md; shared consumer gates live in docs/consumer-gates.md.
disable-model-invocation: true
---

# Repo standard

Prevent recurring failures in this order. Remove the misleading example or redesign the API. Enforce remaining invariants with types, tests or CI. Keep judgment in skills. Turn repeated review feedback into reproducible cases. The global policy owns approvals, code rules and tests. Shared consumer gates: `docs/consumer-gates.md`. Detailed per-pillar prompts, tool matrices and acceptance criteria: `references/pillars.md`. A unit is one change that one builder finishes and one check proves.

## North star

A codebase agents can manage without supervision, written so a person can read it. Make the correct approach the easiest one: pick the option an agent with little context gets right on the first try. Readable code breaks ties, because Kolin reviews by reading code. A reader opens one folder and understands one feature top to bottom, and every feature has the same shape. Gates guard this bar; they never replace it. When speed and long-term quality conflict, choose quality and say what it costs.

Rank gaps by demonstrated failure, impact and reach. An absent tool alone justifies no work. Treat same-file fixes as leads and inspect the actual changes before claiming rework. Propose the smallest check that catches a real failure.

## Load by task

Paths are relative to this skill. Open only the reference the task needs.

- For a repo or single-pillar audit, follow [the measurement and report checklist](references/audit.md). Use the relevant sections of [the seven pillars](references/pillars.md) for stack-specific choices and acceptance criteria.
- For layout, quality bars, feature budgets, parity, gates or a rebuild, use [engineering constraints](references/engineering.md). Read the affected section before changing that area.
- For production errors, UI work or PR evidence, use the sections below.

## Production error brief

A health pulse or nightly quality pass that finds a production error writes this brief and stops. Do not fix until Kolin says yes (policy, Approvals).

```
Repro:
1. <step>
Logs / Trace: <exact error; correlation/trace id; timestamp; link>
Suspected: <file:line>
Failing test: <path, or none>
```

## UI bar

Desktop and phone both clean and professional, tables become cards on phones, tokens only, Kolin's library picks and craft bar: see the `ui-bar` skill (`skills/ui-bar/SKILL.md`).

## PR Verification

Use the recorded run format in `docs/workflows.md`. For repositories with `.kolin-verify.json`, discover the relevant behavior with `kolin-skills verify discover`. Run the mapped checks and compare against a frozen acceptance case where available. For manual runs use `passed` or `ok` and put details on a separate line. Copy `references/pr-verification.md` into `.github/PULL_REQUEST_TEMPLATE.md`, or merge the Visual proof and `Ran:` / `Not run:` lines into an existing template. `pr-body` prints Visual proof when the diff has a JSX, TSX or stylesheet edit outside tests. For CI validation, copy `assets/check-pr-proof.mjs` to `scripts/` and `assets/pr-proof.yml` to `.github/workflows/`, then set `RUNNABLE_SOURCE`, `APP_PROOF_COMMAND` and `branches` for the repo.
