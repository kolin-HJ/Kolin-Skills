import assert from "node:assert/strict";
import { test } from "node:test";

import { isReleasePr, proofProblems } from "./check-pr-proof.mjs";

const APP_FILE = ["apps/web/src/lib/demand-plan-grid.ts"];
const SCRIPT_FILE = ["scripts/trust-curve.mjs"];

test("hidden examples and unfinished templates cannot prove a run", () => {
  for (const line of ["- Ran: `<command>` <result>", "<!--\n- Ran: `test` passed\n-->", "- Ran: `test`",
                      "- Ran: `npm test`, <result in a few words>", "- Ran: pnpm test"]) {
    assert.ok(proofProblems({ body: "## Verification\n" + line, changedFiles: SCRIPT_FILE }).length);
  }
});

test("omitting a video does not waive the viewport checks", () => {
  const body = "## Verification\n- Ran: `test` passed\n- Not run: video, because only screenshots were taken";
  assert.match(proofProblems({ body, changedFiles: ["src/Card.tsx"] })[0], /Visual proof/);
});

test("an app change with a verify run passes", () => {
  const body = [
    "## Why",
    "x",
    "## Verification",
    "- Ran: `pnpm -s verify goto /demand/demand-plan` passed\n  200, the placeholder row shows; evidence `.verify/evidence/demand-plan/placeholder.png`",
    "- Ran: `pnpm check` all gates pass",
  ].join("\n");
  assert.deepEqual(proofProblems({ body, changedFiles: APP_FILE }), []);
});

test("an app change that says why verify did not run passes", () => {
  const body = [
    "## Verification",
    "- Ran: `pnpm check` all gates pass",
    "- Not run: verify on the page, because database credentials are missing on this machine",
  ].join("\n");
  assert.deepEqual(proofProblems({ body, changedFiles: APP_FILE }), []);
});

test("an app change with only gate runs fails", () => {
  const body = ["## Verification", "- Ran: `pnpm check` all gates pass"].join("\n");
  assert.deepEqual(proofProblems({ body, changedFiles: APP_FILE }), [
    "the change touches app source but ## Verification has no `pnpm -s verify` run, and no `Not run: verify ..., because ...` line saying why",
  ]);
});

test("a body with no Verification section fails", () => {
  assert.deepEqual(proofProblems({ body: "## Why\nbecause", changedFiles: SCRIPT_FILE }), [
    "the PR body has no ## Verification section",
  ]);
});

test("prose with no Ran line and a Not run line with no reason both fail", () => {
  const body = ["## Verification", "Tests pass and it works.", "- Not run: the browser"].join("\n");
  assert.deepEqual(proofProblems({ body, changedFiles: SCRIPT_FILE }), [
    "## Verification lists no `- Ran: \\`<command>\\` <result>` line",
    '"Not run: the browser" names no reason; write "Not run: <check>, because <why>"',
  ]);
});

test("a script-only change accepts an explicit reason the check did not run", () => {
  const body = "## Verification\n- Not run: browser, because there is no UI\n";
  assert.deepEqual(proofProblems({ body, changedFiles: SCRIPT_FILE }), []);
});

test("a script-only change can report a Ran line without a verify run", () => {
  const body = [
    "## Verification",
    "- Ran: `node scripts/trust-curve.mjs --days 30` passed\n  41 PRs listed",
  ].join("\n");
  assert.deepEqual(proofProblems({ body, changedFiles: SCRIPT_FILE }), []);
});

test("a test-only change under app source needs no verify run", () => {
  const body = ["## Verification", "- Ran: `pnpm test` 1,357 passed"].join("\n");
  assert.deepEqual(proofProblems({ body, changedFiles: ["apps/web/src/lib/dates.test.ts"] }), []);
});

test("the word verify outside a verify command does not count as an app run", () => {
  const body = [
    "## Verification",
    "- Ran: `pnpm check` passed\n  and I will verify later",
    "- Not run: the browser, because verify needs database credentials",
  ].join("\n");
  assert.deepEqual(proofProblems({ body, changedFiles: APP_FILE }), [
    "the change touches app source but ## Verification has no `pnpm -s verify` run, and no `Not run: verify ..., because ...` line saying why",
  ]);
});

const pr = (baseRef, headRef, headRepo, baseRepo = "owner/repo") => ({
  base: { ref: baseRef, repo: { full_name: baseRepo } },
  head: { ref: headRef, repo: { full_name: headRepo } },
});

test("a staging to main PR from this repository is a release", () => {
  assert.equal(isReleasePr(pr("main", "staging", "owner/repo")), true);
});

test("a feature PR, a PR into staging and a fork branch named staging are not releases", () => {
  assert.equal(isReleasePr(pr("main", "fix/x", "owner/repo")), false);
  assert.equal(isReleasePr(pr("staging", "staging", "owner/repo")), false);
  assert.equal(isReleasePr(pr("main", "staging", "someone/repo")), false);
  assert.equal(isReleasePr(undefined), false);
});

