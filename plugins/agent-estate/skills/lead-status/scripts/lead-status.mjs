#!/usr/bin/env node
// Print where each ticket a lead dispatched stands, and about how long it still needs.
//
//   node lead-status.mjs [repo]
//
// Covers every ticket and integration ticket under the main checkout's .scratch/ whose
// `Dispatch:` names a run and whose `Status:` is not resolved or wontfix, whichever lead
// dispatched it. [repo] is any directory of the repo, the current one by default. Writes
// nothing. Exits 1 with git's or ps's error when either fails.
//
// Times are wall clock, as `middle (lower quartile–upper quartile)`, taken from the runs
// that finished in this repo. They end at a passed review: the lead's acceptance, the
// batch's integration and the pull request come after. "overdue" means the run has
// already taken longer than every finished run of its kind, so only the steps after it are
// counted. pi's logs carry no such timestamps, so runs under pi are reported but never measured.
import { execFileSync } from "node:child_process";
import { existsSync, readdirSync, readFileSync, realpathSync, statSync } from "node:fs";
import { basename, dirname, join } from "node:path";
import process from "node:process";
import { fileURLToPath } from "node:url";

const MINUTE = 60_000;
const LOWER = 0.25;
const MIDDLE = 0.5;
const UPPER = 0.75;
// Fewer finished runs than this say too little about their kind on their own.
const ENOUGH_RUNS = 3;

/** The value of `text`'s first `<name>:` line, "" when it has none. */
function field(text, name) {
  return text.match(new RegExp(`^${name}:[ \\t]*(.*)$`, "m"))?.[1].trim() ?? "";
}

/** The files in `dir` whose names `pattern` matches, as paths in number order; none when `dir` does not exist. */
function filesIn(dir, pattern) {
  if (!existsSync(dir)) return [];
  return readdirSync(dir)
    .filter((name) => pattern.test(name))
    .sort((a, b) => a.localeCompare(b, "en", { numeric: true }))
    .map((name) => join(dir, name));
}

/** The files .scratch/<any feature>/<sub>/<a name `pattern` matches>. */
function scratchFiles(scratch, sub, pattern) {
  if (!existsSync(scratch)) return [];
  return readdirSync(scratch, { withFileTypes: true })
    .filter((entry) => entry.isDirectory())
    .flatMap((entry) => filesIn(join(scratch, entry.name, sub), pattern));
}

/** Whether two shas, either of them possibly abbreviated, name one commit. */
function sameCommit(a, b) {
  return Boolean(a && b) && (a.startsWith(b) || b.startsWith(a));
}

/** The first sha in `text`, abbreviated or full; undefined when it has none. */
function shaIn(text) {
  return text.match(/\b[0-9a-f]{7,40}\b/)?.[0];
}

/** Every dispatched ticket, finished ones included: their runs are the history. */
function dispatchedTickets(scratch) {
  const read = (integration) => (path) => {
    const text = readFileSync(path, "utf8");
    // The worktree's path may hold spaces; the branch and the session id cannot.
    const [, branch, worktree, session] = field(text, "Dispatch").match(/^(\S+)\s+(.+)\s+(\S+)$/) ?? [];
    const id = `${basename(dirname(dirname(path)))}/${basename(path, ".md")}`;
    const [status, accepted] = [field(text, "Status"), field(text, "Accepted")];
    return { id, integration, branch, worktree, session, status, accepted, written: statSync(path).mtimeMs };
  };
  return [
    ...scratchFiles(scratch, "issues", /\.md$/).map(read(false)),
    ...scratchFiles(scratch, "batches", /\.md$/).map(read(true)),
  ].filter((ticket) => ticket.session);
}

/**
 * The launches a stream-json log holds, oldest first: a resumed session appends to its
 * log. `cwd` is the directory the session started in; `end` is null for a launch that has not
 * finished, was cut off, or ended in an error. Empty for a log without Claude Code's timestamps (pi's).
 */
