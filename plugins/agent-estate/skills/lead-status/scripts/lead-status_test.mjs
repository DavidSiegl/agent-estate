// Tests lead-status.mjs's report against scratch .scratch/ trees and logs.
// Run: node --test plugins/agent-estate/skills/lead-status/scripts/lead-status_test.mjs
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, utimesSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { after, test } from "node:test";
import { fileURLToPath } from "node:url";
import { elapsedOf, leadStatus } from "./lead-status.mjs";

const MINUTE = 60_000;
const NOW = Date.parse("2026-12-26T12:00:00Z");
const [SHA, OLD_SHA] = ["a".repeat(40), "b".repeat(40)];
const roots = [];
after(() => roots.forEach((root) => rmSync(root, { recursive: true, force: true })));

/** A main checkout holding `files`, by path under .scratch/, each last written a day before NOW. */
function checkout(files) {
  const root = mkdtempSync(join(tmpdir(), "lead-status-test-"));
  roots.push(root);
  for (const [path, text] of Object.entries(files)) {
    const file = join(root, ".scratch", path);
    mkdirSync(dirname(file), { recursive: true });
    writeFileSync(file, text);
    utimesSync(file, NOW / 1000 - 86400, NOW / 1000 - 86400);
  }
  return root;
}

const ticket = (branch, { status = "claimed", accepted = "not yet", worktree = `/wt/${branch}` } = {}) =>
  `# T\n\nStatus: ${status}\nDispatch: ${branch} ${worktree} sid-${branch}\nAccepted: ${accepted}\n`;
/** new-01's review record; `rounds` is how many the implementer opened. */
const record = (verdict, { head = SHA, audit = "", rounds = 1 } = {}) =>
  `Branch: new-01\nHead: ${head}\nVerdict: ${verdict}\n${audit && `Audit: ${audit}\n`}` +
  Array.from({ length: rounds }, (_, i) => `\n## Round ${i + 1}\n`).join("");

/** A log line written `ago` minutes before NOW. */
const event = (ago, fields) =>
  `${JSON.stringify({ ...fields, written_at: new Date(NOW - ago * MINUTE).toISOString() })}\n`;
const init = (ago, worktree) => event(ago, { type: "system", subtype: "init", cwd: worktree });
const done = (ago, isError = false) => event(ago, { type: "result", is_error: isError });

/** A launch in `branch`'s worktree, begun `ago` minutes ago; without `took` it has not finished. */
function launch(branch, ago, took, { how = "startup", isError = false } = {}) {
  const hook = event(ago, { type: "system", hook_event: "SessionStart", hook_name: `SessionStart:${how}` });
  return hook + hook + init(ago, `/wt/${branch}`) + (took === undefined ? "" : done(ago - took, isError));
}
const resume = (branch, ago, took) => launch(branch, ago, took, { how: "resume" });

/** Three accepted tickets: 40 minutes to build, 10 to review; the third took a 20-minute fix and a second review. */
function past() {
  const files = {};
  for (const n of [1, 2, 3]) {
    files[`old/issues/0${n}-t.md`] = ticket(`old-0${n}`, { status: "resolved", accepted: `yes (${SHA}, 2026-12-01)` });
    files[`old/logs/old-0${n}.jsonl`] = launch(`old-0${n}`, 900, 40);
    files[`reviews/logs/0${n}-old-r1.jsonl`] = launch(`old-0${n}`, 800, 10);
  }
  files["old/logs/old-03.jsonl"] += resume("old-03", 700, 20);
  files["reviews/logs/03-old-r2.jsonl"] = launch("old-03", 600, 10);
  return files;
}

/**
 * The report's line on new/01-t, given the files of ticket new-01 and its processes as
 * [minutes, command]; ROOT in a command is the checkout.
 */
function lineFor(files, processes = [], { head = SHA, touched } = {}) {
  const root = checkout({ ...past(), "new/issues/01-t.md": ticket("new-01"), ...files });
  if (touched !== undefined) {
    const at = NOW / 1000 - touched * 60;
    utimesSync(join(root, ".scratch/new/issues/01-t.md"), at, at);
  }
  const report = leadStatus(root, {
    processes: processes.map(([ran, command]) => ({ elapsed: ran * MINUTE, command: command.replace("ROOT", root) })),
    now: NOW,
    headOf: () => head,
  });
  return report.split("\n").find((line) => line.startsWith("new/01-t:"));
}
const IMPLEMENTER = "claude -p /lead implement x --session-id sid-new-01 --verbose";
const REVIEWER = "timeout -k 2m 45m claude -p /cross-review ROOT/.scratch/reviews/09-new.md --verbose";
const AUDITOR = "claude -p /cross-review audit ROOT/.scratch/reviews/09-new.md --verbose";
const LOG = "new/logs/new-01.jsonl";
const RECORD = "reviews/09-new.md";
const ROUND_1 = { "reviews/logs/09-new-r1.jsonl": launch("new-01", 100, 10) };

