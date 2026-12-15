import ast
import collections
import dataclasses
import json
import os
import pathlib
import re
import subprocess
import sys

from kolin_skills.check import consumer_drift_problems
from kolin_skills.helpers import MAX_FILE_LINES, line_count

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".next", "coverage"}
SOURCE_SUFFIXES = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".py", ".go", ".rs", ".sh"}
TS_JS_SUFFIXES = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"}
TEST_PATH = re.compile(r"(^|/)(tests?|__tests__|e2e)/|\.(test|spec)\.[a-z]+$|_test\.(py|go)$", re.I)
FIX_SUBJECT = re.compile(r"^(fix|revert)(?:\(([^)]+)\))?(?:!)?(?::|\s)", re.I)
ANY_TYPE = re.compile(r"(?::\s*a" + r"ny\b|\bas\s+a" + r"ny\b|<a" + r"ny>)")
TS_SUPPRESS_UNREASONED = re.compile(r"@ts-(?:ignore|expect-error)(?!.*-- \S)")
LINT_DISABLE_UNREASONED = re.compile(r"(?:eslint|oxlint)-disable(?!.*-- \S)")
WORKFLOW_USES = re.compile(r"^\s*-?\s*uses:\s*([^\s#]+)", re.M)
PINNED_ACTION = re.compile(r"@[0-9a-f]{40}$")
SKIPPED_TEST = re.compile(r"\.(?:skip)\s*\(|\b(?:xit|xdescribe)\s*\(|@unittest\.skip|pytest\.mark\.skip")
SLEEP_CALL = re.compile(r"\b(?:time\.sleep|setTimeout|waitForTimeout)\s*\(")
INVARIANT_CALL = re.compile(r"\b(?:invariant|assertNever|InvariantError)\b")
STATE_TRANSITION = re.compile(r"\bfunction\s+transition\s*\(|\bdef\s+transition\s*\(")
AGENTS_WORD_LIMIT = 1500
LONG_FILE_SOFT_LIMIT = 400
FOLLOWUP_SECONDS = 7 * 86400
LAYER_DIRS = {"controllers", "services", "models", "repositories", "utils"}
PY_TOOLS = (
    "django", "flask", "fastapi", "ruff", "pyright", "mypy", "pytest", "hypothesis", "mutmut",
    "vulture", "import-linter", "tach", "opentelemetry", "sentry", "structlog", "z3",
)
PILLAR_LABELS = (
    ("1_codebase_shape", "1. Codebase Shape"),
    ("2_static_analysis", "2. Static Analysis"),
    ("3_testing", "3. Testing"),
    ("4_formal_methods", "4. Formal Methods"),
    ("5_runtime", "5. Runtime"),
    ("6_feedback_loop", "6. Feedback Loop"),
    ("7_agent_judgment", "7. Agent Judgment"),
)


@dataclasses.dataclass(frozen=True)
class SourceFile:
    path: pathlib.Path
    rel: str
    lines: int
    text: str
    is_test: bool
    is_template: bool
    suffix: str


@dataclasses.dataclass(frozen=True)
class RepoSnapshot:
    root: pathlib.Path
    rel_files: tuple
    non_template_rels: tuple
    sources: tuple
    deps: frozenset
    scripts: dict
    has_engines: bool

    @property
    def cli_tools(self):
        return [src.rel for src in self.sources if not src.path.suffix and src.rel.startswith("bin/")]


def tracked_files(root):
    if (root / ".git").exists():
        listed = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], capture_output=True)
        if listed.returncode == 0:
            return sorted(
                root / os.fsdecode(raw)
                for raw in listed.stdout.split(b"\0")
                if raw and (root / os.fsdecode(raw)).is_file()
            )
    found = []
    for current, dirs, names in os.walk(root):
        dirs[:] = sorted(name for name in dirs if name not in SKIP_DIRS)
        base = pathlib.Path(current)
        for name in sorted(names):
            path = base / name
            if path.is_file():
                found.append(path)
    return found


