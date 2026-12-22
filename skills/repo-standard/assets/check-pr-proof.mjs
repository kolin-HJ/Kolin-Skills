import { execFileSync, spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const RUNNABLE_SOURCE = /^(apps\/web\/src|packages\/[^/]+\/src)\/(?!.*\.test\.ts$)/;
const RAN_LINE = /^\s*[-*]?\s*Ran:\s*`([^`]+)`[,.:;]?\s+(.+?)\s*$/i;
const NOUN = "(?:gates?|tests?|checks?|files?|suites?|specs?|assertions?)";
const TALLY = String.raw`[1-9]\d*(?:,\d{3})*(?:\s*(?:\/|of)\s*[1-9]\d*)?`;
const SUCCESS = new RegExp(String.raw`^(?:200|([1-9]\d*)\/\1|(?:(?:all|every)\s+)?(?:${TALLY}\s+)?(?:${NOUN}\s+)?(?:ok|pass(?:es|ed)?|succeeded)(?:\s+0 fail(?:ed|ures?)?)?|exit(?:s|ed)? 0)$`, "i");
const DETAILS = /,(?!\d{3}\b)|[;(—–]|\.(?=\s|$)|\s(?:@|on|in|at)\s/;
const ZERO_FAILURES = /\b(?:0|no|zero)\s+(?:failed|failures?|fail|errors?|skipped)\b/gi;
const FAILURE = /❌|\b(?:fail\w*|abort\w*|error\w*|crash\w*|cancel\w*|pending|skip\w*|time[ds]? ?out|unknown|flak\w*|broken?|red|not|never|but|except|however|(?:exit(?:s|ed)?|returned)(?: code)? [1-9]\d*)\b|n't\b/i;
const FRACTION = /\b(\d+)\s*(?:\/|of)\s*(\d+)\b/g;
const REVISION = /(?:@|\b(?:on|at|head|commit|revision))\s+([a-f\d]{7,64})\b/gi;
const NOT_RUN_LINE = /^\s*[-*]?\s*Not run:\s*(.*)$/i;
const NOT_RUN_REASON = /\S.*\b(because|since)\b.*\S/i;
const APP_PROOF_COMMAND = /^\s*[-*]\s*Ran:\s*`pnpm -s verify [^`]*`/;
const APP_PROOF_SKIP = /^verify\b.*\b(because|since)\b.*\S/i;
const HEADING = /^##\s+(.+?)\s*$/;
const UNFILLED = /<(?:command|result|check|why|kind|who and where|screenshot)\b[^>]*>|\b(?:TODO|TBD)\b/i;

function section(body, title) {
  const lines = body.split(/\r?\n/);
  const start = lines.findIndex((line) => HEADING.exec(line)?.[1].toLowerCase() === title.toLowerCase());
  if (start === -1) return null;
  const rest = lines.slice(start + 1);
  const end = rest.findIndex((line) => HEADING.test(line));
  return end === -1 ? rest : rest.slice(0, end);
}

function screenshot(line, head) {
  const match = /^\s*[-*]?\s*(390|1440)\s*px:\s*(?:!\[[^\]]*\]\(([^)]+)\)|`([^`]+)`|(\S+))/i.exec(line);
  if (!match) return;
  const [, width, image, quoted, bare] = match;
  const path = image ?? quoted ?? bare;
  if (/^https:\/\/github\.com\/user-attachments\/assets\/[a-f\d]{8}(-[a-f\d]{4}){3}-[a-f\d]{12}$/i.test(path)) {
    return { width, path, source: "remote" };
  }
  if (!/^[\w./-]+\.png$/i.test(path) || path.startsWith("/") || path.split("/").includes("..")) return;
  const blob = spawnSync("git", ["cat-file", "blob", head + ":" + path], { maxBuffer: 16 * 1024 * 1024 });
  if (blob.status !== 0 || blob.stdout.length < 33) return;
  if (blob.stdout.subarray(0, 8).toString("hex") !== "89504e470d0a1a0a") return;
  if (blob.stdout.toString("ascii", 12, 16) !== "IHDR" || blob.stdout.readUInt32BE(16) !== Number(width)) return;
  if (blob.stdout.toString("hex", blob.stdout.length - 8) !== "49454e44ae426082") return;
  return { width, path, source: "git" };
}

function visualProof(text, head, problems, notes) {
  const shots = new Map();
  for (const line of section(text, "Visual proof") ?? []) {
    const shot = screenshot(line, head);
    if (shot) shots.set(shot.width, shot);
    if (shots.size === 2) break;
  }
  const images = [...shots.values()];
  if (new Set(images.map(shot => shot.path)).size !== 2) {
    problems.push("## Visual proof needs separate 390 px and 1440 px screenshots (committed PNGs or GitHub attachments), or explain why in Verification with Not run: visual proof, because …");
  }
  if (images.some(shot => shot.source === "remote")) notes.push("Open the remote screenshots to confirm size and content. Only their links were checked.");
}

function successfulRun(line, head) {
  const match = RAN_LINE.exec(line);
  if (!match) return false;
  const result = match[2].replace(/[*`]/g, "").replace(/^[\s—–:-]+/, "");
  if (!SUCCESS.test(result.split(DETAILS, 1)[0].trim())) return false;
  if (FAILURE.test(result.replace(ZERO_FAILURES, ""))) return false;
  if ([...result.matchAll(FRACTION)].some(([, part, whole]) => part !== whole)) return false;
  return [...result.matchAll(REVISION)].every(([, revision]) => head.startsWith(revision.toLowerCase()));
}

