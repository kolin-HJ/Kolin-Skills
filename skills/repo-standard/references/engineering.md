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
