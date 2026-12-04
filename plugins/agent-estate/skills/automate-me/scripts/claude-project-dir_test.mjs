// Tests claude-project-dir.mjs's name derivation and its lookup in a scratch
// config directory. Run: node --test plugins/agent-estate/skills/automate-me/scripts/claude-project-dir_test.mjs
import assert from "node:assert/strict";
import { mkdir, mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after, test } from "node:test";
import { projectDir, projectDirName } from "./claude-project-dir.mjs";

// 251 characters, so its name is cut to 200 and gains a hash. "feo44x" is the
// base-36 absolute value of its 32-bit Java-style string hash (-931632369),
// computed outside this module, as Claude Code 2.1.296 names it.
const LONG = `/${"a".repeat(250)}`;
const LONG_NAME = `-${"a".repeat(199)}-feo44x`;

// The scratch config directories config() made, removed once every test has run.
const roots = [];
after(() => Promise.all(roots.map((root) => rm(root, { recursive: true, force: true }))));

/** A scratch Claude config directory holding projects/<name>/ for each name. */
async function config(...names) {
  const root = await mkdtemp(join(tmpdir(), "claude-project-dir-test-"));
  roots.push(root);
  for (const name of names) await mkdir(join(root, "projects", name), { recursive: true });
  return root;
}

// What the command line passes for a workspace argument: no session, no chosen name.
const lookup = (workspace, root) => projectDir(workspace, { config: root, sessionId: null, chosenName: null });

test("every character other than an ASCII letter or digit becomes -", () => {
  assert.equal(projectDirName("/home/u/my.repo_x/ü"), "-home-u-my-repo-x--");
});

test("a name of 200 characters is kept whole", () => {
  const workspace = `/${"a".repeat(199)}`;
  assert.equal(projectDirName(workspace), `-${"a".repeat(199)}`);
});

test("a longer name keeps its first 200 characters and gains the path's hash", () => {
  assert.equal(projectDirName(LONG), LONG_NAME);
});

test("the derived directory is found when it exists", async () => {
  const root = await config("-home-u-repo");
  assert.equal(lookup("/home/u/repo", root), join(root, "projects", "-home-u-repo"));
});

test("a missing short name has no fallback", async () => {
  const root = await config("-home-u-repo-other");
  assert.equal(lookup("/home/u/repo", root), null);
});

test("a long name whose hash differs falls back to the one directory with its first 200 characters", async () => {
  const other = `-${"a".repeat(199)}-otherhash`;
  const root = await config(other);
  assert.equal(lookup(LONG, root), join(root, "projects", other));
});

test("two directories sharing the first 200 characters give no answer", async () => {
  const root = await config(`-${"a".repeat(199)}-one`, `-${"a".repeat(199)}-two`);
  assert.equal(lookup(LONG, root), null);
});
