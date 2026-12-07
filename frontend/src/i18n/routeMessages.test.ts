/** Per-route client catalogues (X-01-T10). */
import { gzipSync } from "node:zlib";

import { NextRequest } from "next/server";

import { middleware } from "@/middleware";
import { clientMessagesFor } from "@/web/clientMessages";

import en from "../../messages/en-CA.json";
import fr from "../../messages/fr-CA.json";
// @ts-expect-error — plain ESM build script, no type declarations
import * as script from "../../scripts/i18n-route-namespaces.mjs";
import routeFile from "./routeNamespaces.json";
import {
  messagesForPath,
  pickUnits,
  routeSplitEnabled,
  segmentForPath,
  unitsOf,
  type RouteFile,
} from "./routeMessages";

const file = routeFile as RouteFile;

describe("segment of a path", () => {
  it.each([
    ["/o/0a1b/sales/invoices/42", "o/sales/invoices"],
    ["/o/0a1b/sales/invoices", "o/sales/invoices"],
    ["/o/0a1b/sales", "o/sales"],
    ["/console/packages", "console/packages"],
    ["/account/security", "account/security"],
    ["/login", "login"],
  ])("%s → %s", (path, segment) => {
    expect(segmentForPath(path, file)).toBe(segment);
  });

  it("unknown paths have no segment (they get the whole catalogue)", () => {
    expect(segmentForPath("/nowhere/at/all", file)).toBeNull();
    expect(messagesForPath(en, "/nowhere", file)).toBe(en);
    expect(messagesForPath(en, null, file)).toBe(en);
  });
});

describe("units", () => {
  it("decode the same lists as the generator", () => {
    const decoded = script.decode(file) as Record<string, string[]>;
    for (const segment of ["o/sales/invoices", "login", "console/packages"]) {
      expect(unitsOf(segment, file)).toEqual(decoded[segment]);
    }
  });

  it("a page gets the units its components use, and not other modules'", () => {
    const units = unitsOf("o/sales/invoices", file);
    expect(units.some((u) => u.startsWith("sales."))).toBe(true);
    expect(units).toContain("common.brand"); // root layout metadata
    expect(unitsOf("login", file).some((u) => u.startsWith("payroll."))).toBe(false);
  });

  it("picks nested parts of the catalogue", () => {
    const all = {
      sales: { invoice: { title: "Invoice" }, quote: { t: "Q" } },
      common: { brand: "N9" },
    };
    expect(pickUnits(all, ["sales.invoice", "common.brand", "missing.unit"])).toEqual({
      sales: { invoice: { title: "Invoice" } },
      common: { brand: "N9" },
    });
  });
});

describe("budget: under 60 kB gzip per route and locale", () => {
  it("every segment of the current source", () => {
    const map = script.routeNamespaces() as Record<string, string[]>;
    for (const [segment, units] of Object.entries(map)) {
      for (const catalogue of [en, fr]) {
        const size = gzipSync(JSON.stringify(pickUnits(catalogue, units))).length;
        expect(size, `${segment}: ${size} bytes`).toBeLessThan(60 * 1024);
      }
    }
  });
});

describe("wiring", () => {
  it("the root layout sends an app page only its segment's messages in production", () => {
    const headers = { get: (name: string) => (name === "x-numo9-path" ? "/login" : null) };
    const sent = clientMessagesFor(fr, headers, true);
    expect(Object.keys(sent).length).toBeLessThan(Object.keys(fr).length);
    expect(clientMessagesFor(fr, headers, false)).toBe(fr);
  });

  it("splits in production only unless NUMO9_I18N_SPLIT says otherwise", () => {
    expect(routeSplitEnabled({ NODE_ENV: "production" })).toBe(true);
    expect(routeSplitEnabled({ NODE_ENV: "development" })).toBe(false);
    expect(routeSplitEnabled({ NODE_ENV: "development", NUMO9_I18N_SPLIT: "1" })).toBe(true);
  });

  it("the middleware passes the page path and drops a client-sent one", () => {
    const request = new NextRequest("http://localhost/o/0a1b/sales/invoices", {
      headers: { "x-numo9-path": "/login" },
    });
    expect(middleware(request).headers.get("x-middleware-request-x-numo9-path")).toBe(
      "/o/0a1b/sales/invoices",
    );
  });
});