test("a running implementer needs the rest of a usual build, then a review", () => {
  const line = lineFor({ [LOG]: launch("new-01", 15) }, [[15, IMPLEMENTER]]);
  // 40 - 15 and a review of 10; at the upper quartile, half of a 30-minute further round too.
  assert.equal(line, "new/01-t: implementing for 15m; to a passed review: ~35m (35m–50m)");
});

test("a run longer than every finished one is overdue and counts only what follows", () => {
  const line = lineFor({ [LOG]: launch("new-01", 50) }, [[50, IMPLEMENTER]]);
  assert.match(line, /implementing for 50m, overdue; to a passed review: ~10m/);
});

test("a launch after a review is a fix", () => {
  const files = { [LOG]: launch("new-01", 200, 40) + resume("new-01", 5), ...ROUND_1 };
  assert.match(lineFor(files, [[5, IMPLEMENTER]]), /fixing for 5m; to a passed review: ~25m/);
});

test("a build resumed after a challenge is still a build, counted with what it took before", () => {
  const files = { [LOG]: launch("new-01", 60, 4) + resume("new-01", 16) };
  assert.match(lineFor(files, [[16, IMPLEMENTER]]), /implementing for 16m; to a passed review: ~30m/);
});

test("a build over two launches is one build in the history", () => {
  const twice = { "old/logs/old-01.jsonl": launch("old-01", 990, 4) + resume("old-01", 900, 36) };
  assert.match(lineFor({ ...twice, [LOG]: launch("new-01", 15) }, [[15, IMPLEMENTER]]), /~35m \(35m–50m\)/);
});

test("a run without timestamps in its log, as pi's, still has its age", () => {
  const files = { [LOG]: '{"type":"session"}\n' };
  assert.match(lineFor(files, [[120, `pi ${IMPLEMENTER}`]]), /implementing for 2h00m, overdue/);
});

test("under pi, whose review logs have no timestamps, the rounds still count", () => {
  const log = "reviews/logs/09-new-r1.jsonl"; // last written a day before NOW, as every file is
  const files = { [LOG]: '{"type":"session"}\n', [log]: '{"type":"session"}\n' };
  assert.match(lineFor({ ...files, [RECORD]: record("findings") }), /findings to adjudicate; .*~30m/);
  assert.match(lineFor({ ...files, [RECORD]: record("findings", { rounds: 2 }) }), /waiting for its reviewer/);
  const running = (command) => lineFor({ ...files, [RECORD]: record("findings") }, [[5, `pi ${command}`]]);
  assert.match(running(IMPLEMENTER), /fixing for 5m; .*~25m/);
  assert.match(running(REVIEWER), /in review 2 for 5m/);
  const refused = { ...files, "new/issues/01-t.md": ticket("new-01", { accepted: "no — see Comments" }) };
  assert.match(lineFor({ ...refused, [RECORD]: record("pass") }, [], { touched: 80 }), /failed acceptance/);
  assert.match(lineFor({ ...refused, [RECORD]: record("pass") }, [], { touched: 2000 }), /waiting for acceptance$/);
});

test("a build that stopped needs the rest of a build", () => {
  assert.match(lineFor({ [LOG]: launch("new-01", 60, 30) }), /stopped before opening its review record; .*~20m/);
});

test("a running reviewer or auditor is found by its record", () => {
  const files = { [RECORD]: record("requested"), "reviews/logs/09-new-r1.jsonl": launch("new-01", 4) };
  assert.match(lineFor(files, [[4, REVIEWER]]), /in review 1 for 4m; to a passed review: ~6m/);
  assert.match(lineFor({ [RECORD]: record("pass"), ...ROUND_1 }, [[4, AUDITOR]]), /in security audit for 4m; .*~6m/);
});

test("a reviewer woken by a background task is still on the same review", () => {
  const woken = launch("new-01", 8, 4) + init(3, "/wt/new-01");
  const files = { [RECORD]: record("requested"), "reviews/logs/09-new-r1.jsonl": woken };
  assert.match(lineFor(files, [[8, REVIEWER]]), /in review 1 for 8m; to a passed review: ~2m/);
});

test("of two records naming the branch, the later one counts", () => {
  const files = { [RECORD]: record("requested"), "reviews/05-new.md": record("pass"), "reviews/10-x.md": "" };
  assert.match(lineFor(files, [[4, REVIEWER]]), /in review 1 for 4m/);
});

test("a shell quoting a launch line is not a run", () => {
  const shells = [[4, `/bin/bash -c ${REVIEWER}`], [4, `/bin/bash -c ${IMPLEMENTER}`]];
  assert.match(lineFor({ [RECORD]: record("pass") }, shells), /review passed, waiting for acceptance$/);
});

test("a worktree path with a space still gives the session and its reviews", () => {
  const worktree = "/wt/My Projects/new-01";
  const files = {
    "new/issues/01-t.md": ticket("new-01", { worktree }),
    "reviews/logs/09-new-r1.jsonl": init(100, worktree) + done(90),
  };
  assert.match(lineFor(files, [[5, IMPLEMENTER]]), /fixing for 5m/);
});

