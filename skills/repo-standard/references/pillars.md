# 7-Pillar Engineering Reference

Detailed audit prompts, deterministic tools, risk-vs-cost rubrics and acceptance criteria for `skills/repo-standard/SKILL.md`. Replace probabilistic AI decisions with deterministic engineering constraints wherever possible.

---

## 1. Codebase Shape

**Goal:** Make the correct approach the easiest one.

**Audit prompt:** Audit the codebase for structural issues that cause agent errors. Make illegal states unrepresentable through types, improve encapsulation and module boundaries, remove dead code, and prefer AST-based codemods over textual replacements.

**What to look for:**
- **Illegal states representable:** parallel booleans (`isLoading`, `isError`, `hasData`), nullable field bags that must agree, raw strings/numbers crossing domain boundaries instead of parsed/branded types (`UserId`, `MoneyCents`, `NonEmptyString`). Replace with discriminated unions and pure `transition()` (`templates/state-machine/`).
- **Leaky encapsulation & boundaries:** features importing each other's internals, data/foundation importing features, wrapped SDKs imported outside `foundation/`, repeated normalization (`toLowerCase()`, `trim()`, schema parse) at call sites instead of once at the boundary.
- **Agent traps & dead code:** duplicate paths for one task, pass-through wrappers, unused files/exports/flags, parked legacy code agents keep copying.
- **Textual mass-edits:** multi-file refactors or API migrations done with `sed`/regex/search-replace instead of AST codemods (`ast-grep`, `ts-morph`, `jscodeshift`, `libcst`, `grit`).

**Acceptance criteria:**
- Every core lifecycle has one typed state union, one pure `transition`, and one owner file (`structure-review` passes with zero rung-1/rung-2 findings).
- Boundary parsing converts untrusted input into domain types once at ingress.
- Dead exports/files are zero (`knip` or stack equivalent green) and feature folders stay inside budget.
- Repeated multi-file refactors use a checked-in or reproducible AST codemod script rather than manual textual replacement.

---

## 2. Static Analysis

**Goal:** Catch problems before execution.

**Audit prompt:** Audit type checking, linting, formatting and architectural constraints. Turn coding conventions into automated checks. Detect circular dependencies, unused exports and import violations. Integrate everything into CI.

**Deterministic tool map:**

| Check | TypeScript / JS | Python |
|---|---|---|
| Strict types | `tsc --noEmit` (`strict`, `noUncheckedIndexedAccess`) | `pyright --strict` or `mypy --strict` |
| Lint & format | `oxlint` + `oxfmt` (or Biome / ESLint) | `ruff check` + `ruff format --check` |
| Circular deps & boundaries | `dependency-cruiser` (`templates/consumer-gate/dependency-cruiser.cjs`) or `oxlint` `import/no-cycle` | `import-linter` / `tach` |
| Unused exports & files | `knip` (`templates/consumer-gate/knip.json`) | `vulture` / `ruff` `F401`/`F841` |
| Custom conventions | `ast-grep` rules (`sg scan`), ESLint/oxlint `no-restricted-syntax`/`no-restricted-imports` | `ast-grep` rules, custom `ruff`/`flake8` checks |

**Convention-to-check loop:**
1. Pull every recurring review comment and `AGENTS.md` coding convention.
2. Follow the cleanup and enforcement sequence in [engineering constraints](engineering.md).
3. Delete the prose rule once CI enforces it.

**Acceptance criteria:**
- Formatter, type-aware linter, strict typecheck, circular-dep, import-boundary and unused-export checks all run in one local command and in CI.
- A full scan finds zero violations of each new rule. Replay a failing fixture to prove the gate catches recurrence.
- Zero blocking complexity/metric gates (metric gates report only).

---

## 3. Testing

**Goal:** Verify behavior instead of trusting generated code.

**Audit prompt:** Identify critical testing gaps. Prioritize integration and E2E tests. Evaluate snapshot, property-based, fuzz, differential and contract testing. Use mutation testing to measure test effectiveness.

**Test selection rubric (highest signal per token first):**