function launches(path) {
  // Logs reach 70 MB, so only the lines that mark a launch's start or end are parsed. The
  // same text inside a tool's output has its quotes escaped and does not match.
  const log = readFileSync(path);
  const starts = new Set();
  for (const mark of ['"hook_event":"SessionStart"', '"subtype":"init"', '"type":"result"']) {
    for (let at = log.indexOf(mark); at >= 0; at = log.indexOf(mark, at + mark.length)) {
      starts.add(log.lastIndexOf("\n", at) + 1);
    }
  }
  const found = [];
  let current = null;
  for (const start of [...starts].sort((a, b) => a - b)) {
    const newline = log.indexOf("\n", start);
    if (newline < 0) break; // still being written
    let event;
    try {
      event = JSON.parse(log.toString("utf8", start, newline));
    } catch {
      continue; // a line cut off by a kill, with the next launch's first event on its end
    }
    const time = Date.parse(event.written_at);
    if (Number.isNaN(time)) continue;
    // One launch fires several SessionStart hooks before its init. A compaction fires them
    // too, and a background task waking the session repeats the init; neither is a launch.
    const launching = /^SessionStart:(startup|resume)$/.test(event.hook_name ?? "");
    if (!current || (launching && current.cwd)) found.push((current = { start: time, end: null, cwd: null }));
    if (event.subtype === "init") {
      current.cwd ??= event.cwd;
      current.end = null; // woken: not finished after all
    }
    if (event.type === "result") current.end = event.is_error ? null : time;
  }
  return found;
}

/** The `q` quantile of `numbers`, interpolated; null when there are none. */
function quantile(numbers, q) {
  if (numbers.length === 0) return null;
  const sorted = [...numbers].sort((a, b) => a - b);
  const at = (sorted.length - 1) * q;
  const below = Math.floor(at);
  return sorted[below] + (sorted[Math.min(below + 1, sorted.length - 1)] - sorted[below]) * (at - below);
}

/**
 * What the finished runs say about the time a ticket still needs.
 *
 * `runs` are finished steps as { step, integration, took }, `step` being "build" (all an implementer
 * ran before the first review), "fix" (one launch after it) or "review"; `rounds` are accepted
 * tickets as { integration, reviews }, the number of reviews each took. Every method returns a
 * function from a quantile to milliseconds, or to null without history, but `overdue`, a boolean.
 */
function history(runs, rounds, integration) {
  // Integrations run differently from tickets, so they are only mixed when one kind has too few.
  const pick = (all) => {
    const own = all.filter((one) => one.integration === integration);
    return own.length >= ENOUGH_RUNS ? own : all;
  };
  const took = (step) => pick(runs.filter((run) => run.step === step)).map((run) => run.took);
  const sum = (...parts) => (q) => {
    const times = parts.map((part) => part(q));
    return times.includes(null) ? null : times.reduce((a, b) => a + b, 0);
  };
  const whole = (step) => (q) => quantile(took(step), q);
  /** The rounds of fixing and reviewing again that usually follow review number `n`. */
  const afterReview = (n) => (q) => {
    const more = pick(rounds.filter((one) => one.reviews >= n)).map((one) => one.reviews - n);
    const count = quantile(more, q) ?? 0;
    return count === 0 ? 0 : sum(whole("fix"), whole("review"))(q) * count;
  };
  const fromReview = (n) => sum(whole("review"), afterReview(n));
  return {
    /** From an implementer's first launch to a passed review. */
    fromStart: sum(whole("build"), fromReview(1)),
    /** From launching review number `n`. */
    fromReview,
    /** From launching the implementer on a fix, review number `n` being the next. */
    fromFix: (n) => sum(whole("fix"), fromReview(n)),
    afterReview,
    /** What a run of `step` that has already taken `elapsed` still needs: 0 when overdue. */
    rest: (step, elapsed) => (q) =>
      took(step).length === 0 ? null : (quantile(took(step).filter((t) => t > elapsed), q) ?? elapsed) - elapsed,
    overdue: (step, elapsed) => took(step).length > 0 && took(step).every((t) => t <= elapsed),
    sum,
  };
}

