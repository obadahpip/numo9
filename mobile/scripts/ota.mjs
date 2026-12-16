#!/usr/bin/env node
/**
 * ota.mjs (Y-04-T18) — publish, roll out and roll back EAS Updates the ADR-0025 way.
 * DRY RUN BY DEFAULT: prints the eas-cli commands; add --execute to run them.
 *
 *   node scripts/ota.mjs publish  --channel preview    --message "Y-02-T12: fix Overdue filter"
 *   node scripts/ota.mjs publish  --channel production --message "Y-02-T12: …"   # starts at 10 %
 *   node scripts/ota.mjs rollout  --group <update-group-id> --percent 100
 *   node scripts/ota.mjs rollback --channel production --group <previous-group-id> --message "…"
 *   node scripts/ota.mjs rollback --channel production --to-embedded --message "…"
 *
 * Guards (the script refuses, exit 1, before any command):
 * - production publish: the native fingerprint (@expo/fingerprint) of this tree must equal the
 *   one of the release tag `mobile-v<package.json version>` — a native change (module, config
 *   plugin, permission, app.config native field) needs a store release, never an OTA update;
 * - production publish starts at ≤ 10 % (ADR-0025: 10 % → 100 % after ≥ 2 h of release health);
 * - publish messages name a task id (`Y-02-T12: …`); rollback messages say why;
 * - group ids look like ids; percentages are 1–100.
 *
 * Fingerprints: computed (`fingerprint fingerprint:generate` here, and in a temporary worktree of
 * the release tag after `pnpm install --frozen-lockfile`, exactly like the `ota` job of
 * .github/workflows/mobile-release.yml), or given with --current-fingerprint /
 * --released-fingerprint (e.g. the value the release job recorded).
 * eas-cli: `$EAS_BIN` (default `eas`; pin its version with EAS_CLI_VERSION, release runbook).
 */
