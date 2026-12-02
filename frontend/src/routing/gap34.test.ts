import { resolveRedirect, type Redirect } from "./redirects";

/**
 * I-01-T22 — @gap-34 (xero_teardown §5.10: `/FixedAssets` is a hard 404 and the module lives
 * only behind a start-date wall). Fixed assets is `/o/:org/accounting/fixed-assets`, and every
 * legacy-style URL of it redirects there — never a 404. The browser half (fresh organisation →
 * open the module → add an asset with no setup) is e2e/gap-34.spec.ts.
 */
const r = (location: string, status: 301 | 307): Redirect => ({ location, status });
const REGISTER = "/o/acme/accounting/fixed-assets";

describe("@gap-34 fixed-asset URLs", () => {
  it("the register is canonical", () => {
    expect(resolveRedirect(REGISTER)).toBeNull();
  });

  it.each<[string, Redirect]>([
    ["/o/acme/fixed-assets", r(REGISTER, 301)],
    ["/o/acme/FixedAssets", r(REGISTER, 301)],
    ["/o/acme/FixedAssets/", r(REGISTER, 301)],
    ["/o/acme/fixedassets/default.aspx", r(REGISTER, 301)],
    ["/o/acme/assets", r(REGISTER, 301)],
    ["/o/acme/Accounting/Fixed-Assets", r(REGISTER, 301)],
    ["/o/acme/fixed-asets", r(REGISTER, 307)], // typo
  ])("%s → the register", (path, expected) => {
    expect(resolveRedirect(path)).toEqual(expected);
  });

  it.each(["/fixed-assets", "/FixedAssets", "/fixedassets/register", "/asset-register"])(
    "legacy %s goes to the current organisation's register (or Home without one)",
    (path) => {
      expect(resolveRedirect(path, { currentOrg: "acme" })).toEqual(r(REGISTER, 307));
      expect(resolveRedirect(path)).toEqual(r("/", 307));
    },
  );
});