def safe_text(path):
    raw = path.read_bytes()
    if b"\0" in raw:
        return ""
    return raw.decode("utf-8", errors="replace")


def parse_json_object(path):
    try:
        parsed = json.loads(safe_text(path) or "{}")
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def source_suffix(path):
    if path.suffix or path.is_symlink():
        return path.suffix
    with path.open("rb") as stream:
        first = stream.readline(256)
    match = re.match(rb"^#!\s*(?:\S*/)?(?:env\s+(?:-S\s+)?)?(python(?:3(?:\.\d+)?)?|node|bash|sh)(?:\s|$)", first)
    if not match:
        return ""
    return {b"node": ".js", b"bash": ".sh", b"sh": ".sh"}.get(match[1], ".py")


def build_snapshot(root):
    files = tracked_files(root)
    rel_files = tuple(path.relative_to(root).as_posix() for path in files)
    non_template_rels = tuple(rel for rel in rel_files if not rel.startswith("templates/"))
    sources = []
    for path, rel in zip(files, rel_files):
        suffix = source_suffix(path)
        if suffix in SOURCE_SUFFIXES:
            sources.append(SourceFile(
                path=path, suffix=suffix,
                rel=rel,
                lines=line_count(path),
                text=safe_text(path),
                is_test=bool(TEST_PATH.search(rel)),
                is_template=rel.startswith("templates/"),
            ))
    deps = set()
    scripts = {}
    has_engines = False
    for rel in non_template_rels:
        if rel == "package.json" or rel.endswith("/package.json"):
            parsed = parse_json_object(root / rel)
            for key in ("dependencies", "devDependencies", "peerDependencies"):
                section = parsed.get(key)
                if isinstance(section, dict):
                    deps.update(section.keys())
            if rel == "package.json" and isinstance(parsed.get("scripts"), dict):
                scripts = parsed["scripts"]
            if isinstance(parsed.get("engines"), dict) and parsed["engines"]:
                has_engines = True
        elif pathlib.PurePosixPath(rel).name in {"pyproject.toml", "requirements.txt"}:
            text = safe_text(root / rel).lower()
            for tool in PY_TOOLS:
                if tool in text:
                    deps.add(tool)
    return RepoSnapshot(
        root=root,
        rel_files=rel_files,
        non_template_rels=non_template_rels,
        sources=tuple(sources),
        deps=frozenset(deps),
        scripts=scripts,
        has_engines=has_engines,
    )


def measure_outcomes(root, days):
    empty = {
        "total_commits": 0,
        "fix_commits": 0,
        "fix_share": 0.0,
        "top_scopes": [],
        "fix_paths": [],
        "non_fix_commits": 0,
        "same_file_followup_7d": 0,
        "followup_rate": 0.0,
    }
    if not (root / ".git").exists():
        return empty
    result = subprocess.run(
        ["git", "-C", str(root), "log", "--no-merges", f"--since={days} days ago", "--format=\x1e%ct\x1f%s", "--name-only"],
        text=True,
        errors="replace",
        capture_output=True,
    )
    if result.returncode != 0 or not result.stdout.strip():
        return empty
    commits = []
    for chunk in result.stdout.split("\x1e"):
        chunk = chunk.strip()
        if not chunk:
            continue
        lines = chunk.splitlines()
        stamp_text, _, subject = lines[0].partition("\x1f")
        if not stamp_text.isdigit():
            continue
        touched = {line.strip() for line in lines[1:] if line.strip()}
        match = FIX_SUBJECT.match(subject)
        commits.append({
            "ts": int(stamp_text),
            "is_fix": bool(match),
            "scope": match.group(2).lower() if match and match.group(2) else None,
            "files": touched,
        })
    if not commits:
        return empty
    fixes = [commit for commit in commits if commit["is_fix"]]
    non_fixes = [commit for commit in commits if not commit["is_fix"]]
    scopes = collections.Counter(commit["scope"] for commit in fixes if commit["scope"])
    paths = collections.Counter(path for fix in fixes for path in sorted(fix["files"]))
    followups = sum(
        1 for commit in non_fixes
        if any(0 < fix["ts"] - commit["ts"] <= FOLLOWUP_SECONDS and (commit["files"] & fix["files"]) for fix in fixes)
    )
    return {
        "total_commits": len(commits),
        "fix_commits": len(fixes),
        "fix_share": round(len(fixes) / len(commits), 3),
        "fix_paths": paths.most_common(5),
        "top_scopes": [[scope, count] for scope, count in scopes.most_common(5)],
        "non_fix_commits": len(non_fixes),
        "same_file_followup_7d": followups,
        "followup_rate": round(followups / len(non_fixes), 3) if non_fixes else 0.0,
    }


