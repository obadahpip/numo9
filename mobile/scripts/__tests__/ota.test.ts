// Y-04-T18: scripts/ota.mjs run as an operator would (node child process), with a fake eas-cli
// that records its arguments — dry run by default, the native-fingerprint guard, ADR-0025 rules.
import { spawnSync } from "node:child_process";
import { chmodSync, existsSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const script = join(__dirname, "..", "ota.mjs");
const version = (require("../../package.json") as { version: string }).version;
const GROUP = "6f1c2a3b-4d5e-4f60-8a7b-9c0d1e2f3a4b";
const SAME = ["--current-fingerprint", "abc123", "--released-fingerprint", "abc123"];

function run(...args: string[]) {
  const dir = mkdtempSync(join(tmpdir(), "ota-"));
  const calls = join(dir, "calls.txt");
  const eas = join(dir, "eas");
  writeFileSync(eas, `#!/bin/sh\nprintf '%s|' "$@" >> "${calls}"\necho >> "${calls}"\n`);
  chmodSync(eas, 0o755);
  const result = spawnSync(process.execPath, [script, ...args], {
    encoding: "utf8",
    env: { ...process.env, EAS_BIN: eas },
  });
  const ran = existsSync(calls)
    ? readFileSync(calls, "utf8")
        .trim()
        .split("\n")
        .map((line) => line.split("|").filter(Boolean))
    : [];
  return { code: result.status, out: result.stdout, err: result.stderr, ran };
}

describe("publish", () => {
  test("dry run by default: prints the command, runs nothing", () => {
    const r = run("publish", "--channel", "preview", "--message", "Y-02-T12: fix Overdue filter");
    expect(r.code).toBe(0);
    expect(r.out).toContain(
      '/eas update --channel preview --environment preview --message "Y-02-T12: fix Overdue filter" --non-interactive',
    );
    expect(r.out).toContain("[dry run] ");
    expect(r.out).toContain("nothing was published");
    expect(r.ran).toEqual([]);
  });

  test("production starts at 10 % when the native fingerprint is unchanged", () => {
    const r = run(
      "publish",
      "--channel",
      "production",
      "--message",
      "Y-02-T12: fix",
      ...SAME,
      "--execute",
    );
    expect(r.code).toBe(0);
    expect(r.ran).toEqual([
      [
        "update",
        "--channel",
        "production",
        "--environment",
        "production",
        "--message",
        "Y-02-T12: fix",
        "--rollout-percentage",
        "10",
        "--non-interactive",
      ],
    ]);
  });

  test("refuses when native code or config changed since the release tag — even with --execute", () => {
    const r = run(
      "publish",
      "--channel",
      "production",
      "--message",
      "Y-02-T12: fix",
      "--current-fingerprint",
      "1111111111111111",
      "--released-fingerprint",
      "2222222222222222",
      "--execute",
    );
    expect(r.code).toBe(1);
    expect(r.err).toContain(`native code or config changed since mobile-v${version}`);
    expect(r.err).toContain("ship a new store version");
    expect(r.ran).toEqual([]);
  });

  test("production never starts above 10 %; preview has no percentage", () => {
    const high = run(
      "publish",
      "--channel",
      "production",
      "--message",
      "Y-02-T12: x",
      ...SAME,
      "--percent",
      "50",
    );
    expect(high.code).toBe(1);
    expect(high.err).toContain("from 1 to 10");
    const preview = run(
      "publish",
      "--channel",
      "preview",
      "--message",
      "Y-02-T12: x",
      "--percent",
      "10",
    );
    expect(preview.code).toBe(1);
  });

  test("the message names the task; the channel is one of the EAS profiles", () => {
    expect(run("publish", "--channel", "preview", "--message", "quick fix").err).toContain(
      "must name the task",
    );
    expect(run("publish", "--channel", "staging", "--message", "Y-02-T12: x").err).toContain(
      "--channel must be one of development, preview, production",
    );
  });
});

describe("rollout and rollback", () => {
  test("raise a production update to 100 %", () => {
    const r = run("rollout", "--group", GROUP, "--percent", "100", "--execute");
    expect(r.code).toBe(0);
    expect(r.ran).toEqual([
      ["update:edit", GROUP, "--rollout-percentage", "100", "--non-interactive"],
    ]);
    expect(run("rollout", "--group", "not-an-id", "--percent", "100").code).toBe(1);
    expect(run("rollout", "--group", GROUP, "--percent", "0").code).toBe(1);
    expect(run("rollout", "--group", GROUP, "--percent", "101").code).toBe(1);
  });

  test("roll back by republishing the previous group (no fingerprint needed)", () => {
    const r = run(
      "rollback",
      "--channel",
      "production",
      "--group",
      GROUP,
      "--message",
      "crash",
      "--execute",
    );
    expect(r.code).toBe(0);
    expect(r.ran).toEqual([
      ["update:republish", "--group", GROUP, "--message", "crash", "--non-interactive"],
    ]);
  });

  test("or back to the embedded bundle of this runtime (= the app version)", () => {
    const r = run(
      "rollback",
      "--channel",
      "production",
      "--to-embedded",
      "--message",
      "bad update",
    );
    expect(r.code).toBe(0);
    expect(r.out).toContain(
      `/eas update:roll-back-to-embedded --branch production --runtime-version ${version} --message "bad update" --non-interactive`,
    );
    expect(r.ran).toEqual([]);
  });

  test("a rollback says why and names one target", () => {
    expect(run("rollback", "--channel", "production", "--group", GROUP).err).toContain("say why");
    expect(
      run(
        "rollback",
        "--channel",
        "production",
        "--group",
        GROUP,
        "--to-embedded",
        "--message",
        "x",
      ).code,
    ).toBe(1);
    expect(run("rollback", "--channel", "production", "--message", "x").code).toBe(1);
  });

  test("unknown actions and options are refused", () => {
    expect(run("promote").code).toBe(1);
    expect(run("rollout", "--group", GROUP, "--percent", "100", "--force").err).toContain(
      "unknown option --force",
    );
  });
});

test("ADR-0025 runtime config: one channel per EAS build profile, runtime version = app version", () => {
  const eas = JSON.parse(readFileSync(join(__dirname, "..", "..", "eas.json"), "utf8")) as {
    build: Record<string, { channel?: string; extends?: string }>;
  };
  for (const profile of ["development", "preview", "production"]) {
    expect(eas.build[profile]?.channel).toBe(profile);
  }
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const buildConfig = require("../../app.config").default as (ctx: { config: object }) => {
    runtimeVersion?: unknown;
    updates?: Record<string, unknown>;
  };
  const cfg = buildConfig({ config: {} });
  expect(cfg.runtimeVersion).toEqual({ policy: "appVersion" });
  expect(cfg.updates).toMatchObject({ checkAutomatically: "ON_LOAD", fallbackToCacheTimeout: 0 });
});
