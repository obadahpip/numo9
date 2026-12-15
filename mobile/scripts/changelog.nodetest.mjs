// Y-04-T17: node --test mobile/scripts/changelog.nodetest.mjs (Node test runner, not Jest)
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";

import { changelog, compareTags, parseSubjects, previousTag } from "./changelog.mjs";

test("tags compare as semantic versions, not as text", () => {
  assert.ok(compareTags("mobile-v1.10.0", "mobile-v1.9.3") > 0);
  assert.equal(compareTags("mobile-v2.0.0", "mobile-v2.0.0"), 0);
  assert.throws(() => compareTags("v1.0.0", "mobile-v1.0.0"));
  const tags = ["mobile-v1.9.0", "mobile-v1.10.0", "mobile-v1.2.0", "web-v9.0.0"];
  assert.equal(previousTag(tags, "mobile-v1.10.0"), "mobile-v1.9.0");
  assert.equal(previousTag(tags, "HEAD"), "mobile-v1.10.0");
  assert.equal(previousTag(tags, "mobile-v1.2.0"), null);
});

test("only Y-task subjects are listed, grouped by deliverable; several ids per commit", () => {
  const parsed = parseSubjects([
    "Y-02-T12: invoices list",
    "Y-01-T05, Y-01-T06: theme and core components",
    "fix typo",
    "S-04-T09: alert rules",
    "Y-02-T13 invoice detail without colon",
  ]);
  assert.deepEqual([...parsed.groups.keys()].sort(), ["Y-01", "Y-02"]);
  assert.deepEqual(parsed.groups.get("Y-01")[0].ids, ["Y-01-T05", "Y-01-T06"]);
  assert.equal(parsed.other, 3);
});

test("changelog between two tags of a real repository", () => {
  const dir = mkdtempSync(join(tmpdir(), "changelog-"));
  const git = (...args) =>
    execFileSync("git", args, {
      cwd: dir,
      encoding: "utf8",
      env: {
        ...process.env,
        GIT_AUTHOR_NAME: "t",
        GIT_AUTHOR_EMAIL: "t@example.invalid",
        GIT_COMMITTER_NAME: "t",
        GIT_COMMITTER_EMAIL: "t@example.invalid",
      },
    });
  const commit = (subject) => {
    writeFileSync(join(dir, "f.txt"), subject);
    git("add", "f.txt");
    git("commit", "-q", "-m", subject);
  };
  try {
    git("init", "-q");
    commit("Y-01-T02: Expo project");
    git("tag", "mobile-v1.0.0");
    commit("Y-02-T12: invoices list");
    commit("chore: bump");
    commit("Y-04-T17, Y-04-T16: versioning");
    git("tag", "mobile-v1.1.0");
    commit("Y-03-T05: pay stubs");

    const text = changelog(["--to", "mobile-v1.1.0"], dir);
    assert.match(text, /^## Numo9 mobile 1\.1\.0/);
    assert.match(text, /Changes since mobile-v1\.0\.0\./);
    assert.match(text, /### Y-02 · Organisation-owner app\n\n- Y-02-T12: invoices list/);
    assert.match(text, /- Y-04-T17, Y-04-T16: versioning/);
    assert.doesNotMatch(text, /Y-01-T02|Y-03-T05/);
    assert.match(text, /\(1 other commit\(s\) not listed\.\)/);

    assert.equal(
      changelog(["--to", "mobile-v1.1.0", "--format", "ids"], dir),
      "Y-02-T12\nY-04-T16\nY-04-T17\n",
    );
    assert.match(changelog([], dir), /Changes since mobile-v1\.1\.0[\s\S]*Y-03-T05: pay stubs/);
    assert.match(changelog(["--to", "mobile-v1.0.0"], dir), /First release\.[\s\S]*Y-01-T02/);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});
