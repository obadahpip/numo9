import { KEY_PAGES, searchPages, SITE_PAGES } from "./pages";

const label = (page: { label: { defaultMessage: string } }) => page.label.defaultMessage;

describe("404 search (Q-01-T20)", () => {
  it("finds pages by label or keyword, accents and case ignored", () => {
    expect(searchPages("Payroll", label).map((p) => p.path)).toEqual(["/products/payroll"]);
    expect(searchPages("tarifs", label).map((p) => p.path)).toEqual(["/pricing"]);
    expect(searchPages("DÉMO", label).map((p) => p.path)).toEqual(["/demo"]);
    expect(searchPages("   ", label)).toEqual([]);
    expect(searchPages("zzz", label)).toEqual([]);
  });

  it("six key links, all known pages", () => {
    expect(KEY_PAGES).toHaveLength(6);
    for (const path of KEY_PAGES) expect(SITE_PAGES.some((p) => p.path === path)).toBe(true);
  });
});
