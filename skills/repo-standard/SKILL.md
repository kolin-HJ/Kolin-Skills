---
name: repo-standard
description: Kolin's 7-pillar deterministic-engineering standard and repo audit — Codebase Shape, Static Analysis, Testing, Formal Methods, Runtime, Feedback Loop, and Agent Judgment. Use when setting up gates, budgets or layout, planning a rebuild/port/migration, auditing one pillar or a full repo, or when Kolin says "audit", "harden", "what is it missing", "bring it up to standard", "close the gaps" or "make it agent-ready". Detailed per-pillar prompts, matrices and acceptance criteria live in references/pillars.md; shared consumer gates live in docs/consumer-gates.md.
disable-model-invocation: true
---

# Repo standard

Replace probabilistic AI decisions with deterministic engineering constraints wherever possible. The global policy owns approvals, code rules and tests. Shared consumer gates: `docs/consumer-gates.md`. Detailed per-pillar prompts, tool matrices and acceptance criteria: `references/pillars.md`. A unit is one change that one builder finishes and one check proves.

## North star

A codebase agents can manage without supervision, written so a person can read it. Make the correct approach the easiest one: pick the option an agent with little context gets right on the first try. Readable code breaks ties, because Kolin reviews by reading code. A reader opens one folder and understands one feature top to bottom, and every feature has the same shape. Gates guard this bar; they never replace it. When speed and long-term quality conflict, choose quality and say what it costs.

Rank gaps by demonstrated failure, impact and reach. An absent tool alone justifies no work. Treat same-file fixes as leads and inspect the actual changes before claiming rework. Propose the smallest check that catches a real failure.

## The 7 pillars

Load `references/pillars.md` for the audit prompts, stack-specific tool picks, risk-vs-cost rubrics and acceptance criteria. Run all 7 for a full repo audit, or one pillar when Kolin scopes to it.

| Pillar | Principle | Core mechanisms |
|---|---|---|
| 1. Codebase Shape | Make the correct approach the easiest one | Feature-first layout and budgets (`Layout`), illegal states unrepresentable, boundary parsing/encapsulation, dead code deleted, AST codemods over textual replacement |
| 2. Static Analysis | Catch problems before execution | Strict types, type-aware lint/format, circular-dep/boundary/unused-export checks, ratchets and banned APIs, conventions converted into automated rules in CI |
| 3. Testing | Verify behavior instead of trusting generated code | Integration and E2E first, recorded contract fixtures, property-based/fuzz/differential/snapshot chosen by risk, report-only mutation testing, fast `<60s` no sleeps |
| 4. Formal Methods | Mathematically verify critical invariants | Risk-vs-cost ladder across state machines, concurrency, financial math and authorization: Design by Contract -> property/model tests -> TLA+ (`statechart` / flow model check) -> Z3/SMT -> Lean/Coq |
| 5. Runtime | Make production observable, safe and reproducible | Runtime invariants and fail-fast assertions, structured logging/tracing, deterministic simulation, record/replay into regression tests, expiring feature flags and canary rollouts |
| 6. Feedback Loop | Give agents fast, reliable, low-token feedback | Reproducible builds, per-worktree sandboxes (`local-supabase`), affected-only fast test loops, local-CI parity, concise gate output, no cancelled checks |
| 7. Agent Judgment | Use AI judgment only where checks cannot reach | Audit `AGENTS.md`, rules, skills and review instructions (`Delete` / `Convert to check` / `Keep as judgment`), drift checks (`check-drift`), evals for success rate, rework and tokens |

## Quality bars

These add to the policy's Code and Done rules:

- **Readable:** a feature lives in one folder inside its budget (`Layout`). Files aim for 400 lines and split before the policy's 1,000 at a seam that owns one concept. When a complexity cap fires, simplify in place (a table, a `switch`, a state model); never split only to pass a metric.
- **Typed and encapsulated:** strict mode; parse once at boundaries into typed/branded values; counts of casts and `as unknown as` only fall.
- **AST codemods over text replace:** multi-file structural refactors and API migrations use AST tools (`ast-grep`, `ts-morph`, `jscodeshift`, `libcst`) instead of regex or textual find-and-replace.
- **Fail-fast runtime invariants:** critical state, authorization and financial assumptions assert at runtime with structured context rather than silently corrupting data.
- **Value check:** of every addition, ask whether it fixes the problem at its root or works around it. Remove what fails.
- **Tested fast:** under 60 s per module, no sleeps. External APIs replay recorded contract fixtures (for example MSW in Vitest); no live accounts in tests.
- **Small scope:** the unit changes only what its brief names. Delete out-of-scope code; never park it.
- **Componentized:** one shared component per UI pattern and one wrapper per third-party library, so a later switch changes one place.

## Layout

Organize by feature, not by technical layer. A layer split (`contract/`, `core/`, `server/`, `client/`) spreads one feature over four trees; that is how a single report page grew to 37 files and 3,800 lines.

```
src/
  foundation/        built once: transport, platform adapter, UI kit, formatting
  features/<name>/   everything for one feature: its contract, server, page, tests
```

