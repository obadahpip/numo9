// Y-02-T48 / Y-03-T28: run the accessibility audit (src/test/a11y.ts) on a whole screen of the real
// app (routes, providers, MSW) at 100 % and 200 % text size.
//
//   const findings = await auditScreen(CASE, { locale: "fr-CA", open: openOwner });
//   expect(findings).toEqual([]);
import { screen, waitFor } from "@testing-library/react-native";
import type { RequestHandler } from "msw";

import { auditA11y, formatFindings, headers, setFontScale } from "./a11y";
import { apiUrl, http, HttpResponse, server } from "./msw";
import type { RenderedApp } from "./shell";

export type Locale = "en-CA" | "fr-CA";

export interface ScreenCase {
  /** What the audit is about (the test's name). */
  name: string;
  url: string;
  /** The screen's API answers (on top of the shell's). */
  handlers?: () => readonly RequestHandler[];
  /** A testID shown only once the content (not a loading or error state) is on screen. */
  ready?: string;
  /** Before rendering (mocks, stores). */
  before?: () => void | Promise<void>;
  /** Leave the app mounted after the audit (a test inspects it further). */
  keepMounted?: boolean;
  /** After `ready`: open a sheet, type a search… so the audit covers it too. */
  then?: () => Promise<void>;
  /** The pathname the app must show (default: the url's path). */
  pathname?: string;
}

export type Opener = (
  url: string,
  handlers: readonly RequestHandler[],
  locale: Locale,
) => Promise<RenderedApp>;

export interface AuditResult {
  findings: string[];
  /** Requests no handler answered (the case's fixtures are incomplete). */
  unhandled: string[];
  /** Headings in the screen, then the native stack header's title (read as a heading too). */
  headings: string[];
}

/** The title of the top native stack header (iOS / Android announce it as the screen's heading). */
function nativeTitle(): string | null {
  const configs: { props: Record<string, unknown> }[] = [];
  const walk = (n: { type: string; props: Record<string, unknown>; children: unknown[] }) => {
    if (n.type === "RNSScreenStackHeaderConfig" && n.props.hidden !== true) configs.push(n);
    for (const c of n.children) if (typeof c !== "string") walk(c as typeof n);
  };
  if (screen.root) walk(screen.root as never);
  const title = configs.at(-1)?.props.title;
  return typeof title === "string" && title.trim() ? title.trim() : null;
}

/** Every request that reaches it is recorded and answered 404 (lowest priority: add it first). */
function catchAll(unhandled: string[]) {
  return http.all(apiUrl("/*"), ({ request }) => {
    const url = new URL(request.url);
    // Answered 404 on purpose by src/test/setup/60-shell-defaults.ts ("unknown": every tab).
    const shellDefault = /\/(my-permissions|entitlements)$/.test(url.pathname);
    if (!shellDefault) unhandled.push(`${request.method} ${url.pathname}`);
    return HttpResponse.json({ detail: "Not found.", code: "not_found" }, { status: 404 });
  });
}

export async function auditScreen(
  c: ScreenCase,
  { locale, open }: { locale: Locale; open: Opener },
): Promise<AuditResult> {
  const unhandled: string[] = [];
  server.use(catchAll(unhandled));
  await c.before?.();
  await setFontScale(1);
  const app = await open(c.url, c.handlers?.() ?? [], locale);
  const path = c.pathname ?? c.url.split("?")[0];
  await waitFor(() => expect(app.getPathname()).toBe(path), { timeout: 10_000 });
  if (c.ready) await screen.findByTestId(c.ready, {}, { timeout: 10_000 });
  await waitFor(
    () => expect(screen.queryAllByRole("progressbar", { busy: true } as never)).toHaveLength(0),
    { timeout: 10_000 },
  );
  await c.then?.();
  const findings = formatFindings(auditA11y(screen.root)).map((f) => `100 %: ${f}`);
  await setFontScale(2);
  findings.push(...formatFindings(auditA11y(screen.root)).map((f) => `200 %: ${f}`));
  const title = nativeTitle();
  const headings = [...headers(screen.root), ...(title ? [`(title) ${title}`] : [])];
  await setFontScale(1);
  if (!c.keepMounted) {
    // Unmount, then drop the cache: a query's gcTime (5 min in the invoice editor) must not keep
    // a timer alive after the test.
    await app.unmount();
    app.queryClient.clear();
  }
  return { findings: [...new Set(findings)], unhandled: [...new Set(unhandled)], headings };
}
