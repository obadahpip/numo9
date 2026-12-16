// Y-01-T36: mobile tenant-isolation sweep against a running server, through the app's own sign-in
// and API client. Docs: docs/mobile/tenant-sweep.md.
//
//   node --experimental-strip-types scripts/tenant-sweep.ts --fixture sweep.json [--out dir]
//   node --experimental-strip-types scripts/tenant-sweep.ts --fixture sweep.json --dry-run
//   node --experimental-strip-types scripts/tenant-sweep.ts --help
//
// Exit code: 0 = every isolation request answered 404 and no Org 2 data in Org 1's answers,
// 1 = leaks (listed), 2 = usage / fixture error.
import * as fs from "node:fs";
import { register } from "node:module";
import * as path from "node:path";
import { fileURLToPath } from "node:url";

import type { SweepFixture, SweepUser } from "./tenant-sweep/sweep.ts";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const MANIFEST = path.join(HERE, "../src/api/endpoints.manifest.json");

const HELP = `Mobile tenant-isolation sweep (Y-01-T36) — the app's API client against a running server.

Usage:
  node --experimental-strip-types scripts/tenant-sweep.ts --fixture <file.json> [options]

Options:
  --fixture <file>   Org 1 user, Org 2 ids (JSON; see docs/mobile/tenant-sweep.md)
  --base-url <url>   Override the fixture's baseUrl (e.g. https://staging.numo9.ca)
  --out <dir>        Write mobile-tenant-sweep.md / .json there (default: ./reports)
  --dry-run          Print the requests that would be sent; no network
  --help             This text

Passwords: "password" in the fixture, or "passwordEnv": "NAME" to read it from $NAME.
Exit code: 0 all refused, 1 leaks found, 2 usage or fixture error.`;

interface Args {
  fixture?: string;
  baseUrl?: string;
  out: string;
  dryRun: boolean;
  help: boolean;
}

export function parseArgs(argv: readonly string[]): Args {
  const args: Args = { out: "reports", dryRun: false, help: false };
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    const next = (): string => {
      const value = argv[++i];
      if (value === undefined) throw new Error(`${arg} needs a value`);
      return value;
    };
    if (arg === "--fixture") args.fixture = next();
    else if (arg === "--base-url") args.baseUrl = next();
    else if (arg === "--out") args.out = next();
    else if (arg === "--dry-run") args.dryRun = true;
    else if (arg === "--help" || arg === "-h") args.help = true;
    else throw new Error(`unknown argument ${String(arg)}`);
  }
  return args;
}

type RawUser = Partial<SweepUser> & { passwordEnv?: string };

function user(raw: RawUser | undefined, where: string): SweepUser {
  if (!raw?.email) throw new Error(`${where}.email is required`);
  const password = raw.passwordEnv ? process.env[raw.passwordEnv] : raw.password;
  if (!password) throw new Error(`${where}: no password (set "password" or "passwordEnv")`);
  return { email: raw.email, password, ...(raw.otp ? { otp: raw.otp } : {}) };
}

function readFixture(file: string, baseUrl: string | undefined, dryRun: boolean): SweepFixture {
  const raw = JSON.parse(fs.readFileSync(file, "utf8")) as {
    baseUrl?: string;
    attacker?: RawUser & { org?: string };
    victim?: SweepFixture["victim"];
    removedMember?: RawUser;
  };
  const url = baseUrl ?? raw.baseUrl;
  if (!url) throw new Error("baseUrl is required (fixture or --base-url)");
  if (!raw.attacker?.org || !raw.victim?.org) throw new Error("attacker.org and victim.org needed");
  const asUser = (u: RawUser | undefined, where: string): SweepUser =>
    dryRun ? { email: u?.email ?? where, password: "" } : user(u, where);
  return {
    baseUrl: url,
    attacker: { ...asUser(raw.attacker, "attacker"), org: raw.attacker.org },
    victim: { ...raw.victim, ids: raw.victim.ids ?? {} },
    ...(raw.removedMember ? { removedMember: asUser(raw.removedMember, "removedMember") } : {}),
  };
}

async function main(argv: readonly string[]): Promise<number> {
  let args: Args;
  try {
    args = parseArgs(argv);
  } catch (error) {
    console.error(String(error instanceof Error ? error.message : error));
    console.error(HELP);
    return 2;
  }
  if (args.help) {
    console.log(HELP);
    return 0;
  }
  if (!args.fixture) {
    console.error("--fixture is required\n");
    console.error(HELP);
    return 2;
  }
  // The app's modules (src/api, src/auth) need the @/ alias and Node shims of native modules.
  register("./tenant-sweep/loader.mjs", import.meta.url);
  const { parseManifest } = await import("./tenant-sweep/manifest.ts");
  const sweep = await import("./tenant-sweep/sweep.ts");
  const manifest = parseManifest(JSON.parse(fs.readFileSync(MANIFEST, "utf8")));
  let fixture: SweepFixture;
  try {
    fixture = readFixture(args.fixture, args.baseUrl, args.dryRun);
  } catch (error) {
    console.error(`fixture: ${error instanceof Error ? error.message : String(error)}`);
    return 2;
  }
  const missing = sweep.missingKinds(manifest, fixture);
  if (args.dryRun) {
    const steps = sweep.plan(manifest, fixture);
    for (const s of steps)
      console.log(`${s.who}\t${s.check}\t${s.method}\t${s.url}\t→ ${s.expected}`);
    console.log(`\n${steps.length} requests planned from ${manifest.endpoints.length} endpoints.`);
    if (missing.length > 0) console.log(`Fixture has no Org 2 id for: ${missing.join(", ")}`);
    return 0;
  }
  if (missing.length > 0) {
    console.error(`fixture: no Org 2 id for: ${missing.join(", ")}`);
    return 2;
  }
  const result = await sweep.runTenantSweep({ fixture, manifest, log: (l) => console.log(l) });
  fs.mkdirSync(args.out, { recursive: true });
  const md = path.join(args.out, "mobile-tenant-sweep.md");
  fs.writeFileSync(md, sweep.renderMarkdown(result, fixture.baseUrl));
  fs.writeFileSync(
    path.join(args.out, "mobile-tenant-sweep.json"),
    `${JSON.stringify({ baseUrl: fixture.baseUrl, ...result }, null, 2)}\n`,
  );
  console.log(
    `\n${result.isolation.refused}/${result.isolation.total} refused (${result.isolation.percent} %),` +
      ` ${result.failures.length} failing. Report: ${md}`,
  );
  return result.failures.length === 0 ? 0 : 1;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === path.resolve(process.argv[1])) {
  main(process.argv.slice(2)).then(
    (code) => process.exit(code),
    (error: unknown) => {
      console.error(error);
      process.exit(2);
    },
  );
}