def pillar_status(gaps, positive_signals):
    if not gaps:
        return "met"
    return "partial" if positive_signals > 0 else "missing"


def audit_shape(snap):
    over_400 = [f"{src.rel}:{src.lines}" for src in snap.sources if LONG_FILE_SOFT_LIMIT < src.lines <= MAX_FILE_LINES]
    over_1000 = [f"{src.rel}:{src.lines}" for src in snap.sources if src.lines > MAX_FILE_LINES]
    has_state_machine = any(not src.is_template and STATE_TRANSITION.search(src.text) for src in snap.sources)
    has_features_dir = any(re.search(r"(^|/)features/", rel) for rel in snap.non_template_rels)
    layer_hits = {part for rel in snap.non_template_rels for part in rel.split("/") if part in LAYER_DIRS}
    layout = "feature-first" if has_features_dir else ("layer-first" if len(layer_hits) >= 2 else "flat-or-custom")
    has_budgets = (snap.root / ".pstack/feature-budgets.json").is_file()
    has_codemods = any(
        rel == "sgconfig.yml" or rel.endswith("/sgconfig.yml") or "codemod" in rel.lower() or "ast-grep" in rel.lower()
        for rel in snap.non_template_rels
    )
    gaps = []
    if over_1000:
        gaps.append(f"{len(over_1000)} file(s) over {MAX_FILE_LINES} lines")
    if layout == "layer-first":
        gaps.append(f"layer-first directories detected ({', '.join(sorted(layer_hits))})")
    if not has_codemods and not snap.cli_tools:
        gaps.append("no AST codemod config/scripts found (e.g. ast-grep / sgconfig.yml)")
    positive = sum(int(flag) for flag in (has_features_dir, has_budgets, has_state_machine, has_codemods))
    return {
        "status": pillar_status(gaps, positive),
        "metrics": {
            "source_files": len(snap.sources),
            "cli_tools": snap.cli_tools,
            "files_over_400": len(over_400),
            "files_over_1000": over_1000,
            "layout": layout,
            "has_feature_budgets": has_budgets,
            "has_state_machine": has_state_machine,
            "has_ast_codemods": has_codemods,
        },
        "gaps": gaps,
    }


