// Tests lead-status.mjs's report against scratch .scratch/ trees and logs.
// Run: node --test plugins/agent-estate/skills/lead-status/scripts/lead-status_test.mjs
import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { after, test } from "node:test";
import { leadStatus } from "./lead-status.mjs";

const MINUTE = 60_000;
const NOW = Date.parse("2026-12-26T12:00:00Z");
const roots = [];
after(() => roots.forEach((root) => rmSync(root, { recursive: true, force: true })));

/** A main checkout holding `files`, by path under .scratch/. */
function checkout(files) {
  const root = mkdtempSync(join(tmpdir(), "lead-status-test-"));
  roots.push(root);
  for (const [path, text] of Object.entries(files)) {
    mkdirSync(dirname(join(root, ".scratch", path)), { recursive: true });
    writeFileSync(join(root, ".scratch", path), text);
  }
  return root;
}

const ticket = (branch, { status = "claimed", accepted = "not yet" } = {}) =>
  `# T\n\nStatus: ${status}\nDispatch: ${branch} /wt/${branch} sid-${branch}\nAccepted: ${accepted}\n`;
const record = (branch, verdict, head = "abc") => `Branch: ${branch}\nHead: ${head}\nVerdict: ${verdict}\n`;

/** A log line written `ago` minutes before NOW. */
const event = (ago, fields) =>
  `${JSON.stringify({ ...fields, written_at: new Date(NOW - ago * MINUTE).toISOString() })}\n`;

/** A launch in `branch`'s worktree, begun `ago` minutes ago; without `took` it has not finished. */
function launch(branch, ago, took, { how = "startup", isError = false } = {}) {
  const hook = event(ago, { type: "system", hook_event: "SessionStart", hook_name: `SessionStart:${how}` });
  const init = event(ago, { type: "system", subtype: "init", cwd: `/wt/${branch}` });
  const end = took === undefined ? "" : event(ago - took, { type: "result", is_error: isError });
  return hook + hook + init + end;
}
const resume = (branch, ago, took) => launch(branch, ago, took, { how: "resume" });

/** Three accepted tickets: 40 minutes to build, 10 to review; the third took a 20-minute fix and a second review. */
function past() {
  const files = {};
  for (const n of [1, 2, 3]) {
    files[`old/issues/0${n}-t.md`] = ticket(`old-0${n}`, { status: "resolved", accepted: "yes (abc, 2026-12-01)" });
    files[`old/logs/old-0${n}.jsonl`] = launch(`old-0${n}`, 900, 40);
    files[`reviews/logs/0${n}-old-r1.jsonl`] = launch(`old-0${n}`, 800, 10);
  }
  files["old/logs/old-03.jsonl"] += resume("old-03", 700, 20);
  files["reviews/logs/03-old-r2.jsonl"] = launch("old-03", 600, 10);
  return files;
}

/** The report's line on new/01-t, given the files and processes of ticket new-01; ROOT in a command is the checkout. */
function lineFor(files, commands = [], head = "abc") {
  const root = checkout({ ...past(), "new/issues/01-t.md": ticket("new-01"), ...files });
  const report = leadStatus(root, {
    commands: commands.map((line) => line.replace("ROOT", root)),
    now: NOW,
    headOf: () => head,
  });
  return report.split("\n").find((line) => line.startsWith("new/01-t:"));
}
const IMPLEMENTER = "claude -p /lead implement x --session-id sid-new-01 --verbose";
const REVIEWER = "timeout -k 2m 45m claude -p /cross-review ROOT/.scratch/reviews/09-new.md --verbose";

test("a running implementer needs the rest of a usual build, then a review", () => {
  const line = lineFor({ "new/logs/new-01.jsonl": launch("new-01", 15) }, [IMPLEMENTER]);
  // 40 - 15 and a review of 10; at the upper quartile, half of a 30-minute further round too.
  assert.equal(line, "new/01-t: implementing for 15m; to a passed review: ~35m (35m–50m)");
});

