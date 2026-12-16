#!/usr/bin/env node
/**
 * Y-04-T17: changelog of a mobile release from the commit subjects between two mobile tags.
 *
 *   node mobile/scripts/changelog.mjs                         # previous mobile tag → HEAD
 *   node mobile/scripts/changelog.mjs --to mobile-v1.2.0      # previous tag before it → that tag
 *   node mobile/scripts/changelog.mjs --from mobile-v1.1.0 --to mobile-v1.2.0
 *   node mobile/scripts/changelog.mjs --format ids            # one task id per line
 *
 * Only commits whose subject starts with Phase 7 task ids (`Y-0n-Tnn: …`, several ids joined by
 * commas) are listed, grouped by deliverable; other commits are counted, not listed. Tags are
 * `mobile-vX.Y.Z` (semantic versions, compared numerically). Node standard library only.
 */
import { execFileSync } from "node:child_process";
import { pathToFileURL } from "node:url";

const TAG_RE = /^mobile-v(\d+)\.(\d+)\.(\d+)$/;
const SUBJECT_RE = /^((?:Y-0[1-4]-T\d{2}(?:\s*,\s*)?)+):\s*(.+)$/;
const DELIVERABLES = {
  "Y-01": "Mobile foundation",
  "Y-02": "Organisation-owner app",
  "Y-03": "Employee app",
  "Y-04": "Store release & maintenance",
};

/** @param {string} tag */
export function parseTag(tag) {
  const m = TAG_RE.exec(tag);
  return m ? [Number(m[1]), Number(m[2]), Number(m[3])] : null;
}

/** @param {string} a @param {string} b */
export function compareTags(a, b) {
  const x = parseTag(a);
  const y = parseTag(b);
  if (!x || !y) throw new Error(`not a mobile tag: ${!x ? a : b}`);
  for (let i = 0; i < 3; i += 1) {
    if (x[i] !== y[i]) return x[i] - y[i];
  }
  return 0;
}

/**
 * The tag a release starts from: the highest mobile tag lower than `to` (or than every tag when
 * `to` is not a tag, e.g. HEAD). Null for the first release.
 * @param {string[]} tags @param {string} to
 */
export function previousTag(tags, to) {
  const valid = tags.filter((t) => parseTag(t)).sort(compareTags);
  const lower = parseTag(to) ? valid.filter((t) => compareTags(t, to) < 0) : valid;
  return lower.length ? lower[lower.length - 1] : null;
}

/** @param {string[]} subjects */
export function parseSubjects(subjects) {
  /** @type {Map<string, {ids: string[], title: string}[]>} */
  const groups = new Map();
  let other = 0;
  for (const subject of subjects) {
    const m = SUBJECT_RE.exec(subject.trim());
    if (!m) {
      other += 1;
      continue;
    }
    const ids = m[1]
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    const deliverable = ids[0].slice(0, 4);
    if (!groups.has(deliverable)) groups.set(deliverable, []);
    groups.get(deliverable).push({ ids, title: m[2].trim() });
  }
  return { groups, other };
}

/**
 * @param {{groups: Map<string, {ids: string[], title: string}[]>, other: number}} parsed
 * @param {{from: string | null, to: string, format?: string}} range
 */
export function render(parsed, range) {
  const keys = [...parsed.groups.keys()].sort();
  if (range.format === "ids") {
    const ids = keys.flatMap((k) => parsed.groups.get(k).flatMap((e) => e.ids));
    return [...new Set(ids)].sort().join("\n") + (ids.length ? "\n" : "");
  }
  const title = parseTag(range.to) ? range.to.replace("mobile-v", "") : range.to;
  const lines = [`## Numo9 mobile ${title}`, ""];
  lines.push(range.from ? `Changes since ${range.from}.` : "First release.", "");
  for (const key of keys) {
    lines.push(`### ${key} · ${DELIVERABLES[key] ?? key}`, "");
    for (const entry of parsed.groups.get(key)) {
      lines.push(`- ${entry.ids.join(", ")}: ${entry.title}`);
    }
    lines.push("");
  }
  if (!keys.length) lines.push("No Phase 7 task commits in this range.", "");
  if (parsed.other) lines.push(`(${parsed.other} other commit(s) not listed.)`, "");
  return lines.join("\n");
}

function git(args, cwd) {
  return execFileSync("git", args, { cwd, encoding: "utf8" }).trim();
}

/** @param {string[]} argv @param {string} [cwd] */
export function changelog(argv, cwd = process.cwd()) {
  const opt = (name) => {
    const i = argv.indexOf(name);
    return i >= 0 ? argv[i + 1] : undefined;
  };
  const to = opt("--to") ?? "HEAD";
  const tags = git(["tag", "--list", "mobile-v*"], cwd).split("\n").filter(Boolean);
  const from = opt("--from") ?? previousTag(tags, to);
  const range = from ? `${from}..${to}` : to;
  const out = git(["log", "--no-merges", "--format=%s", range], cwd);
  const subjects = out ? out.split("\n").reverse() : [];
  return render(parseSubjects(subjects), { from, to, format: opt("--format") });
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) {
  process.stdout.write(changelog(process.argv.slice(2)));
}