function minutes(ms) {
  const total = Math.round(ms / MINUTE);
  return total < 60 ? `${total}m` : `${Math.floor(total / 60)}h${String(total % 60).padStart(2, "0")}m`;
}

function spread(time) {
  if (time(MIDDLE) === null) return "no finished runs to estimate from";
  return `~${minutes(time(MIDDLE))} (${minutes(time(LOWER))}–${minutes(time(UPPER))})`;
}

/**
 * The report, as the header describes it. `main` is the main checkout, `processes` the running ones
 * as { command, elapsed }, with `elapsed` in milliseconds, `now` milliseconds since the epoch, and
 * `headOf` gives a worktree's head sha, or null when there is no such worktree any more.
 */
export function leadStatus(main, { processes, now, headOf }) {
  const scratch = join(main, ".scratch");
  const reviewDir = join(scratch, "reviews");
  const records = filesIn(reviewDir, /\.md$/).map((path) => ({ path, text: readFileSync(path, "utf8") }));
  // Only the program itself counts: the shell that launched it may quote the same line.
  const running = processes.filter(({ command }) => /^(\S*\/)?(claude|pi|node|g?timeout) /.test(command));
  /** How long the run whose command line `matches` accepts has been going; null when there is none. */
  const runningFor = (matches) => {
    const found = running.filter(({ command }) => matches(command)).map(({ elapsed }) => elapsed);
    return found.length > 0 ? Math.max(...found) : null;
  };

  const finished = (all) => all.filter((launch) => launch.end !== null);
  // `readAt` is when the round's review ended, null while it has not.
  const reviewLogs = filesIn(join(reviewDir, "logs"), /\.jsonl$/).map((path) => {
    const found = launches(path);
    // pi's logs have no timestamps: when one was last written is all there is to know.
    const readAt = found.length > 0 ? (finished(found).at(-1)?.end ?? null) : statSync(path).mtimeMs;
    const [, name, round] = basename(path).match(/^(.+)-r(\d+)/) ?? [];
    return { launches: found, record: name, round: Number(round), readAt };
  });
  const ownLogs = scratchFiles(scratch, "logs", /\.jsonl$/);
  const work = dispatchedTickets(scratch).map((ticket) => {
    const log = ownLogs.find((path) => basename(path) === `${ticket.branch}.jsonl`);
    const own = log ? launches(log) : [];
    // A review is matched to its ticket by the worktree it ran in, since an integration takes over
    // the record of a ticket it merged and goes on counting that record's rounds.
    const reviews = reviewLogs
      .flatMap((one) => one.launches)
      .filter((launch) => launch.cwd === ticket.worktree)
      .sort((a, b) => a.start - b.start);
    const firstReview = reviews[0]?.start ?? Infinity;
    return {
      ticket,
      reviews,
      // An implementer that stopped on a challenge or was cut off builds over several launches.
      building: own.filter((launch) => launch.start < firstReview),
      fixing: own.filter((launch) => launch.start >= firstReview),
    };
  });

  const took = ({ start, end }) => end - start;
  const total = (all) => finished(all).reduce((sum, launch) => sum + took(launch), 0);
  const runs = work.flatMap(({ ticket: { integration }, building, fixing, reviews }) => {
    const built = reviews.length > 0 && building.length > 0 && finished(building).length === building.length;
    return [
      ...(built ? [{ step: "build", integration, took: total(building) }] : []),
      ...finished(fixing).map((launch) => ({ step: "fix", integration, took: took(launch) })),
      ...finished(reviews).map((launch) => ({ step: "review", integration, took: took(launch) })),
    ];
  });
  const rounds = work
    .filter(({ ticket, reviews }) => ticket.accepted.startsWith("yes") && finished(reviews).length > 0)
    .map(({ ticket, reviews }) => ({ integration: ticket.integration, reviews: finished(reviews).length }));

  /**
   * What the ticket is doing, and `time`, what it still needs to a passed review: absent once
   * it has one or while it waits on an answer.
   */
  const standing = ({ ticket, building, reviews }) => {
    const past = history(runs, rounds, ticket.integration);
    // A batch integrated twice can leave two records naming its branch; the later one is at work.
    const record = records.findLast(({ text }) => field(text, "Branch") === ticket.branch);
    const ofRecord = (log) => record && log.record === basename(record.path, ".md");
    const read = reviewLogs.filter((log) => ofRecord(log) && log.readAt !== null);
    const untimed = read.filter((log) => log.launches.length === 0);
    const reviewed = finished(reviews).length + untimed.length;

    /** `before` is what the step took in earlier launches. */
    const live = (step, elapsed, doing, after, before = 0) => {
      const late = past.overdue(step, before + elapsed) ? ", overdue" : "";
      return {
        state: `${doing} for ${minutes(elapsed)}${late}`,
        time: past.sum(past.rest(step, before + elapsed), after),
      };
    };
    // Launches of before the running process. Its own may already have a result, and wait on a
    // background task; ps counts whole seconds, so its start is only known roughly.
    const earlier = (all, elapsed) => all.filter((launch) => launch.start < now - elapsed - MINUTE);

    const implementing = runningFor((command) => command.includes(ticket.session));
    if (implementing !== null) {
      if (reviewed > 0) return live("fix", implementing, "fixing", past.fromReview(reviewed + 1));
      const doing = ticket.integration ? "integrating" : "implementing";
      return live("build", implementing, doing, past.fromReview(1), total(earlier(building, implementing)));
    }
    const reads = (role) => (command) => command.includes(`cross-review ${role}${record?.path}`);
    const reviewing = runningFor(reads(""));
    if (reviewing !== null) {
      const before = untimed.filter((log) => log.readAt < now - reviewing).length;
      const n = finished(earlier(reviews, reviewing)).length + before + 1;
      return live("review", reviewing, `in review ${n}`, past.afterReview(n));
    }
    const auditing = runningFor(reads("audit "));
    if (auditing !== null) {
      return live("review", auditing, "in security audit", past.afterReview(Math.max(1, reviewed)));
    }

    const restOfBuild = past.sum(past.rest("build", total(building)), past.fromReview(1));
    const toFix = reviewed > 0 ? past.fromFix(reviewed + 1) : restOfBuild;
    if (ticket.status === "needs-info") return { state: "stopped: needs-info, which has to be answered first" };
    const accepted = { state: "accepted, on its way into the batch" };
    if (!record) {
      // The batch's integration has taken over an accepted ticket's record.
      if (ticket.accepted.startsWith("yes")) return accepted;
      return { state: "stopped before opening its review record", time: toFix };
    }

    const [verdict, audit] = [field(record.text, "Verdict"), field(record.text, "Audit")];
    const reviewedSha = shaIn(field(record.text, "Head"));
    // The implementer opens a round when it is done, so one without a finished review awaits it.
    const opened = Math.max(1, ...[...record.text.matchAll(/^## Round (\d+)/gm)].map((round) => Number(round[1])));
    const unread = read.length > 0 && opened > Math.max(...read.map((log) => log.round));
    if (unread || verdict.startsWith("requested")) {
      return { state: "waiting for its reviewer", time: past.fromReview(reviewed + 1) };
    }
    if (verdict.startsWith("blocked") || audit.startsWith("blocked")) {
      return { state: "stopped: review blocked, which the user has to settle" };
    }
    if (audit && !sameCommit(shaIn(audit), reviewedSha)) {
      return { state: "waiting for its auditor", time: past.fromReview(Math.max(1, reviewed)) };
    }
    if (verdict.startsWith("findings") || audit.startsWith("findings")) {
      return { state: "stopped: findings to adjudicate", time: toFix };
    }
    const head = headOf(ticket.worktree);
    if (head !== null && !sameCommit(head, reviewedSha)) {
      return { state: "stopped with commits no review round covers", time: toFix };
    }
    if (ticket.accepted.startsWith("yes") && sameCommit(shaIn(ticket.accepted), reviewedSha)) return accepted;
    // `Accepted: no` outlives the fix. Only the lead writes the ticket after a passed review, so a
    // ticket older than the last review was refused before it.
    const refused = ticket.accepted.startsWith("no ") && ticket.written > Math.max(0, ...read.map((log) => log.readAt));
    if (refused) return { state: "stopped: failed acceptance", time: toFix };
    return { state: "review passed, waiting for acceptance" };
  };

  const open = work.filter(({ ticket }) => !["resolved", "wontfix"].includes(ticket.status));
  const lines = open.map((one) => {
    const { state, time } = standing(one);
    return `${one.ticket.id}: ${state}${time ? `; to a passed review: ${spread(time)}` : ""}`;
  });
  if (lines.length === 0) lines.push("no dispatched ticket is open");
  const count = (step) => runs.filter((run) => run.step === step).length;
  const counts = `${count("build")} builds, ${count("fix")} fixes and ${count("review")} reviews`;
  return [
    ...lines,
    "",
    `a ticket not dispatched yet, launch to passed review: ${spread(history(runs, rounds, false).fromStart)}`,
    `an integration not dispatched yet, the same: ${spread(history(runs, rounds, true).fromStart)}`,
    `from ${counts} finished in this repo`,
  ].join("\n");
}

/** The milliseconds in ps's elapsed time, [[days-]hours:]minutes:seconds. */
export function elapsedOf(etime) {
  const [, days, hours, mins, seconds] = etime.match(/^(?:(?:(\d+)-)?(\d+):)?(\d+):(\d+)$/) ?? [];
  if (seconds === undefined) throw new Error(`ps gave an elapsed time of ${JSON.stringify(etime)}`);
  return (((Number(days ?? 0) * 24 + Number(hours ?? 0)) * 60 + Number(mins)) * 60 + Number(seconds)) * 1000;
}

function main(argv) {
  if (argv.length > 1) {
    console.error("usage: lead-status.mjs [repo]");
    return 2;
  }
  const git = (dir, ...args) => execFileSync("git", ["-C", dir, ...args], { encoding: "utf8", stdio: "pipe" }).trim();
  const headOf = (worktree) => {
    try {
      return git(worktree, "rev-parse", "HEAD");
    } catch (error) {
      if (typeof error.status !== "number") throw error; // git did not run at all
      return null; // removed, or a directory left behind that is no worktree
    }
  };
  try {
    const checkout = dirname(git(argv[0] ?? ".", "rev-parse", "--path-format=absolute", "--git-common-dir"));
    const listing = execFileSync("ps", ["-A", "-ww", "-o", "etime=", "-o", "args="], {
      encoding: "utf8",
      maxBuffer: 1 << 28,
    });
    const processes = listing.split("\n").flatMap((line) => {
      const [, etime, command] = line.match(/^\s*(\S+)\s+(.*)$/) ?? [];
      return command ? [{ command, elapsed: elapsedOf(etime) }] : [];
    });
    console.log(leadStatus(checkout, { processes, now: Date.now(), headOf }));
    return 0;
  } catch (error) {
    console.error(`lead-status: ${error.message}`);
    return 1;
  }
}

// node leaves argv[1] unresolved and may set it to a non-file (`node -e ... arg`).
const invoked = process.argv[1];
if (invoked && existsSync(invoked) && fileURLToPath(import.meta.url) === realpathSync(invoked)) {
  process.exitCode = main(process.argv.slice(2));
}