import { execFileSync, spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const MOBILE = join(dirname(fileURLToPath(import.meta.url)), "..");
const REPO = join(MOBILE, "..");

export const PRODUCTION_START_PERCENT = 10;
const TASK_ID = /\b[A-Z]-\d{2}-T\d{2}\b/;
const GROUP_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const CHANNELS = ["development", "preview", "production"];

export class OtaRefused extends Error {}

function parseArgs(argv) {
  const [action, ...rest] = argv;
  const opts = { action, execute: false, toEmbedded: false };
  for (let i = 0; i < rest.length; i += 1) {
    const arg = rest[i];
    const value = () => {
      const next = rest[i + 1];
      if (next === undefined || next.startsWith("--")) throw new OtaRefused(`${arg} needs a value`);
      i += 1;
      return next;
    };
    switch (arg) {
      case "--execute":
        opts.execute = true;
        break;
      case "--to-embedded":
        opts.toEmbedded = true;
        break;
      case "--channel":
        opts.channel = value();
        break;
      case "--message":
        opts.message = value();
        break;
      case "--group":
        opts.group = value();
        break;
      case "--percent":
      case "--rollout":
        opts.percent = value();
        break;
      case "--current-fingerprint":
        opts.currentFingerprint = value();
        break;
      case "--released-fingerprint":
        opts.releasedFingerprint = value();
        break;
      default:
        throw new OtaRefused(`unknown option ${arg}`);
    }
  }
  return opts;
}

export function appVersion() {
  return JSON.parse(readFileSync(join(MOBILE, "package.json"), "utf8")).version;
}

function percentOf(raw, { max = 100 } = {}) {
  const n = Number(raw);
  if (!Number.isInteger(n) || n < 1 || n > max) {
    throw new OtaRefused(`rollout percentage must be a whole number from 1 to ${max} (got ${raw})`);
  }
  return n;
}

function channelOf(raw) {
  if (!CHANNELS.includes(raw)) {
    throw new OtaRefused(
      `--channel must be one of ${CHANNELS.join(", ")} (got ${raw ?? "nothing"})`,
    );
  }
  return raw;
}

/** The native fingerprint guard (ADR-0025: JavaScript and assets only). */
export function assertSameNativeFingerprint(current, released, tag) {
  if (!current || !released)
    throw new OtaRefused("native fingerprint unknown: refusing to publish");
  if (current !== released) {
    throw new OtaRefused(
      `native code or config changed since ${tag} (fingerprint ${released.slice(0, 12)} → ` +
        `${current.slice(0, 12)}): ship a new store version, not an OTA update`,
    );
  }
}

function fingerprintOf(mobileDir) {
  const out = execFileSync(
    join(mobileDir, "node_modules", ".bin", "fingerprint"),
    ["fingerprint:generate"],
    {
      cwd: mobileDir,
      encoding: "utf8",
      maxBuffer: 64 * 1024 * 1024,
    },
  );
  return JSON.parse(out).hash;
}

function releasedFingerprint(tag) {
  execFileSync("git", ["rev-parse", "--verify", `${tag}^{commit}`], { cwd: REPO, stdio: "ignore" });
  const dir = mkdtempSync(join(tmpdir(), "ota-release-"));
  try {
    execFileSync("git", ["worktree", "add", "--detach", dir, tag], { cwd: REPO, stdio: "ignore" });
    execFileSync("pnpm", ["install", "--frozen-lockfile", "--silent"], {
      cwd: dir,
      stdio: "inherit",
    });
    return fingerprintOf(join(dir, "mobile"));
  } finally {
    spawnSync("git", ["worktree", "remove", "--force", dir], { cwd: REPO, stdio: "ignore" });
    rmSync(dir, { recursive: true, force: true });
  }
}

/** The eas-cli commands for an action (after every guard). */
export function plan(opts, fingerprints = {}) {
  switch (opts.action) {
    case "publish": {
      const channel = channelOf(opts.channel);
      if (!opts.message || !TASK_ID.test(opts.message)) {
        throw new OtaRefused('--message must name the task, e.g. "Y-02-T12: fix Overdue filter"');
      }
      const args = [
        "update",
        "--channel",
        channel,
        "--environment",
        channel,
        "--message",
        opts.message,
      ];
      if (channel === "production") {
        const tag = `mobile-v${appVersion()}`;
        const current = opts.currentFingerprint ?? fingerprints.current?.();
        const released = opts.releasedFingerprint ?? fingerprints.released?.(tag);
        assertSameNativeFingerprint(current, released, tag);
        const percent = percentOf(opts.percent ?? PRODUCTION_START_PERCENT, {
          max: PRODUCTION_START_PERCENT,
        });
        args.push("--rollout-percentage", String(percent));
      } else if (opts.percent !== undefined) {
        throw new OtaRefused("only production updates are rolled out by percentage");
      }
      return [[...args, "--non-interactive"]];
    }
    case "rollout": {
      if (!opts.group || !GROUP_ID.test(opts.group))
        throw new OtaRefused("--group <update group id> is required");
      const percent = percentOf(opts.percent);
      return [
        ["update:edit", opts.group, "--rollout-percentage", String(percent), "--non-interactive"],
      ];
    }
    case "rollback": {
      const channel = channelOf(opts.channel);
      if (!opts.message?.trim())
        throw new OtaRefused("--message must say why (it is kept on the update)");
      if (opts.toEmbedded) {
        if (opts.group) throw new OtaRefused("use either --group or --to-embedded, not both");
        return [
          [
            "update:roll-back-to-embedded",
            "--branch",
            channel,
            "--runtime-version",
            appVersion(),
            "--message",
            opts.message,
            "--non-interactive",
          ],
        ];
      }
      if (!opts.group || !GROUP_ID.test(opts.group)) {
        throw new OtaRefused(
          "--group <the update group BEFORE the faulty one> or --to-embedded is required",
        );
      }
      return [
        ["update:republish", "--group", opts.group, "--message", opts.message, "--non-interactive"],
      ];
    }
    default:
      throw new OtaRefused(
        "action must be publish, rollout or rollback (see the header of scripts/ota.mjs)",
      );
  }
}

export function main(argv, { log = console.log, error = console.error } = {}) {
  let commands;
  let opts;
  try {
    opts = parseArgs(argv);
    commands = plan(opts, { current: () => fingerprintOf(MOBILE), released: releasedFingerprint });
  } catch (err) {
    if (err instanceof OtaRefused) {
      error(`ota: refused — ${err.message}`);
      return 1;
    }
    throw err;
  }
  const eas = process.env.EAS_BIN || "eas";
  for (const args of commands) {
    const shown = [eas, ...args.map((a) => (/[\s"']/.test(a) ? JSON.stringify(a) : a))].join(" ");
    if (!opts.execute) {
      log(`[dry run] ${shown}`);
      continue;
    }
    log(`$ ${shown}`);
    const result = spawnSync(eas, args, { cwd: MOBILE, stdio: "inherit" });
    if (result.status !== 0) {
      error(`ota: ${args[0]} failed (exit ${result.status ?? result.signal})`);
      return result.status ?? 1;
    }
  }
  if (!opts.execute) log("ota: dry run — nothing was published. Add --execute to run it.");
  else log("ota: done. Record the group id, time and approver in the release log.");
  return 0;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  process.exitCode = main(process.argv.slice(2));
}