- A feature folder starts with one file per side of a boundary (for example `contract.ts`, `server.ts`, `page.tsx`, plus tests) and grows a file only by the Readable rule.
- Boundary gates protect the layout: features never import each other, and a platform SDK or a library the repo wraps (Componentized) is imported only in `foundation/`. Inside a feature, gate only a runtime boundary (the page never imports the server file); never add layer folders.
- **Framework routes.** Where the framework owns the route tree (Next.js `app/`), a feature is its route folder plus at most one folder beside the shared code (`lib/<feature>/`), and the plan lists both under `paths`. Nothing one feature owns sits at the shared root. The same budgets, boundary gates and feature read apply.
- Budget per feature, in source files and lines with tests excluded, set in the plan Kolin reviews: `.pstack/feature-budgets.json`, or `--plan <file>`, shaped `{"features": {"<name>": {"kind": "edit", "paths": ["<folder>"]}}}`. Defaults: a read-only page 5 files and 800 lines, an edit page 7 and 1,200, a core write flow 12 and 2,500. `feature-budget` reports the counts. Over budget fails review. Over twice the budget, the feature stops growing: `feature-budget --base <integration branch>` fails a change that adds net source lines to it, and the repo runs that in its gate. The way through is to cut the feature back, or to raise its budget in the plan, which Kolin approves in the PR. Splitting files does not lower a feature's total.
- **Feature read.** A fresh agent opens one finished feature with no brief beyond its name, traces one request from the page to the data, and reports the files opened, the lines and every file under 40 lines with one importer (inline it), except a single library wrapper (Componentized: one wrapper per third-party lib).

## Guardrails

- Prefer deterministic checks over prose rules. A new prose rule must replace one. A miss seen twice becomes a check, not a sentence. A ratchet starts at today's count and goes to zero. The rule message names the fix.
- **Ratchet counts.** One baseline file counts `any`, `@ts-ignore` / `@ts-expect-error`, `eslint-disable` without a `-- <reason>`, files over 1,000 lines, comment lines outside lint directives, and each banned API below. CI compares the PR's counts to the base branch's and fails on a rise, so a count only falls.
- **Banned APIs.** An API that needs nuance to use well and that agents keep misusing (React `useEffect`, `setTimeout`, `requestAnimationFrame`) is banned in product code by a lint rule, and allowed only inside one foundation wrapper. The message names the replacement. Start a ratchet at today's count, then remove the old uses in a stacked PR, because agents copy what they find.
- **Flow model check.** A write flow with a model skill (Pillar 4) gets a CI check: a PR that changes a covered file changes the model or names it in the body. Lint cannot see a stale check or a wrong event order; a model can.
- **No cancelled checks on merge.** A job that concurrency cancels reports as red and hides real red. Every required job ends as success, failure or skipped on a merged PR.
- Every gate names the bug it prevents. Gate tooling stays under about a quarter of the app's lines.
- Metric gates report and never block an edit, commit or push, because agents pass a blocking metric by cutting code into fragments. Metric gates are cyclomatic and cognitive complexity, CRAP, mutation score, `max-depth`, `max-lines-per-function`, `max-statements`, `max-params` and `max-nested-callbacks`. The two blocking size rules are the policy's 1,000-line limit, at pre-commit or pre-push, and growth of a feature already over twice its budget (`Layout`). Turning off a blocking metric gate is its own PR with Kolin's yes.
- Strict TypeScript and a type-aware linter (oxlint, oxfmt) where the repo uses TS; strict typing and linter (`ruff`, `pyright`/`mypy`, `import-linter`) where it uses Python.
- Errors in plain TypeScript unless the user asks for an effects library: a `Result` union, tagged error kinds with a fix hint, an exhaustive `switch`, one retry owner, one rate limiter and a timeout per external connection, and outside writes that are safe to retry (an idempotency key or an upsert).
- Gates run locally: pre-commit (about 10 s), pre-push (a few minutes) and a `verify` command. Where a repo has CI, each CI job's command also runs in the local check, so CI never finds a new failure.
- A rebuild, port or migration of a live feature starts with `.pstack/parity.md` before any builder runs: one row per behavior a user relies on (`behavior | live file:line | smoke step | status`). Each brief carries its rows, and a cutover waits until every row passes or carries Kolin's approved cut.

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

The global policy owns the PR proof rule. Copy `references/pr-verification.md` into `.github/PULL_REQUEST_TEMPLATE.md`, or merge the Visual proof and `Ran:` / `Not run:` lines into an existing template. `pr-body` prints Visual proof when the diff has a `.tsx` or `.jsx` file. CI body-lint is the ratchet when recent PRs skip that shape: copy `assets/check-pr-proof.mjs` to `scripts/` and `assets/pr-proof.yml` to `.github/workflows/`, then set `RUNNABLE_SOURCE`, `APP_PROOF_COMMAND` and `branches` for the repo.

## Audit a repo

Read only. Measure, do not guess, and record each row's command and count. Start by running `kolin-skills audit <repo>` (or `--json`) to collect deterministic counts for Outcomes and Pillars 1-7 before reading files. Load `references/pillars.md` for each pillar's audit prompt, evaluation matrix and acceptance criteria.