def audit_static(snap):
    prod_sources = [src for src in snap.sources if not src.is_template and not src.is_test]
    ts_js_sources = [src for src in prod_sources if src.suffix in TS_JS_SUFFIXES]
    py_sources = [src for src in prod_sources if src.suffix == ".py"]
    any_count = sum(len(ANY_TYPE.findall(src.text)) for src in ts_js_sources)
    ts_suppress = sum(len(TS_SUPPRESS_UNREASONED.findall(src.text)) for src in ts_js_sources)
    lint_unreasoned = sum(len(LINT_DISABLE_UNREASONED.findall(src.text)) for src in ts_js_sources)
    tsconfigs = [snap.root / rel for rel in snap.non_template_rels if rel == "tsconfig.json" or rel.endswith("/tsconfig.json")]
    strict_ts = any(re.search(r'"strict"\s*:\s*true', safe_text(path)) for path in tsconfigs)
    strict_py = bool(snap.deps & {"pyright", "mypy"})
    strict_types = strict_ts or strict_py
    linter = bool(snap.deps & {"oxlint", "oxfmt", "@biomejs/biome", "biome", "eslint", "ruff"}) or any(
        rel.endswith(("oxlintrc.json", "biome.json", "ruff.toml", ".eslintrc.json", "eslint.config.js", "eslint.config.mjs"))
        for rel in snap.non_template_rels
    )
    boundary_gate = bool(snap.deps & {"dependency-cruiser", "import-linter", "tach"}) or any(
        "dependency-cruiser" in rel or rel.endswith("tach.toml") for rel in snap.non_template_rels
    )
    dead_code_gate = bool(snap.deps & {"knip", "vulture"}) or any(rel == "knip.json" or rel.endswith("/knip.json") for rel in snap.non_template_rels)
    ratchet = any("ratchet" in rel.lower() or "baseline.json" in rel.lower() for rel in snap.non_template_rels)
    runtime_pinned = snap.has_engines or any(
        rel in {".nvmrc", ".node-version", ".python-version", ".tool-versions", "mise.toml"}
        for rel in snap.non_template_rels
    )
    unpinned_actions = 0
    pr_target = 0
    for rel in snap.rel_files:
        if rel.startswith(".github/workflows/") and rel.endswith((".yml", ".yaml")):
            text = safe_text(snap.root / rel)
            if "pull_request_target" in text:
                pr_target += 1
            for raw_action in WORKFLOW_USES.findall(text):
                action = raw_action.strip("'\"")
                if not action.startswith("./") and not PINNED_ACTION.search(action):
                    unpinned_actions += 1
    gaps = []
    has_ts = bool(tsconfigs) or any(src.path.suffix in {".ts", ".tsx"} for src in ts_js_sources)
    if has_ts and not strict_ts:
        gaps.append("strict TypeScript not enabled in tsconfig.json")
    if py_sources and not strict_py:
        gaps.append("no Python static type checker detected (pyright, mypy)")
    if not linter:
        gaps.append("no linter/formatter config detected (oxlint, biome, eslint, ruff)")
    if not boundary_gate:
        gaps.append("no circular-dep / import-boundary gate detected (dependency-cruiser, import-linter, tach)")
    if not dead_code_gate:
        gaps.append("no dead-code / unused-export gate detected (knip, vulture)")
    if any_count or ts_suppress or lint_unreasoned:
        gaps.append(f"type/lint escapes found (any={any_count}, unreasoned_ts={ts_suppress}, unreasoned_lint={lint_unreasoned})")
    if unpinned_actions:
        gaps.append(f"{unpinned_actions} GitHub Action reference(s) not pinned to a 40-char SHA")
    if pr_target:
        gaps.append(f"{pr_target} workflow(s) use pull_request_target")
    if not runtime_pinned:
        gaps.append("no pinned runtime version file (.nvmrc, .python-version, engines, mise.toml)")
    positive = sum(int(flag) for flag in (strict_types, linter, boundary_gate, dead_code_gate, ratchet, runtime_pinned))
    return {
        "status": pillar_status(gaps, positive),
        "metrics": {
            "strict_types": strict_types,
            "linter_formatter": linter,
            "boundary_gate": boundary_gate,
            "dead_code_gate": dead_code_gate,
            "ratchet_baseline": ratchet,
            "runtime_pinned": runtime_pinned,
            "any_count": any_count,
            "unreasoned_ts_suppress": ts_suppress,
            "unreasoned_lint_disable": lint_unreasoned,
            "unpinned_actions": unpinned_actions,
            "pull_request_target_workflows": pr_target,
        },
        "gaps": gaps,
    }


def subprocess_probe(src, tools):
    try:
        tree = ast.parse(src.text)
    except (SyntaxError, ValueError):
        return None
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not node.args or not isinstance(node.args[0], (ast.List, ast.Tuple)):
            continue
        if ast.unparse(node.func) not in {"subprocess.run", "subprocess.Popen", "subprocess.check_call", "subprocess.check_output"}:
            continue
        args = node.args[0].elts
        if not args:
            continue
        executable = args[1] if len(args) > 1 and ast.unparse(args[0]) in {"sys.executable", "'python3'"} else args[0]
        if any(isinstance(part, ast.Constant) and part.value in tools for part in ast.walk(executable)):
            return f"{src.rel}:{node.lineno}"
    return None


