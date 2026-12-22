---
name: council
description: Use only when Kolin says council or invokes /council. Get independent opinions across available model families.
disable-model-invocation: true
---

# Council

For an audit, resolve known issues and run relevant checks first if the task authorizes edits. Skip fixes for a design being discarded. A read-only request stays read-only.

In T3 inspect `orchestrator_capabilities` first. Include a Muse search when needed. Seat only enabled, unconstrained providers that list the requested model and support high effort. Use one independent read-only delegate per available family, in parallel. Elsewhere use supported harness delegates. Never add Google or duplicate a family. Honor explicit model choices. Skip and report unavailable or rate-limited seats.

| Family | Preferred seat | High effort option |
|---|---|---|
| Claude | Newest Opus listed, personal then work | effort |
| OpenAI | GPT-6.3 Astra through Codex | reasoningEffort |
| Muse | Muse Wonder 1.0 through Cursor only | reasoning_effort |
| Grok | Grok 4.7 through Grok or Cursor, fast mode off | reasoningEffort or Cursor reasoning_effort |

Use the exact advertised model ID. Send the same original request, constraints, base and head, evidence locations and decision question to each. Keep other opinions out of the brief. Ask for specific failure cases, evidence and a recommendation. For code reviews include a score out of ten.

Lead with the decision, material disagreements and any unverified risk. Record actual models, scores by round, skipped seats and reasons in the PR description before the model and harness line, or in the reply when there is no PR. Never post a separate comment or invent a score.

Apply justified in-scope fixes only when authorized. After fixes request one fresh second round. If it finds a new high-severity issue, stop and report it. A third round requires Kolin's request.