| Technique | Use when | Skip when |
|---|---|---|
| **Integration & E2E** (default priority) | Main user flows, DB/auth/API boundaries, multi-module write paths (use real local DB via `local-supabase` or `pglite-replay`) | Pure leaf math already covered by unit/property tests |
| **Contract testing** | External APIs, webhooks, queues, cross-service schemas (recorded fixtures like MSW, OpenAPI/JSON-Schema/Zod contract assertions) | Internal private helpers |
| **Property-based testing** (`fast-check`, Hypothesis) | Parsers, serializers, pricing/tax/currency math, state machine transitions, idempotency, sort/filter invariants | Simple CRUD wiring with no algebraic invariants |
| **Differential testing** | Rewrites, ports, migrations, query/engine optimizations (run old and new implementations on identical inputs and assert parity) | Net-new features with no reference oracle |
| **Fuzz testing** | Untrusted user/file/protocol parsers, auth/token/path decoders, security boundaries | Trusted internal glue |
| **Snapshot testing** | Stable serialized outputs (CLI help, generated SQL/AST, email/wire payloads) reviewed in diffs | Fragile DOM trees or large UI markup that causes rubber-stamp updates |
| **Mutation testing** (Stryker, `mutmut`) | Measuring whether critical tests actually fail on broken logic — **report-only** on changed files, never a blocking score | Trivial config or boilerplate |

**Acceptance criteria:**
- Every high-risk path (access, money, data loss, past bug, main flow) has an integration or E2E test that fails when the behavior breaks.
- External APIs use recorded contract fixtures; zero live network calls or `sleep` calls in test suites; every module runs in `<60s`.
- Pointless tests (constants, config, prose, file existence) are deleted.
- Mutation testing runs report-only on critical changed modules when evaluating test quality.

---

## 4. Formal Methods

**Goal:** Mathematically verify critical system properties.

**Audit prompt:** Identify correctness requirements in state machines, concurrency, financial calculations and authorization. Evaluate TLA+, Lean, Coq, Z3 and design by contract based on risk and cost.

**Risk-vs-cost escalation ladder** (use the cheapest method that rules out the failure mode):

| Level | Method / Tool | Best fit | Cost |
|---|---|---|---|
| 1 | **Design by Contract** (pre/postconditions, typed invariants, exhaustive switches, DB `CHECK`/unique/FK constraints) | Every module, API boundary, DB write, invariant that must hold on every call | Very low — default everywhere |
| 2 | **Stateful property / model-based testing** (`fast-check` commands, Hypothesis `RuleBasedStateMachine`) | Stateful UI/domain models, caches, idempotent retries, CRUD state machines | Low |
| 3 | **Model checking — TLA+ / `statechart`** | Concurrency, distributed protocols, locks, claims, queues, sagas, retry/timeout interleavings, multi-step lifecycles | Medium — required for high-risk concurrent write flows |
| 4 | **SMT solving — Z3** | Authorization / RBAC / tenant-isolation policy equivalence, pricing/discount/tax/routing rule conflicts, schedule/quota satisfiability | Medium |
| 5 | **Theorem proving — Lean / Coq** | Core ledger conservation laws, cryptography, consensus/scheduling kernels where a single edge-case bug is catastrophic | High — only when blast radius justifies proof maintenance |

**Acceptance criteria:**
- Every critical state machine, concurrent write flow (lock/claim/queue/retry), financial calculation and authorization boundary is inventoried with its invariant and chosen verification level.
- Any TLA+/Z3/formal model has a CI staleness check linking covered source files to the model (`Flow model check`).
- High-risk concurrent flows (`fix` hotspots in Outcomes) have a checked `statechart` / TLA+ spec or written transition proof.

---

## 5. Runtime

**Goal:** Understand what is actually happening in production and make failures reproducible and diagnosable.

**Audit prompt:** Identify runtime invariants. Introduce assertions, observability and tracing. Evaluate deterministic simulation, record/replay, feature flags and canary releases. Make failures reproducible and diagnosable.

**Audit checklist:**
1. **Runtime invariants & assertions:** assert impossible states, conservation laws (e.g. non-negative inventory, balanced ledger entries), tenant isolation and post-write assumptions with structured context (never silently coerce with `?? 0` or swallow errors).
2. **Observability & tracing:** structured JSON logs (no secrets), correlation/request IDs propagated across boundaries, OpenTelemetry traces/spans on external calls and slow paths, actionable error payloads pointing to owner/state.
3. **Deterministic simulation:** inject clock (`now()`), randomness (seeded PRNG), and I/O boundaries in core domain/retry/scheduler logic so multi-step time/concurrency bugs reproduce with one seed.
4. **Record / replay:** capture failing production inputs (sanitized of secrets/PII) so a production bug becomes a local regression test in minutes (`Production error brief`).
5. **Safe rollouts:** feature flags for risky behavior changes (each flag has an owner and an expiry/removal ticket; clean up after rollout), canary or staged rollout criteria with automated rollback signals (error rate, latency, invariant violation count).