def audit_testing(snap, probes):
    active_sources = [src for src in snap.sources if not src.is_template]
    test_files = [src for src in active_sources if src.is_test]
    non_test = [src for src in active_sources if not src.is_test]
    skipped = sum(len(SKIPPED_TEST.findall(src.text)) for src in test_files)
    sleeps = sum(len(SLEEP_CALL.findall(src.text)) for src in test_files)
    e2e = bool(probes) or bool(snap.deps & {"@playwright/test", "playwright", "cypress"}) or any(
        re.search(r"(^|/)(e2e|supabase/tests|tests/e2e|tests/integration)/", rel) for rel in snap.non_template_rels
    )
    contract = bool(snap.deps & {"msw", "@pact-foundation/pact"}) or any(
        "fixtures/" in rel or "__fixtures__/" in rel for rel in snap.non_template_rels
    )
    prop_fuzz = bool(snap.deps & {"fast-check", "hypothesis", "atheris"})
    mutation = bool(snap.deps & {"@stryker-mutator/core", "stryker", "mutmut"}) or any(
        "stryker" in rel.lower() for rel in snap.non_template_rels
    )
    ratio = round(len(test_files) / len(non_test), 2) if non_test else 0.0
    gaps = []
    if not test_files:
        gaps.append("no test files detected")
    if not e2e:
        gaps.append("no integration test signals detected")
    if not contract:
        gaps.append("no recorded contract fixtures detected")
    if skipped:
        gaps.append(f"{skipped} skipped test marker(s) in test files")
    if sleeps:
        gaps.append(f"{sleeps} sleep/setTimeout call(s) in test files")
    positive = sum(int(flag) for flag in (bool(test_files), e2e, contract, prop_fuzz, mutation))
    return {
        "status": pillar_status(gaps, positive),
        "metrics": {
            "test_files": len(test_files),
            "source_files_non_test": len(non_test),
            "test_to_source_ratio": ratio,
            "e2e_or_integration": e2e,
            "subprocess_probes": probes,
            "contract_fixtures": contract,
            "property_or_fuzz": prop_fuzz,
            "mutation_testing": mutation,
            "skipped_tests": skipped,
            "sleep_calls_in_tests": sleeps,
        },
        "gaps": gaps,
    }


def audit_formal(snap):
    tla_files = [rel for rel in snap.non_template_rels if rel.endswith(".tla")]
    model_files = [rel for rel in snap.non_template_rels if "model-" in rel or rel.endswith((".lean", ".v"))]
    has_z3 = bool(snap.deps & {"z3", "z3-solver"})
    db_constraints = sum(
        len(re.findall(r"\b(?:CHECK|UNIQUE|FOREIGN KEY)\b", safe_text(snap.root / rel).upper()))
        for rel in snap.non_template_rels
        if rel.endswith(".sql") and "migrations/" in rel
    )
    gaps = []
    if not tla_files and not model_files and not has_z3:
        gaps.append("no TLA+/Z3/formal model specs found (evaluate critical state machines, concurrency, financial math, auth)")
    positive = int(bool(tla_files or model_files or has_z3)) + int(db_constraints > 0)
    return {
        "status": pillar_status(gaps, positive),
        "metrics": {
            "tla_files": len(tla_files),
            "model_or_proof_files": len(model_files),
            "has_z3": has_z3,
            "sql_constraints": db_constraints,
        },
        "gaps": gaps,
    }