test("with nothing running, the record says what the ticket waits for", () => {
  const stands = (...recorded) => lineFor({ ...ROUND_1, [RECORD]: record(...recorded) });
  assert.match(stands("requested"), /waiting for its reviewer; .*~10m/);
  assert.match(stands("findings"), /findings to adjudicate; .*~30m/);
  assert.match(stands("findings", { rounds: 2 }), /waiting for its reviewer; .*~10m/);
  assert.match(stands("blocked"), /review blocked, which the user has to settle$/);
  assert.match(stands("pass", { head: OLD_SHA }), /stopped with commits no review round covers; .*~30m/);
  assert.match(stands("pass", { head: SHA.slice(0, 7) }), /review passed, waiting for acceptance$/);
  assert.match(stands("pass", { audit: `pass ${SHA}` }), /review passed, waiting for acceptance$/);
  assert.match(stands("pass", { audit: `pass ${OLD_SHA}` }), /waiting for its auditor/);
  assert.match(stands("pass", { audit: `findings ${SHA}` }), /findings to adjudicate/);
  assert.match(lineFor({}), /stopped before opening its review record/);
});

test("a question to the lead or the user comes before the record", () => {
  const files = { "new/issues/01-t.md": ticket("new-01", { status: "needs-info" }), [RECORD]: record("pass") };
  assert.match(lineFor(files), /needs-info, which has to be answered first$/);
});

test("an acceptance holds for the head it names", () => {
  const files = { "new/issues/01-t.md": ticket("new-01", { accepted: `yes (${SHA}, 2026-12-26)` }), ...ROUND_1 };
  assert.match(lineFor(files), /accepted, on its way into the batch$/, "its record went to the integration");
  assert.match(lineFor({ ...files, [RECORD]: record("pass") }), /accepted, on its way into the batch$/);
  const later = (verdict) => lineFor({ ...files, [RECORD]: record(verdict, { head: OLD_SHA }) }, [], { head: OLD_SHA });
  assert.match(later("findings"), /findings to adjudicate/);
  assert.match(later("pass"), /review passed, waiting for acceptance$/);
});

test("a failed acceptance is over once a later review passed", () => {
  const files = {
    "new/issues/01-t.md": ticket("new-01", { accepted: "no — see Comments" }),
    [RECORD]: record("pass"),
    ...ROUND_1, // ended 90 minutes ago
  };
  assert.match(lineFor(files, [], { touched: 80 }), /failed acceptance; .*~30m/);
  assert.match(lineFor(files, [], { touched: 110 }), /review passed, waiting for acceptance$/);
});

test("runs that failed or were cut off are no measure of a run", () => {
  const files = {
    "old/logs/old-01.jsonl": launch("old-01", 900, 1, { isError: true }) + resume("old-01", 850),
    // Killed after a background task woke it, then run again.
    "reviews/logs/02-old-r1.jsonl": launch("old-02", 800, 1) + init(798, "/wt/old-02") + launch("old-02", 790, 10),
    [LOG]: launch("new-01", 15),
  };
  assert.match(lineFor(files, [[15, IMPLEMENTER]]), /~35m/);
});

test("a repo without history gives no estimate, and one without tickets says so", () => {
  const nothing = { processes: [], now: NOW, headOf: () => null };
  const root = checkout({ "new/issues/01-t.md": ticket("new-01"), ".ticket-sync-state.json": "{}" });
  assert.match(
    leadStatus(root, { ...nothing, processes: [{ command: IMPLEMENTER, elapsed: MINUTE }] }),
    /^new\/01-t: implementing for 1m; to a passed review: no finished runs to estimate from$/m,
  );
  assert.match(leadStatus(checkout({}), nothing), /^no dispatched ticket is open$/m);
});

test("ps's elapsed times are read with and without hours and days", () => {
  assert.equal(elapsedOf("01:05"), 65_000);
  assert.equal(elapsedOf("02:00:01"), 7_201_000);
  assert.equal(elapsedOf("1-00:00:00"), 86_400_000);
  assert.throws(() => elapsedOf("ELAPSED"));
});

test("a directory left behind by a removed worktree does not fail the command", () => {
  const root = checkout({ [RECORD]: record("pass") });
  const leftover = join(checkout({}), "left");
  mkdirSync(leftover);
  mkdirSync(join(root, ".scratch/new/issues"), { recursive: true });
  writeFileSync(join(root, ".scratch/new/issues/01-t.md"), ticket("new-01", { worktree: leftover }));
  execFileSync("git", ["init", "-q", root]);
  const script = fileURLToPath(new URL("./lead-status.mjs", import.meta.url));
  const report = execFileSync("node", [script, root], { encoding: "utf8" });
  assert.match(report, /^new\/01-t: review passed, waiting for acceptance$/m);
});
