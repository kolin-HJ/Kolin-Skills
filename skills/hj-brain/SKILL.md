---
name: hj-brain
description: Query HydroJug architecture, contracts, schemas and business rules via hj-brain. Use before editing HydroJug schemas, sync contracts, BigQuery tables or business logic, and when working on HydroJug apps, fields or rules.
---

# hj-brain

Start narrow:

```
hj-brain rules-for <entity.field|entity|app|contract>   # short names work: plm, placeholder
hj-brain search "<terms>" -k 6
hj-brain impact <id> --summary --limit 8
hj-brain get <id> --body                                 # only the notes that fit
```

Flags: `--json`, `--type rule|decision|contract`, `--ns work|personal|all` (search and rules-for default to `work`), `--as-of YYYY-MM-DD`.

**Read the answer.** "Closest notes" is not an answer: open the one that fits. "Nothing recorded" is not proof that no rule exists: check the code and say the brain had no rule. A `!` line means a proposal would change the rule or its code changed after approval, so verify against `staging` before you rely on it. Never hide stderr: it says when the copy is out of date.

**When code and a rule disagree**, or Kolin decides something new, surface it and propose the change. Do not guess.

```
hj-brain propose <file.md> [--dry-run]    # full frontmatter: type, title, description, scope, owner, links, sources
hj-brain approve <id> --by human:kolin    # only after Kolin says yes to that rule
hj-brain confirm <id> --by human:kolin    # only after Kolin says the flagged rule still holds
```

- `target: <existing id>` changes that rule. A link `{ rel: supersedes, to: <id> }` retires an old one on approval.
- Add `{ rel: enforced_by, to: <repo node>, path: "<file>" }` so later code changes flag the rule.
- These commands publish to GitHub by themselves. If the output says "saved on this machine only", tell Kolin.
- Only Kolin approves. Proposals and approvals are the only writes to Layer 2 (rules, contracts, decisions, definitions).

**Health.** `hj-brain doctor --strict` fails on `BROKEN`. `REVIEW` lines are for Kolin. `hj-brain gaps` lists questions the brain could not answer; propose a rule for one you can prove. `hj-brain conflicts --summary` lists live contradictions. `hj-brain ui` opens the review page.

**Layer 1** (repos, routes, schemas, drift) refreshes in the central daily sync at 7:30 AM MT. Do not run it from other machines unasked.

Never put secrets or PII in any namespace. `personal/` stays isolated from `work/`.
