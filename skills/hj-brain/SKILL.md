---
name: hj-brain
description: Query HydroJug architecture, contracts, schemas and business rules via hj-brain. Use when working on HydroJug apps, fields, contracts, schemas or rules.
---

# hj-brain

Start narrow (<50 ms, <300 tokens):

```
hj-brain rules-for <entity.field|entity|app|contract>
hj-brain search "<terms>" -k 6
hj-brain impact <id> --summary --limit 8
hj-brain conflicts --summary --limit 5
```

Optional `--type rule|decision|contract` on search. Call `hj-brain get <id> --body` only for specific hits. Flags: `--json`, `--ns work|personal|all`, `--as-of YYYY-MM-DD`.

**Layer 1** (repos, routes, schemas, SHAs): `hj-brain sync && hj-brain validate`, then `npm test` in the clone (`$HJ_BRAIN_DIR`, else `/workspace/brain`, else `~/hj-brain`). Commit and non-force push to `kolin-HJ/hj-brain` `main`. Central daily sync is 7:30 AM MT; do not background-push from other machines unasked.

**Layer 2** (rules, contracts, decisions, definitions): enter as `status: proposed` with `hj-brain propose <file.md>`. Only Kolin approves: `hj-brain approve <id> --by human:kolin`.

When code and a rule disagree, verify against `staging` and surface the conflict. Do not guess.