test("stylesheet edits need viewport evidence while test fixtures do not", () => {
  const body = "## Verification\n- Ran: `npm test` passed";
  for (const file of ["Card.module.css", "layout.scss", "theme.sass", "app.less"]) {
    assert.match(proofProblems({ body, changedFiles: [file] })[0], /Visual proof/);
    assert.deepEqual(proofProblems({ body, changedFiles: ["__tests__/" + file] }), []);
  }
});

test("a failed final check blocks even with another passing command", () => {
  for (const line of ["pytest 2 failed, 7 passed", "pytest failed but lint passed", "pytest not ok", "`test` 0 passed", "npm test failed on Linux", "npm test failed  ", "`npm test`, FAIL", "npm test FAIL", "npm test failed", "`npm test` failed", "`test` exited 2", "`test` 8 passed, 1 failed"]) {
    const body = "## Verification\n- Ran: `lint` passed\n- Ran: " + line;
    assert.match(proofProblems({ body, changedFiles: SCRIPT_FILE })[0], /failed check/);
  }
  for (const line of ["`test` 8 passed, 0 failed", "`test failed` passed", "`test` exited 0", "`test` passed\n  for failed payments"]) {
    assert.deepEqual(proofProblems({ body: "## Verification\n- Ran: " + line, changedFiles: SCRIPT_FILE }), []);
  }
});

test("every reported result must establish success at the tested head", () => {
  const head = "a".repeat(40);
  const check = result => proofProblems({ head, changedFiles: SCRIPT_FILE,
    body: "## Verification\n- Ran: `lint` passed\n- Ran: `test` " + result });
  for (const result of ["returned 1", "pending", "aborted", "❌", "passed but aborted", "exit 0 @ " + "b".repeat(40)]) {
    assert.ok(check(result).length, result);
  }
  assert.deepEqual(check("exit 0 @ " + head), []);
});

test("mapped changes require every named behavior on the tested revision", () => {
  const head = "a".repeat(40);
  const contracts = { approval: { paths: ["items/"] }, denial: { paths: ["items/write.ts"] } };
  const check = lines => proofProblems({ head, contracts, changedFiles: ["items/write.ts"],
    body: "## Verification\n" + lines.join("\n") });
  const line = name => "- Ran: `kolin-skills verify run " + name + "` exit 0 @ " + head;
  assert.ok(check(["- Ran: `true` passed"]).length);
  assert.ok(check([line("approval")]).length);
  assert.deepEqual(check([line("approval"), line("denial")]), []);
});

test("a result that opens with success and adds clean details passes", () => {
  const head = "991a959" + "0".repeat(33);
  for (const result of ["every gate passes", "18 gates passed in 87.0s, exit 0", "— 6/6 pass.", "14/14 gates passed",
                        "all 18 gates pass", "3 pass, 0 fail", "1,476 pass, 0 fail", "18 of 18 gates pass", "exits 0.",
                        "passed (check:agents, typecheck, lint)", "4529 pass 0 fail", "exit 0 on `991a959`", "**passed**",
                        "200, the placeholder row shows", "6/6", "passed at head 991a959"]) {
    assert.deepEqual(proofProblems({ head, body: "## Verification\n- Ran: `test` " + result, changedFiles: SCRIPT_FILE }), [], result);
  }
});

test("a partial, hedged or stale result is named and sent back", () => {
  const head = "991a959" + "0".repeat(33);
  for (const result of ["5/6 passed", "17 of 18 gates pass", "0/0 passed", "not passed", "passed, 2 failed", "18 gates passed, then aborted",
                        "passed, exit 1", "12 passed, 3 skipped", "passed on `f32b4d02`", "every gate passes, but lint is red",
                        "passed, 5/6 checks pass", "10 passed, 10 failed", "500, the page crashed", "500", "21; two lines read back", "passed at head f32b4d02",
                        "passed on commit `f32b4d02`", "passed. Without the step, 2 tests fail."]) {
    const [problem] = proofProblems({ head, body: "## Verification\n- Ran: `test` " + result, changedFiles: SCRIPT_FILE });
    assert.ok(problem?.includes("- Ran: `test` " + result), result);
  }
});

test("punctuation after the command is not a failed check", () => {
  for (const line of ["`test`. 201/201 passed.", "`test`: all 16 gates pass", "`test`; passed"]) {
    assert.deepEqual(proofProblems({ body: "## Verification\n- Ran: " + line, changedFiles: SCRIPT_FILE }), [], line);
  }
  const redGreen = "- Ran: `test`. It failed with the gate removed and passed with it restored.";
  assert.match(proofProblems({ body: "## Verification\n" + redGreen, changedFiles: SCRIPT_FILE })[0], /red-then-green .* next line/);
});
