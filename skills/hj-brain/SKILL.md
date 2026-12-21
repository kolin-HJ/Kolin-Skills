---
name: hj-brain
description: Query HydroJug architecture, contracts, schemas and business rules via hj-brain. Use before editing HydroJug schemas, sync contracts, BigQuery tables or business logic, and when working on HydroJug apps, fields or rules.
---

# hj-brain

Start narrow (<50 ms, <300 tokens):

```
hj-brain rules-for <entity.field|entity|app|contract>
hj-brain search "<terms>" -k 6
hj-brain impact <id> --summary --limit 8
hj-brain conflicts --summary --limit 5
```

Optional `--type rule|decision|contract` on search. Call `hj-brain get <id> --body` only for specific hits. Flags: `--json`, `--ns work|personal|all` (default `work` on search/rules-for), `--as-of YYYY-MM-DD`.

**Health & drift (Phase 3)**
```
hj-brain doctor [--json]                                   # validate + index + latency + drift; exit 1 if not ok
hj-brain drift status [--json]                             # per-source checkedAt, active count, stale
hj-brain drift check --source <supply-chain|plm|bigquery> --input <snapshot.json> [--apply] [--propose]
hj-brain ui [--port 4180] [--no-open]                      # 127.0.0.1 browser: nodes, drift, conflicts, proposal review
```

`--apply` updates `_sources/live-drift.json` and Layer 1 observed metadata; `--propose` writes `status: proposed` candidates under `proposals/`. The UI's Approve button is Kolin's only.

**Layer 1** (repos, routes, schemas, SHAs): `hj-brain sync && hj-brain validate && hj-brain doctor`, then `npm test` in the clone (`$HJ_BRAIN_DIR`, else `/workspace/brain`, else `~/hj-brain`). Commit and non-force push to `kolin-HJ/hj-brain` `main`. Central daily sync is 7:30 AM MT; do not background-push from other machines unasked.

**Layer 2** (rules, contracts, decisions, definitions): enter as `status: proposed` with `hj-brain propose <file.md>`. Only Kolin approves: `hj-brain approve <id> --by human:kolin`.

**Namespaces:** `work/hydrojug/`, `work/other/`, `personal/` (health, finance, vehicles, projects, notes). `personal/` is isolated from `work/` unless a node lists `cross_namespace`. Never put secrets or PII in any namespace; `validate` rejects them.

When code and a rule disagree, verify against `staging` and surface the conflict. Do not guess. Record drift or a new business rule with `hj-brain propose`; never verify Layer 2 yourself.
