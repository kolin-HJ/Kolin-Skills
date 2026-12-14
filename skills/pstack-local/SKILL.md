---
name: pstack-local
description: Adapt pstack tools to the current harness. Use when a pstack skill names a Cursor tool.
---

# Local pstack

Read only the relevant skill under `~/.agents/vendor/cursor-plugins/{pstack,cursor-team-kit}/skills/<name>/SKILL.md`. Use `how` for walkthroughs and `structure-review` for blueprints and first slices.

| pstack | Here |
|---|---|
| Task | Claude Agent, Codex spawn_agent, Antigravity invoke_subagent |
| Independent build | poteto-agent |
| Independent review | senior-reviewer with fresh context |
| AskQuestion / todolist | Harness question / task list |
| UI proof | Repo verify tool, then supported browser or desktop tools |
| Origin | T3 pull_request_* and watch_pull_request when present, otherwise gh |
| Skill output | Repo .agents/skills/<name>/SKILL.md |

Resume the first unfinished authorized step. For investigate, approval, status, full send or merge and apply, follow [workflow routing](../../docs/workflows.md#resume-or-start). Refresh only changed inputs.