def audit_runtime(snap, probes):
    web = snap.deps.intersection({"django", "flask", "fastapi", "express", "next"}) or any(
        p.endswith((".tsx", ".jsx")) for p in snap.non_template_rels
    )
    if probes and not snap.scripts and not web:
        return {"status": "partial", "metrics": {"cli_probes": len(probes)},
                "gaps": ["replay CLI paths to verify exit status, output and cleanup"]}
    observability = bool(snap.deps & {
        "@opentelemetry/api", "@opentelemetry/sdk-node", "opentelemetry",
        "@sentry/node", "@sentry/nextjs", "sentry", "pino", "winston", "structlog",
    })
    feature_flags = bool(snap.deps & {
        "launchdarkly-node-server-sdk", "posthog-js", "posthog-node", "statsig-node", "unleash-client",
    }) or any("feature-flag" in rel.lower() or "feature_flag" in rel.lower() for rel in snap.non_template_rels)
    invariant_hits = sum(
        1 for src in snap.sources
        if not src.is_template and not src.is_test and INVARIANT_CALL.search(src.text)
    )
    gaps = []
    if not observability:
        gaps.append("no structured logging or tracing library detected (OpenTelemetry, Sentry, pino, structlog)")
    if invariant_hits == 0:
        gaps.append("no runtime invariant helper usage detected (invariant, InvariantError, assertNever)")
    if not feature_flags:
        gaps.append("no feature-flag / staged rollout mechanism detected")
    positive = sum(int(flag) for flag in (observability, invariant_hits > 0, feature_flags))
    return {
        "status": pillar_status(gaps, positive),
        "metrics": {
            "observability_tracing": observability,
            "feature_flags": feature_flags,
            "files_with_invariants": invariant_hits,
        },
        "gaps": gaps,
    }


def audit_feedback(snap):
    local_hooks = any(
        rel.startswith((".githooks/", ".husky/")) or rel in {".pre-commit-config.yaml", "lefthook.yml"}
        for rel in snap.rel_files
    )
    ci_workflows = [rel for rel in snap.rel_files if rel.startswith(".github/workflows/") and rel.endswith((".yml", ".yaml"))]
    local_gate = any(
        key in snap.scripts for key in ("check", "gate", "verify", "test", "lint")
    ) or any(rel in {"Makefile", "justfile"} or rel.startswith("bin/") for rel in snap.non_template_rels)
    supabase_sandbox = "supabase/config.toml" in snap.non_template_rels
    docker_db = [
        rel for rel in snap.non_template_rels
        if "docker-compose" in rel and "postgres" in safe_text(snap.root / rel).lower()
    ]
    gaps = []
    if not local_hooks:
        gaps.append("no local git hooks configured (.githooks, .husky, pre-commit)")
    if not local_gate:
        gaps.append("no single local gate/check command detected")
    if not ci_workflows:
        gaps.append("no GitHub Actions CI workflows detected")
    if docker_db:
        gaps.append(f"docker-compose Postgres detected ({', '.join(docker_db)}); prefer native per-worktree local-supabase")
    positive = sum(int(flag) for flag in (local_hooks, local_gate, bool(ci_workflows), supabase_sandbox))
    return {
        "status": pillar_status(gaps, positive),
        "metrics": {
            "local_hooks": local_hooks,
            "local_gate_command": local_gate,
            "ci_workflows": len(ci_workflows),
            "supabase_sandbox": supabase_sandbox,
            "docker_compose_postgres": docker_db,
        },
        "gaps": gaps,
    }


