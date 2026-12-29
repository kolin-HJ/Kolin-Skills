<div align="center">

# Kolin-Skills

**One rule book for every coding agent I use.**

Claude Code, Codex, Cursor, Grok Bot and Antigravity all get the same rules, skills, helpers and safety checks from this one repo.

![Claude Code](https://img.shields.io/badge/Claude_Code-d97757)
![Codex](https://img.shields.io/badge/Codex-10a37f)
![Cursor](https://img.shields.io/badge/Cursor-000000)
![Grok Bot](https://img.shields.io/badge/Grok_Bot-555555)
![Antigravity](https://img.shields.io/badge/Antigravity-4285f4)
![check](https://github.com/kolin-HJ/Kolin-Skills/actions/workflows/check.yml/badge.svg)

[What it is](#what-it-is) · [What's inside](#whats-inside) · [Install](#install) · [How work runs](#how-work-runs) · [Guardrails](#guardrails) · [Skills](#skills) · [Tools](#what-each-tool-gets) · [Change this repo](#change-this-repo) · [Reference](#reference)

</div>

## What it is

Every coding agent reads setup files from a folder in your home directory: rules, skills, helper agents and hooks. Without this repo, each tool has its own copy, and the copies drift apart.

This repo is the one real copy. A single command links each tool's home folder back to it. Change a file here, and every tool sees the change.

> Think of it like one master playlist that every speaker in the house plays from, instead of a separate CD in each room.

```mermaid
flowchart LR
  repo["📦 Kolin-Skills"] --> cc["Claude Code"]
  repo --> cx["Codex"]
  repo --> cu["Cursor"]
  repo --> gk["Grok Bot"]
  repo --> ag["Antigravity"]
```

It is built on [pstack](https://github.com/cursor/plugins), Lauren Tan's method for agent work. pstack says *how* to plan, build, review and ship. This repo adds only what pstack does not cover: my approval rules, my code preferences, a few skills of my own, and hooks that enforce the rules instead of only asking.

## What's inside

| Part | Folder | What it does |
|---|---|---|
| 📜 **Policy** | `policy/` | The short rule book every agent loads at the start of a session: approvals, the coding lane, secrets, proof, smallest correct diff, done, and the quality bar |
| 🧰 **Skills** | `skills/` | Extra know-how an agent loads when a task needs it, such as running a local database or writing release notes |
| **Subagents** | `agents/` | Helper agents the main agent can start: a builder and a reviewer |
| 🛡️ **Hooks** | `hooks/` | Small scripts that run around each agent action. They block risky actions and lint changed code |
| ⚙️ **Tool settings** | `claude/`, `codex/`, `cursor/`, `antigravity/` | Each tool's managed settings, hook wiring and status line |
| 📦 **Third-party pins** | `upstream/` | Git pins in `upstream/vendor.json` and CLIs in `upstream/tools.json` at exact versions. The `skills` CLI (`npx skills`) is not pinned and floats to latest. The skill packs it installs are pinned to a release tag in `upstream/skills.json` and `upstream/profiles.json`. They are installed, never copied in |
| 🧪 **Gate** | `bin/`, `tests/`, `.githooks/` | The `kolin-skills` CLI, small helper CLIs, and the tests that must pass before a push |
| 📚 **Docs** | `docs/` | How to keep a machine on `main`, how to check other repos for drift, workflow templates, and the consumer-gate recipe |

## Install

You need **git**, **`jq`**, **Python 3.9+** and **Node 22.20+**, with a global npm folder you can write to (Homebrew, nvm, fnm or Volta Node all work). The repo is public, so the clone needs no login.

```sh
git clone https://github.com/kolin-HJ/Kolin-Skills.git ~/Kolin-Skills
python3 ~/Kolin-Skills/bin/kolin-skills install
```

What `install` does:

1. Installs pstack at its git pin and the CLIs at their pinned versions. The `skills` CLI (`npx skills`) is not pinned and floats to latest. The skill packs it installs are pinned to a release tag in `upstream/skills.json` and `upstream/profiles.json`.
2. Links the repo into each tool's home folder.
3. Puts `kolin-skills` and the helper CLIs in `~/.local/bin`.
4. Runs `kolin-skills check` to prove the setup works.

Then open any agent in any repo. There is nothing to start.

Good to know:

- **Keep the clone where it is.** The home folders link into it.
- **Do not edit the clone.** Local edits stop automatic updates. Put project rules in that project's own `AGENTS.md`.
- **Node older than 22.20:** `install` skips the third-party parts and says so.
- **Offline:** `install` links what it has and exits with code 1.

For local Bash call counts, error rates and the ten longest calls, see the optional [Claude transcript CLI](bin/transcripts/README.md). It requires a separate Blood build.

## Install (for agents)

Given this repo's URL and "install this", run these steps in order. Stop at the first failure and read its message.

```sh
for tool in git jq python3 node; do command -v "$tool" >/dev/null || echo "missing: $tool"; done
python3 -c 'import sys; assert sys.version_info >= (3, 9), sys.version'
node -e 'const [major, minor] = process.versions.node.split(".").map(Number); if (major < 22 || (major === 22 && minor < 20)) process.exit(1)'
CLONE="${KOLIN_SKILLS_DIR:-$HOME/Kolin-Skills}"
git clone https://github.com/kolin-HJ/Kolin-Skills.git "$CLONE"
python3 "$CLONE/bin/kolin-skills" install
export PATH="$HOME/.local/bin:$PATH"
kolin-skills check --quick
```

Keep the clone where it is, because the home folders link into it. `check --quick` takes a few seconds. It passes only when every link resolves, the hooks and policy are wired, and the pstack skills that must start on their own (`architect`, `how`, `statechart`, `thermo-nuclear-code-quality-review`) have no `disable-model-invocation` line. Then start a new session: a running agent keeps the skills and policy it loaded at start.

## How work runs

Ask for the outcome in plain words, such as "fix the redirect bug on login". The agent picks the right skill and does the work.

1. The parent handles the task through proof. It can split independent work across builders.
2. Verify the real behavior and run the required gates. Reuse current results when inputs have not changed.
3. Open a PR with the tested commit, evidence and remaining gaps. For unattended follow-through say **full send** once. The agent handles in-scope fixes and watches checks until ready or blocked.
4. I review and merge. See [examples of short handoffs](docs/workflows.md#handoff-examples).

Proof on the real running app comes first. A build over about 10 files, or one that adds a lifecycle, shows a blueprint first; `structure-review` reads it and the first slice, and the slice waits for a yes before builders copy. A smaller diff gets a structure pass only when it adds a second writer, crosses a module boundary in a new direction or adds a second path for one task ([route](docs/workflows.md#structure)). Spawn `senior-reviewer` on a PR over about 300 changed lines and on each release as a structural diff. A structure finding blocks a staging merge. `interrogate` stays high-risk-only (auth, money, data deletion) or when I ask.

**What the agent does alone, and what waits for my yes:**

| 🤖 Does it alone | 🙋 Waits for my yes |
|---|---|
| Read, edit, run, test, review, fix | A plan with more than one phase, before the build |
| Commit, push and open a PR on a work branch | A new or changed data shape (type, table, schema) or system flow |
| | The blueprint of a build over about 10 files, or one that adds a lifecycle: states, the one owner file for each, and the modules |
| Delete or refactor code it touches | A merge, a deploy, a release or a migration |
| | Money, secrets, and messages to people |

The full rules are in [`policy/AGENTS.md`](policy/AGENTS.md).

**How a lesson becomes a rule.** When the same mistake costs real time twice (or once, for security, data loss or something that cannot be undone), it goes into the strongest place that can hold it:

1. Code that makes the mistake impossible, such as a type.
2. A gate: a lint rule or a test that fails the push.
3. A skill or `AGENTS.md` line, for judgment no tool can check.
4. Review, as the last resort.

## Guardrails

Hooks block an action and tell the agent why and what to do instead. They do not ask.

| 🚫 Blocked | Why |
|---|---|
| Push to `main`, `master`, `staging`, `sandbox`; force push; `--no-verify`; auto-merge; API merges | Protected branches change only through a PR. On kolin-HJ repos, a plain `gh pr merge` into any known base is allowed. On HydroJug repos, a merge into a non-production base is allowed; a merge into `main` or `master` needs me. A merge into a protected branch on any other repo needs me. A non-force push to main on kolin-HJ/hj-brain is also allowed. An agent may create a missing protected branch with `gh api repos/<owner>/<repo>/git/refs -f ref=refs/heads/staging -f sha=<sha>`; GitHub rejects it if the branch exists. Moving or deleting one through the API is blocked |
| Reading a `.env` file | Secrets stay out of the agent's context. `.env.example` stays readable |
| Starting a database in Docker | Agents use the native Supabase CLI instead (see `local-supabase`) |
| Marking a PR ready with no `## Verification`, or with a reward hack such as a skipped test | The PR goes back to draft, so a PR with no proof does not reach me |

Other hooks help instead of block: they lint the JS and TS lines the agent just changed, keep the branch and changed files through context compaction, keep the Mac awake during long turns, and share heavy jobs across 3 slots so parallel agents do not overload the machine.

**What is not blocked.** GitHub branch protection is still the real lock for `main`. The PR check also catches *missing* proof, not *false* proof, so read the diff on anything that matters.

## Skills

A skill starts in one of three ways:

- 💬 **On match:** the agent loads it when the request matches its description.
- ⌨️ **You only:** only you can start it, with its phrase or slash command.
- 📜 **By policy:** the policy sends matching work to it.

**My skills** (in `skills/`)

| Skill | Starts | What it does |
|---|---|---|
| `blood-fit` | 📜 | Prefer Blood for new standalone tools, prototypes and benchmarks. Keep existing stacks and require measured wins for replacements. [Install Blood](https://blood-lang.org/) separately. |
| `pstack-local` | 💬 | Maps pstack Cursor tool names to Claude Code, Codex, Cursor, Grok Bot and Antigravity |
| `blood-browser` | 💬 | Reads public pages, extracts data and takes quick screenshots. `upstream` installs the CLI. Use Chrome for sign-ins and visual checks. |
| `ui-bar` | 💬 | Kolin's UI and UX quality bar: calm screens, kept place, settled states, 390/1440 px proof, and four on-demand references for flows, operational screens, states and review |
| `repo-standard` | ⌨️ | My 7-pillar deterministic-engineering bar and repo audit (Codebase Shape, Static Analysis, Testing, Formal Methods, Runtime, Feedback Loop, Agent Judgment): audit → acceptance criteria → phased implementation |
| `full-send` | ⌨️ "full send" | Takes a task all the way to a green, proven PR that is ready to merge, then stops. It never merges |
| `local-supabase` | 💬 "start a local database" | Runs a local Supabase or Postgres for each checkout, never in Docker |
| `blender` | 💬 "render this product" | Models, renders and converts 3D with Blender: headless by default, or in the open window through the official Blender MCP server |
| `user-notes` | ⌨️ "release notes for PR 42" | Asks which format I want (text, graphic or video), then writes short release notes for users |
| `explainer` | ⌨️ "explain this PR visually" | Builds a one-page HTML explainer, only when asked |
| `council` | ⌨️ "council" | Gets a review from four model families at once (Claude, GPT, Muse and Grok), with one re-review after fixes. Adapted from [tstack](https://github.com/t3dotgg/tstack) (MIT) |
| `structure-review` | ⌨️ / 📜 | Read-only structure review of a blueprint, first slice, diff or folder. The [structure route](docs/workflows.md#structure) sends blueprints and risky diffs here |
| `hydrojug-untangle` | ⌨️ `/hydrojug-untangle` | Untangles only the files I name or the current diff, never the whole repo. Inspired by [caldoai `untangle-codebase`](https://github.com/caldoai/skills/blob/main/skills/untangle-codebase/SKILL.md) (MIT) |
| `hj-brain` | 💬 | Queries HydroJug architecture, contracts and business rules through the `hj-brain` CLI |
| `leverage-engineer` | 💬 | Operating mode for substantive work: aim at the outcome and its binding constraint, pull the highest lever, use context before asking, execute and self-check, turn repeats into tested systems, and label known vs inferred |

**The method** is the global policy. pstack stays vendored. `apply` auto-starts only `architect`, `how`, `statechart` and `thermo-nuclear-code-quality-review`. Other pstack and cursor-team-kit skills stay in `~/.agents/vendor/cursor-plugins/` and are read by path.

**Subagents** (in `agents/`). The main agent starts these. You do not call them.

| Agent | Claude model (Codex inherits its model) | Used for |
|---|---|---|
| `poteto-agent` | Sonnet | Building a large, independent piece of code in parallel with other work |
| `senior-reviewer` | Opus | Diff review on a PR over about 300 changed lines and on each release as a structural diff; also one design or judgment call |

<details>
<summary><b>Third-party skills that <code>install</code> adds</b></summary>

Git pins live in `upstream/vendor.json` and CLIs in `upstream/tools.json`. The `skills` CLI (`npx skills`) is not pinned and floats to latest. The skill packs it installs are pinned to a release tag in `upstream/skills.json` and `upstream/profiles.json`. `kolin-skills upstream` installs them. They are never copied into this repo.

| Source | Skills | When they start |
|---|---|---|
| [pstack](https://github.com/cursor/plugins) | Auto: `architect`, `how`, `statechart`. The rest stay in the vendor tree and are read by path | Auto skills start on match. Others: `~/.agents/vendor/cursor-plugins/pstack/skills/<name>/SKILL.md` |
| cursor-team-kit | Auto: `thermo-nuclear-code-quality-review`. `deslop`, `control-ui` and `control-cli` stay in the vendor tree | Auto skills start on match. Others are read by path |
| Discovery profile (`kolin-skills upstream --profile discovery`) | `find-skills` | Optional |
| `npx skills` | `agent-browser` | ⌨️ To drive or check a web app. `upstream` also installs its CLI |
| `npx skills` | `agent-desktop` | ⌨️ To drive or check a native desktop app. `upstream` also installs its CLI. On macOS, grant Accessibility once with `agent-desktop permissions --guide` |
| `npx skills` | `blood` | 💬 Write, test and ship Blood code (`anomalyco/blood`) |
| media profile (`kolin-skills upstream --profile media`) | `stageshow`, `hyperframes`, `hyperframes-cli`, `hyperframes-registry`, `media-use`, `slideshow`, `reverse-any-video`, `style-sampling` | Optional. Default `upstream` does not install them |

</details>

## What each tool gets

Claude Code gets everything. The other tools get what they can support.

| | Claude Code | Codex | Cursor | Grok Bot | Antigravity |
|---|---|---|---|---|---|
| Policy | ✅ | ✅ | ✅ as an always-on rule | ✅ | ✅ |
| Own skills | ✅ | ✅ | ✅ | ✅ | ✅ via `skills.json` |
| Subagents | ✅ | ✅ (written as `.toml`) | — | — | — |
| `.env` guard | ✅ | ✅ shell commands only | — | — | ✅ |
| Forbidden git guard | ✅ | ✅ | — | — | ✅ |
| PR proof check | ✅ | ✅ | — | — | — |
| Bash guard (green merge checks, no Docker DB) | ✅ | ✅ | — | — | — |
| Lint on changed lines | ✅ | ✅ | ✅ | — | — |
| Other hooks, status line | ✅ | — | — | — | — |
| Updates itself at session start | ✅ | ✅ | — | — | ✅ |

**Staying up to date.** Claude Code, Codex and Antigravity run `kolin-skills pull` when a session starts. It fast-forwards the clone to `origin/main` and re-links home. Cursor and Grok Bot have no session-start hook, so they keep whatever the last `apply` linked. To update any machine by hand, follow [`docs/stay-on-main.md`](docs/stay-on-main.md). When an update moves a third-party pin, run `kolin-skills upstream`.

`pull` skips a clone that has local edits or is not on `main`, and prints `kolin-skills: stale setup` so you know.

## Change this repo

Work in a git worktree, not the main clone. The main clone is live for every session on the machine, so switching its branch changes every agent at once.

| To add | Put it in | Then |
|---|---|---|
| A skill | `skills/<name>/SKILL.md`, plus a row in this README | Run `kolin-skills apply`, or start a new session |
| A subagent | `agents/<name>.md` | Run `apply`. It links the agent for Claude and writes the Codex `.toml` copy |
| A hook | `hooks/<name>.py`, plus an entry in `claude/settings.json` or `codex/hooks.json` | Add a test to `tests/test_hooks.py` if the hook can block work or lose data |
| A third-party skill | `upstream/skills.json` | Run `kolin-skills upstream`. Media skills: `--profile media` |
| A skill another tool wrote into home | Nowhere by hand | Run `kolin-skills import <path>` to move it here |

Rules that keep it working on every machine:

- Never write a skill, agent or rule straight into a home folder. `check` fails on it.
- Use `{{HOME}}` and `{{REPO}}` in hook commands. Never commit a real home path.
- No secrets in this repo: no tokens, `auth.json`, MCP credentials or `.env` values.
- Nothing project-specific. Project rules go in that project's `AGENTS.md`.

**The gate** is `kolin-skills check`. It runs before each push and in Linux CI. Before each commit, a quick version checks that no file is over 1,000 lines. Every failure prints its fix. Agent-facing rules for this repo are in [`AGENTS.md`](AGENTS.md).

## Reference

<details>
<summary><b>Where each file goes in home</b></summary>

| In this repo | Linked or written to |
|---|---|
| `policy/AGENTS.md` | `~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md`, `~/.grok/AGENTS.md`, `~/.gemini/config/AGENTS.md` (plus each T3 Code Antigravity provider's `config/AGENTS.md`) |
| `policy/compact-instructions.md` | `~/.codex/compact-instructions.md` (what a compaction summary keeps) |
| `cursor/agent-policy.mdc` | `~/.cursor/rules/agent-policy.mdc` (an always-on rule that points at the policy) |
| `skills/*` | `~/.agents/skills`, `~/.claude/skills`, `~/.cursor/skills` |
| `antigravity/skills.json` | Merged into `~/.gemini/config/skills.json` (plus each T3 Code Antigravity provider's `config/skills.json`) so Antigravity loads `~/.agents/skills` |
| `agents/*` | `~/.claude/agents`, plus a `.toml` copy in `~/.codex/agents` |
| `claude/settings.json` | Merged into `~/.claude/settings.json`. Only the keys in this file are managed |
| `codex/hooks.json`, `cursor/hooks.json`, `antigravity/hooks.json` | Merged into each tool's `hooks.json` (including each T3 Code Antigravity provider's `config/hooks.json`) |
| `codex/rules/agent-tools.rules` | `~/.codex/rules/` (runs `agent-browser-guard` outside the sandbox, asks before each `agent-desktop` call) |
| `claude/statusline.sh` | `~/.claude/` (status line) |
| `bin/*` CLIs | `~/.local/bin` |

`apply` is safe to run again and again. If it replaces a real file, it saves the old one in `~/.kolin-skills/backup/`. Edits to existing files are live at once. A new, renamed or deleted skill or agent needs `apply`. In this clone, git hooks run `apply` after `pull`, `checkout` and `rebase`.

An existing `~/.codex_personal` gets the same policy, agent definitions, rules and hook templates as `~/.codex`. Each home keeps its own unrelated hooks. Check hook trust in each client after changes. The installer leaves credentials, Codex `config.toml`, Cursor `mcp.json`, and Claude `permissions` and `autoMode` alone.

</details>

<details>
<summary><b>Commands</b></summary>

| Command | What it does |
|---|---|
| `kolin-skills install` | First run on a machine: `upstream`, then `apply`, then `check` |
| `kolin-skills apply` | Links the repo into home. `--check` only reports drift. `--adopt` moves home to this checkout. `--if-wired` runs only when home already points here |
| `kolin-skills pull` | Fast-forwards to `origin/main` when it safely can, then applies. Runs at Claude Code and Codex session start |
| `kolin-skills upstream` | Installs git pins and CLIs at their pins. The `skills` CLI (`npx skills`) is not pinned and floats to latest. The skill packs it installs are pinned to a release tag in `upstream/skills.json` and `upstream/profiles.json`. `--bump` moves the git pins. `--profile media` adds the hyperframes skills. Edit `upstream/tools.json` to move a CLI |
| `kolin-skills import <path>` | Moves a skill or agent made in home into this repo |
| `kolin-skills stacks` | Lists running local Supabase stacks and `verify launch` servers (a `.verify/state.json` in a T3 or Codex worktree). `--stop` stops the idle ones (a Supabase owner gets SIGTERM; a verify server gets the repo's own `pnpm -s verify cleanup`, which also stops its Chrome), and each Claude session start runs it with `--idle-hours 2` |
| `kolin-skills check` | The gate: drift, stray files, pins, spend caps, file length, tools, tests and comments. `--quick` checks only home, in seconds. `--files` checks only file length. In a worktree it skips home drift. In CI it skips home and vendored skills |
| `kolin-skills check-drift <path>` | Fails when another repo's copy of pstack or `senior-reviewer` differs from this repo, or its policy keeps stale every-PR reviewer or `interrogate` mandates. See [`docs/consumer-drift.md`](docs/consumer-drift.md) |
| `kolin-skills verify discover` | [Find repository checks, replay acceptance cases and verify installed behavior](docs/workflows.md#project-verification) |
| `kolin-skills audit [path]` | Deterministically measures 30-day outcomes (`fix`/`revert` share, 7-day same-file follow-up fixes) and the 7 engineering pillars on any repo (`--days N`, `--json`) |
| `pr-body <base> --feature NAME=PATHS` | Prints a one-screen PR body skeleton: a line per feature with its size, Check these and Verification |
| `diff-audit <base>` | Flags reward hacks and slop in a diff: skipped tests, edited assertions, comments, new dependencies, growth in `AGENTS.md` |
| `feature-budget` | Counts each feature's files and lines against the plan's budget. A feature is a `features/<name>/` folder or a plan entry with `paths`. Report only, except `--base <ref>`, which fails when a feature over twice its budget grew since that ref |
| `context-audit --scorecard runs.csv` | Compare verified outcomes by task and model profile, including failed spend, review yield and recurring corrections. |
| `context-audit` | Claude usage by session with `--sessions` or `--window START END`. For Codex use `--codex START END` with inclusive UTC response dates. Add `--thread ID` to isolate one Codex session and its recorded descendants. Both Codex homes and archives count once per response ID. Shows role, model, effort, cached input, reasoning output and recorded nonzero command exits. Logs without response records give no token totals. No prompts, command text or dollar estimates are printed by this mode. |
| `disk-cleanup` | Dry run by default. Reports, and with `--apply` removes, merged git worktrees (`git worktree remove`, never forced), unmerged ones idle over 7 days (the branch stays), orphaned local Supabase stacks, `.next` build caches in worktrees idle over 24 hours, and npm, pnpm, turbo and Docker caches. `--only <step>` runs one step, `--worktree-owner t3|codex|claude` limits which agent worktrees it may remove, and `--once-a-day` skips a run when one finished in the last 24 hours. SessionStart runs it once a day in the background (see `claude/settings.json`); it removes only Claude subagent worktrees and leaves T3 and Codex worktrees to those apps, which know when a thread is closed. `--scan DIR` adds repos, `--json` prints rows. Writes `~/.kolin-skills/disk-cleanup.json` |
| `pglite-replay [root]` | Replays `supabase/migrations`, then `supabase/tests`, into an in-memory PGlite database |
| `wait-ready --port\|--url\|--file\|--pid-exit` | Waits for readiness. For one isolated foreground server use [managed verification](docs/workflows.md#managed-verification) |
| `gate-run [--] <cmd>` | Runs a gate/test command, preserves the exit code and caps displayed diagnostics at 8,000 characters. Summaries link to the full private `/tmp/gate-*.log` |
| `hj-brain` | Resolves the hj-brain clone, fast-forwards a stale copy, warns when it cannot, and runs `bin/brain` |
| `agent-browser-guard <args>` | Runs `agent-browser` for Codex outside its sandbox, with a fixed list of safe commands |

</details>

<details>
<summary><b>Hooks</b></summary>

| Hook | Tools | What it does |
|---|---|---|
| `gate/git_guard.py hook` | Claude Code, Codex, Antigravity | Blocks pushes to protected branches, PR merges (shell and T3 MCP `pull_request_merge`) into HydroJug `main`/`master` and into protected bases on other orgs (kolin-HJ may merge any known base; HydroJug may merge non-production bases; a non-force push to main on kolin-HJ/hj-brain is allowed), force push, `--no-verify`, auto-merge, and edits to hook files |
| `block-env-reads.py` | Claude Code, Codex, Antigravity | Blocks `.env` reads. `.env.example` stays readable |
| `bash-guard.py` | Claude Code, Codex | Blocks Docker databases and polling loops (pointing to `wait-ready`), blocks `gh pr merge` and T3 MCP `pull_request_merge` until checks are green (kolin-HJ/hj-atlas may merge with none configured), keeps gate output unfiltered and summarizes standalone gate runs via `gate-run`, warns after 3 consecutive identical Bash failures, and queues heavy jobs into 3 shared slots |
| `heavy-slot.py` | Claude Code, Codex (through `bash-guard`) | Gives each heavy job a slot and keeps the Mac awake while it runs |
| `pr-proof.py` | Claude Code, Codex | Checks shell and T3 PRs against the local head. The shared CI validator requires a result or a reason for skipping. Explicit final failures block readiness. For JSX, TSX or stylesheets, label screenshots `390 px:` and `1440 px:` in Visual proof or explain the omission in Verification. Committed PNG headers are checked at the PR head. Open GitHub attachments to verify them manually. Missing proof, over 800 non-test lines without `Allowed large-pr:`, or a blocked diff sends the PR to draft. Drafts and releases are skipped. |
| `lint-changed-lines.py` | Claude Code, Codex, Cursor | Lints the JS and TS lines the agent just changed on `Edit`/`Write` (prefers `oxlint` when configured; falls back to `eslint`) |
| `compact-context.py` | Claude Code, Codex | Keeps the branch and changed files through context compaction |
| `agent-default-model.py` | Claude Code | Blocks `Plan` (starts without policy), redirects `Interrogate` off `general-purpose` to read-only `senior-reviewer`, floors `senior-reviewer` at Opus, runs unpinned `Explore` on Sonnet, runs `poteto-agent`, `verifier`, `*-implementer`, `*-builder`, `*-verifier`, and T3 `delegate_task` builders (`implementation`, `research`, `test`) on Sonnet unless the brief has a `Model reason:` line, and warns at 4 review spawns (native or delegated) since my last message and blocks at 8 |
| `subagent-turn-guard.py` | Claude Code | Warns subagents at turns 55 and 65 of 80 to stop starting new files, finish checks, and write their report before `maxTurns` cuts them off |
| `preview-budget.py` | Claude Code | Warns at every 15th `preview_*` call in one thread to hand the UI drive to the repo's `verifier` |
| `keep-awake.py` | Claude Code | Keeps the Mac awake during each prompt (`UserPromptSubmit`) |

</details>

<details>
<summary><b>Maintaining the setup</b></summary>

- [`docs/stay-on-main.md`](docs/stay-on-main.md): put any machine on current `main` and verify it.
- [`docs/maintain.md`](docs/maintain.md): the weekly drift check across consumer repos, and how a change lands.
- [`docs/consumer-drift.md`](docs/consumer-drift.md): what `check-drift` compares, and the open hj-supply-chain follow-up.
- [`docs/workflows.md`](docs/workflows.md): one-page shape, grill, brief, PR and release templates.
- [`docs/consumer-gates.md`](docs/consumer-gates.md): shared gates a product repo can copy. Not wired from here.

</details>

## Credits

The method is [pstack](https://github.com/cursor/plugins) by Lauren Tan, with skills from Cursor's cursor-team-kit. Both are pinned in `upstream/vendor.json` and installed, never copied. The babysit and review-scope rules in `full-send`, and the `council` skill, adapt Theo Browne's [tstack](https://github.com/t3dotgg/tstack).