function contractsAt(head) {
  if (!/^[a-f0-9]{40,64}$/.test(head)) return {};
  const path = ".kolin-verify.json";
  const tree = spawnSync("git", ["ls-tree", "--full-tree", head, "--", path], { encoding: "utf8" });
  if (!tree.stdout) return {};
  return JSON.parse(execFileSync("git", ["show", head + ":" + path], { encoding: "utf8" }));
}

function inspectProof({ body, changedFiles, head = "HEAD", contracts = contractsAt(head) }) {
  const visible = body.replace(/<!--[\s\S]*?(?:-->|$)/g, "");
  const text = visible.split(/\r?\n/).filter(line => !UNFILLED.test(line)).join("\n");
  const lines = section(text, "Verification");
  const problems = [];
  const notes = [];
  const allowed = [...text.matchAll(/^[ \t]*[-*]?[ \t]*Allowed ([\w-]+):[ \t]*\S/gm)].map(m => m[1]);
  const ran = (lines ?? []).filter(line => /^\s*[-*]?\s*Ran:/i.test(line));
  const commands = ran.map(line => RAN_LINE.exec(line)?.[1]).filter(Boolean);
  const notRun = (lines ?? []).flatMap(line => NOT_RUN_LINE.exec(line)?.slice(1) ?? []);
  const ui = changedFiles.some(file => /\.(?:[jt]sx|css|scss|sass|less)$/i.test(file) && !/(?:\.test\.|\.spec\.|(?:^|\/)(?:tests?|__tests__)\/)/.test(file));
  const required = Object.keys(contracts).filter(name => contracts[name].paths.some(path =>
    changedFiles.some(file => path.endsWith("/") ? file.startsWith(path) : file === path)));
  const report = { required, problems, notes, commands, allowed, length: visible.length, ran, notRun, ui };
  if (lines === null) {
    problems.push("the PR body has no ## Verification section");
    return report;
  }
  if (!ran.length && !notRun.some(reason => NOT_RUN_REASON.test(reason))) {
    problems.push("## Verification lists no `- Ran: \\`<command>\\` <result>` line");
  }
  for (const reason of notRun) {
    if (!NOT_RUN_REASON.test(reason)) {
      problems.push(
        `"Not run: ${reason}" names no reason; write "Not run: <check>, because <why>"`
      );
    }
  }
  for (const line of ran.filter(entry => !successfulRun(entry, head))) {
    problems.push(`## Verification: "${line.trim()}" reads as a failed check, unknown result or stale revision. If it passed on this head, start the result with "passed", "exit 0" or "12 passed" and put red-then-green or other findings on the next line. If not, fix it and rerun.`);
  }
  for (const name of required) {
    const command = "kolin-skills verify run " + name;
    if (!ran.some(line => line.trim() === "- Ran: `" + command + "` exit 0 @ " + head)) {
      problems.push("Missing behavior proof. Run " + command + " and include its verification line.");
    }
  }
  if (ui && !notRun.some(reason => /^(?:visual proof|screenshots?)\b/i.test(reason) && NOT_RUN_REASON.test(reason))) {
    visualProof(text, head, problems, notes);
  }
  return report;
}

export function proofProblems(input) {
  const { problems, ran, notRun, notes } = inspectProof(input);
  if (notes.length) console.warn(notes.join(" "));
  if (problems.length) return problems;
  const touchesApp = input.changedFiles.some((file) => RUNNABLE_SOURCE.test(file));
  const provedOnApp =
    ran.some((line) => APP_PROOF_COMMAND.test(line)) ||
    notRun.some((reason) => APP_PROOF_SKIP.test(reason));
  if (touchesApp && !provedOnApp) {
    problems.push(
      "the change touches app source but ## Verification has no `pnpm -s verify` run, and no `Not run: verify ..., because ...` line saying why"
    );
  }
  return problems;
}

export function isReleasePr(pullRequest) {
  const head = pullRequest?.head;
  const base = pullRequest?.base;
  return (
    base?.ref === "main" &&
    head?.ref === "staging" &&
    head?.repo?.full_name !== undefined &&
    head.repo.full_name === base?.repo?.full_name
  );
}

function main() {
  if (process.argv[2] === "--inspect") {
    console.log(JSON.stringify(inspectProof(JSON.parse(readFileSync(0, "utf8")))));
    return;
  }
  if (process.env.GITHUB_EVENT_NAME !== "pull_request") {
    console.log("check-pr-proof: not a pull_request event, nothing to check");
    return;
  }
  const event = JSON.parse(readFileSync(process.env.GITHUB_EVENT_PATH ?? "", "utf8"));
  if (isReleasePr(event.pull_request)) {
    console.log("check-pr-proof: a staging to main release carries the proof of its merged PRs");
    return;
  }
  const { base, head, body } = event.pull_request;
  const changedFiles = execFileSync("git", ["diff", "--name-only", "-z", "--no-renames", `${base.sha}...${head.sha}`], {
    encoding: "utf8",
  })
    .split("\0")
    .filter(Boolean);
  const problems = proofProblems({ body: body ?? "", changedFiles, head: head.sha });
  if (problems.length === 0) {
    console.log("check-pr-proof: the PR body states its verification");
    return;
  }
  for (const problem of problems) console.error(`check-pr-proof: ${problem}`);
  console.error(
    "\nState what ran and what did not in ## Verification (see .github/PULL_REQUEST_TEMPLATE.md). An unverified change may merge, but it says so."
  );
  process.exit(1);
}

if (process.argv[1] === fileURLToPath(import.meta.url)) main();