def audit_agent_judgment(snap):
    agents_md = snap.root / "AGENTS.md"
    words = len(safe_text(agents_md).split()) if agents_md.is_file() else 0
    claude_md = snap.root / "CLAUDE.md"
    duplicate_claude = claude_md.is_file() and not claude_md.is_symlink()
    drift = consumer_drift_problems(snap.root)
    pr_template = next(
        (snap.root / rel for rel in (".github/PULL_REQUEST_TEMPLATE.md", ".github/pull_request_template.md") if (snap.root / rel).is_file()),
        None,
    )
    has_verification_template = bool(pr_template and "## Verification" in safe_text(pr_template))
    gaps = []
    if not agents_md.is_file():
        gaps.append("no root AGENTS.md found")
    elif words > AGENTS_WORD_LIMIT:
        gaps.append(f"AGENTS.md is {words} words (limit ~{AGENTS_WORD_LIMIT}); trim or convert rules to checks")
    if duplicate_claude:
        gaps.append("real CLAUDE.md found; consolidate into root AGENTS.md")
    if drift:
        gaps.extend(drift)
    if pr_template and not has_verification_template:
        gaps.append("PR template lacks ## Verification section")
    positive = sum(int(flag) for flag in (agents_md.is_file() and words <= AGENTS_WORD_LIMIT, has_verification_template))
    return {
        "status": pillar_status(gaps, positive),
        "metrics": {
            "agents_md_exists": agents_md.is_file(),
            "agents_md_words": words,
            "duplicate_claude_md": duplicate_claude,
            "drift_problems": drift,
            "pr_template_has_verification": has_verification_template,
        },
        "gaps": gaps,
    }


def audit_repo(target, days=30):
    root = pathlib.Path(target).expanduser().resolve()
    snap = build_snapshot(root)
    tools = frozenset(snap.cli_tools)
    probes = [hit for src in snap.sources if tools and src.is_test and not src.is_template
              and src.suffix == ".py" and (hit := subprocess_probe(src, tools))]
    return {
        "target": str(root),
        "days": days,
        "outcomes": measure_outcomes(root, days),
        "pillars": {
            "1_codebase_shape": audit_shape(snap),
            "2_static_analysis": audit_static(snap),
            "3_testing": audit_testing(snap, probes),
            "4_formal_methods": audit_formal(snap),
            "5_runtime": audit_runtime(snap, probes),
            "6_feedback_loop": audit_feedback(snap),
            "7_agent_judgment": audit_agent_judgment(snap),
        },
    }


def format_report(report):
    outcomes = report["outcomes"]
    scopes = ", ".join(f"{scope} ({count})" for scope, count in outcomes["top_scopes"]) or "none"
    lines = [
        f"# 7-Pillar Audit: {report['target']}",
        "",
        f"## 0. Outcomes (last {report['days']} days)",
        f"- Commits: {outcomes['total_commits']} | Fix/revert: {outcomes['fix_commits']} ({outcomes['fix_share'] * 100:.1f}%)",
        f"- Top fix scopes: {scopes}",
        "- Fix paths to inspect: " + (", ".join(f"{p} ({n})" for p, n in outcomes["fix_paths"]) or "none"),
        "- Extensionless tools: " + (", ".join(report["pillars"]["1_codebase_shape"]["metrics"]["cli_tools"]) or "none"),
        "- Subprocess probes: " + (", ".join(report["pillars"]["3_testing"]["metrics"]["subprocess_probes"][:3]) or "none"),
        "- Signals require replay. Same-file overlap alone does not establish a defect.",
        f"- 7-day same-file follow-up fixes: {outcomes['same_file_followup_7d']}/{outcomes['non_fix_commits']} ({outcomes['followup_rate'] * 100:.1f}%)",
        "",
        "## Pillar Scorecard",
        "| Pillar | Status | Gaps |",
        "|---|---|---|",
    ]
    for key, label in PILLAR_LABELS:
        entry = report["pillars"][key]
        summary = "; ".join(entry["gaps"]) if entry["gaps"] else "none"
        lines.append(f"| {label} | {entry['status']} | {summary} |")
    return "\n".join(lines)


def run_audit(target_raw, days=30, output_format="text"):
    if days < 1:
        print("FAIL: --days must be at least 1", file=sys.stderr)
        return 1
    target = pathlib.Path(target_raw).expanduser().resolve()
    if not target.is_dir():
        print(f"FAIL: {target} is not a directory", file=sys.stderr)
        return 1
    report = audit_repo(target, days=days)
    if output_format == "json":
        print(json.dumps(report, indent=2))
    else:
        print(format_report(report))
    return 0
