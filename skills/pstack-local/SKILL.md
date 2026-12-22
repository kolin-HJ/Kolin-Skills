---
name: pstack-local
description: Map Cursor tools and route coding handoffs. Use for investigation, approval, continue, status, full send or merge and apply.
---

# Local pstack

Read only the relevant skill under `~/.agents/vendor/cursor-plugins/{pstack,cursor-team-kit}/skills/<name>/SKILL.md`. Use `how` for walkthroughs and `structure-review` per [its route](../../docs/workflows.md#structure).

| pstack | Here |
|---|---|
| Task | Claude Agent, Codex spawn_agent, Antigravity invoke_subagent |
| Independent build | poteto-agent |
| Independent review | senior-reviewer with fresh context |
| AskQuestion / todolist | Harness question / task list |
| UI proof | Repo verify tool, then supported browser or desktop tools |
| Origin | T3 pull_request_* and watch_pull_request when present, otherwise gh |
| Skill output | Repo .agents/skills/<name>/SKILL.md |

For handoffs use [workflow routing](../../docs/workflows.md#resume-or-start). Resume the first unfinished authorized step. Refresh only changed inputs.