| Pillar / Area | Measure |
|---|---|
| **0. Outcomes** (first) | Measure this first, because it ranks every pillar below. Over the last 30 days on the integration branch (`git log --no-merges --since="30 days ago" --format=%s`): share of `fix`/`revert` subjects, count per scope (`fix(<scope>)`), and the top three bug classes. Record the repo's trust script if present, share of merges followed by a same-file fix within 7 days, and share merged with a real red check |
| **1. Codebase Shape** | Feature-first vs layer-first (`Layout`); per-feature folder span and file/line counts vs budget (`feature-budget --base <ref 30d back>`); files >1,000 lines, long functions, deep nesting, duplicates (`jscpd`), single-caller helpers, files <40 lines with one importer (except a single library wrapper), CRAP >=10 (report-only; blocking metric gate is a gap); illegal states representable via booleans/nullable bags/unparsed primitives; wrapped libs imported outside `foundation/`; parked/dead code; swallowed errors, try/catch around own code, retries outside one owner; repeated textual migrations that need AST codemods; run one Feature read and report its trace |
| **2. Static Analysis** | Strict typecheck (`any`, casts, non-null assertions, untyped JS), formatter, type-aware linter, dead-code/unused-export check (`knip` or stack equivalent), circular-dep and import-boundary checks (`dependency-cruiser` / `import-linter`), custom lint/AST rules for recurring conventions; baseline ratchet file with target 0 and CI base-branch diff comparison; banned APIs; CI security & pins (unpinned GitHub Actions `uses:`, `pull_request_target` checking out PR head, `delete_branch_on_merge`, required jobs on staging/default, pinned CI tool versions, one pinned runtime version) |
| **3. Testing** | Behavior-driven coverage (policy, Done) prioritizing integration and E2E on critical paths; pointless tests to delete (constants, config, prose, file existence); test-to-code ratio from `pr-body` (report-only); recorded contract fixtures (MSW/schema contracts); slow or sleeping tests; gaps where property-based, fuzz, differential (parity) or snapshot testing pays off; report-only mutation testing (Stryker on changed files, never blocking) |
| **4. Formal Methods** | Inventory critical state machines, concurrency/locks/claims/queues/retries, financial calculations and authorization rules; count flows with neither documented invariants nor a model skill (`model-*`, `statechart`/TLA+, Z3/SMT, Design by Contract) and match against `fix` subjects in Outcomes; verify CI flow-model check where models exist |
| **5. Runtime** | Critical runtime invariants and fail-fast assertions; structured logging, distributed tracing and correlation IDs; error reproducibility (deterministic simulation with seeded clock/RNG, record/replay from prod failure into regression test); safe rollout controls (expiring feature flags, canary/rollback criteria); `Production error brief` readiness |
| **6. Feedback Loop** | Wall-clock latency of local pre-commit (~10 s), pre-push, build, test and CI jobs; local-CI command parity (any CI-only check is a gap); required jobs ending `CANCELLED` on merged PRs (`gh pr list --state merged --json statusCheckRollup`); reproducible builds and per-worktree sandboxes (`local-supabase`); affected-only fast test loops; noisy gate/test output wasting agent tokens; `verifier` vs `senior-reviewer`/`interrogate` ratio from `context-audit --window` |
| **7. Agent Judgment** | Root `AGENTS.md` under ~1,500 words (`wc -w`, no `CLAUDE.md` copy, code-shape rules first, each factual claim verified against code: followed, contradicted `file:line`, or uncheckable); triage every rule in `AGENTS.md`, rules, skills and review instructions into `Delete` / `Convert to check` / `Keep as judgment`; approval text conflicts (asking on reversible work-branch steps); drifted repo agents (`senior-reviewer` < Opus, `poteto-agent` < Sonnet); `kolin-skills check-drift <repo>`; PR verification template & recent PR body compliance; evals tracking agent success rate, rework rate and token usage |
| **UI (if any)** | Raw tables, raw hex colors, screens without 390 and 1440 px checks, tap targets, UI PRs missing before/after screenshots |

Write `.pstack/gap-report.md`, or the path Kolin names:

1. **Outcomes baseline** (30-day fix/revert share, top bug scopes, rework rate, token/validation latency).
2. **Pillar scorecard** (met, partial or missing per pillar, with exact command + count).
3. **Ranked gaps** by risk times reach (data loss, security and money first, then gates/feedback loop, then shape/readability; inside a tier, the scope with the most fixes in Outcomes first).
4. **Acceptance criteria & phased plan**: each phase names one cohesive slice (one pillar or gap), its objective **Acceptance criteria**, its **Done when** command, and the **decisions Kolin owns** in one bundled ask (recommended option first).

Stop at the report unless Kolin asked you to close the gaps.

To close gaps, run each phase as a pstack playbook (Refactoring, Feature), gates and feedback loop first, and rerun the rows it touched before the next phase. Gap PRs merge into a `gaps/<date>` branch, never into the integration branch ahead of feature work, and ship as their own release after Kolin reads each PR's value case. A split cuts at a seam that owns one concept; never split to lower a complexity or CRAP count. A whole-repo program runs pstack's `figure-it-out`.