test("a run longer than every finished one is overdue and counts only what follows", () => {
  const line = lineFor({ "new/logs/new-01.jsonl": launch("new-01", 50) }, [IMPLEMENTER]);
  assert.match(line, /implementing for 50m, overdue; to a passed review: ~10m/);
});

test("a resumed session's log times its latest launch", () => {
  const files = {
    "new/logs/new-01.jsonl": launch("new-01", 200, 40) + resume("new-01", 5),
    "reviews/logs/09-new-r1.jsonl": launch("new-01", 100, 10),
  };
  assert.match(lineFor(files, [IMPLEMENTER]), /implementer resumed, for 5m; to a passed review: ~25m/);
});

test("a compaction or a background task's wake is not another launch", () => {
  const compact = event(10, { type: "system", hook_event: "SessionStart", hook_name: "SessionStart:compact" });
  const wake =
    event(20, { type: "result", is_error: false }) + event(15, { type: "system", subtype: "init", cwd: "/wt/new-01" });
  const line = lineFor({ "new/logs/new-01.jsonl": launch("new-01", 30) + wake + compact }, [IMPLEMENTER]);
  assert.match(line, /implementing for 30m;/);
});

test("a running reviewer is found by its record", () => {
  const files = {
    "reviews/09-new.md": record("new-01", "requested"),
    "reviews/logs/09-new-r1.jsonl": launch("new-01", 4),
  };
  assert.match(lineFor(files, [REVIEWER]), /in review 1 for 4m; to a passed review: ~6m/);
});

test("a shell quoting a launch line is not a run", () => {
  const files = { "reviews/09-new.md": record("new-01", "pass") };
  const shells = [`/bin/bash -c ${REVIEWER}`, `/bin/bash -c ${IMPLEMENTER}`];
  assert.match(lineFor(files, shells), /review passed, waiting for acceptance$/);
});

test("with nothing running, the record and the ticket say what it waits for", () => {
  const reviewed = (verdict) => ({ "reviews/09-new.md": record("new-01", verdict) });
  const ticketed = (lines) => ({ "new/issues/01-t.md": ticket("new-01", lines) });
  assert.match(lineFor(reviewed("requested")), /waiting for its reviewer; .*~10m/);
  assert.match(lineFor(reviewed("findings")), /findings to adjudicate; .*~30m/);
  assert.match(lineFor(reviewed("pass"), [], "def"), /waiting for its reviewer/, "a pass for an earlier head");
  assert.match(lineFor(reviewed("blocked")), /review blocked, which the user has to settle$/);
  assert.match(lineFor({}), /stopped before opening its review record/);
  assert.match(lineFor(ticketed({ status: "needs-info" })), /needs-info, which has to be answered first$/);
  assert.match(lineFor(ticketed({ accepted: "no — see Comments" })), /failed acceptance; .*~30m/);
  assert.match(lineFor(ticketed({ accepted: "yes (abc, 2026-12-26)" })), /accepted, on its way into the batch$/);
});

test("runs that failed or were cut off are no measure of a run", () => {
  const files = {
    "old/logs/old-01.jsonl": launch("old-01", 900, 1, { isError: true }) + resume("old-01", 850),
    "new/logs/new-01.jsonl": launch("new-01", 15),
  };
  assert.match(lineFor(files, [IMPLEMENTER]), /~35m/);
});

test("a repo without history gives no estimate, and one without tickets says so", () => {
  const nothing = { commands: [], now: NOW, headOf: () => null };
  const root = checkout({ "new/issues/01-t.md": ticket("new-01"), ".ticket-sync-state.json": "{}" });
  assert.match(
    leadStatus(root, { ...nothing, commands: [IMPLEMENTER] }),
    /^new\/01-t: implementing since a moment ago; to a passed review: no finished runs to estimate from$/m,
  );
  assert.match(leadStatus(checkout({}), nothing), /^no dispatched ticket is open$/m);
});