**Acceptance criteria:**
- Critical financial, authorization and state-transition invariants are checked at runtime and emit structured alerts with correlation IDs on violation.
- A production failure produces a `Production error brief` (repro steps, trace/log link, `file:line`, failing test) without manual guesswork.
- Core time/randomness-dependent logic accepts injected deterministic clock/seed in tests.
- Active feature flags have owners, rollback paths and cleanup dates; zero dead flags remain.

---

## 6. Feedback Loop

**Goal:** Give agents fast, reliable engineering feedback with low validation latency and token waste.

**Audit prompt:** Identify build, test and CI bottlenecks. Establish reproducible builds, sandboxed environments, fast test loops and automated CI gates. Reduce validation latency and token consumption.

**What to measure:**
- **Latency breakdown:** wall-clock time for pre-commit (target ~10 s), typecheck, affected tests, full test suite, build, and each CI job (p50/p95).
- **Reproducibility & sandboxing:** pinned toolchains/lockfiles, per-worktree isolated DB/services (`local-supabase`, no shared `localhost:5432` or Docker DB collisions), zero manual setup steps.
- **Local-CI parity:** every required CI job runs identically locally; zero CI-only surprises; zero `CANCELLED` required checks on merged PRs.
- **Token efficiency:** noisy test/build stdout trimmed to concise failure summaries, affected-file test runners before full-suite runs, caching (build/typecheck/turbo/CI cache), flaky-test rate at zero. Use `context-audit --sessions --window` to spot failing tool loops, hook blocks and excess review spawns.

**Acceptance criteria:**
- Pre-commit finishes in ~10 s; targeted module feedback finishes in `<60 s`; every CI job is runnable locally with the exact same command.
- A fresh worktree boots and runs the full gate with zero manual intervention or shared-state conflict.
- Failure outputs are concise and actionable (failing assertion + file:line + fix command, not thousands of noise lines).

---

## 7. Agent Judgment

**Goal:** Only rely on AI judgment when deterministic checks are not enough.

**Audit prompt:** Audit `AGENTS.md`, rules, skills and review instructions. Convert enforceable rules into automated checks. Keep instructions that genuinely require judgment. Build evals for success rates, errors and token usage.

**Rule-triage method (run on every file in `AGENTS.md`, rules, skills, reviewer prompts):**

| Disposition | When to pick it | Action |
|---|---|---|
| **Delete** | Contradicted by code, superseded by a check or redundant with an authoritative source | Cite the replacement. Test uncertain rules on matched cases. Preserve rare safeguards |
| **Convert to check** | Mechanical or pattern-checkable (imports, naming, file size, banned APIs, PR format, forbidden git commands, secret reads, model pins) | Move into linter, typecheck, hook, or CI test with the fix in the error message; delete the prose |
| **Keep as judgment** | Genuinely requires taste, tradeoff analysis, product intent, or architecture design (one-page shape, cut list, readability ties, risk framing) | Keep short, sharp and budget-capped (`AGENTS.md` <1,500 words; global policy ≤2 KB) |

**Agent evals & hill-climbing metrics:**
- **Success rate:** share of tasks/PRs passing the gate on first push without human intervention.
- **Error / rework rate:** 30-day `fix`/`revert` commit share and 7-day same-file follow-up fix rate (`Outcomes`).
- **Deterministic catch ratio:** issues caught by local/CI gates vs. AI/human review rounds.
- **Token & latency budget:** tokens, cost, tool failures and hook blocks per session/PR (`context-audit --sessions --window`), plus benchmark task replay when changing core skills or policy.

**Acceptance criteria:**
- Every rule in `AGENTS.md`, skills and review instructions has been triaged; zero enforceable rules remain prose-only once seen failing twice.
- `kolin-skills check-drift <repo>` passes; zero contradicted factual claims in `AGENTS.md`; zero unused skills consuming context.
- Baseline eval metrics (rework rate, gate catch rate, tokens/PR) are recorded before and after workflow/skill changes.
