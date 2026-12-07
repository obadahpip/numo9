import { createTranslator } from "next-intl";

import { pseudoCatalog, type Catalog } from "./pseudo";
import { flatten, keyMatchers, keysInText } from "./screenshotKeys";

const english: Catalog = {
  sales: {
    title: "Invoices",
    due: "Due on {date}",
    overdue: "{count, plural, one {# invoice overdue} other {# invoices overdue}}",
    amountOnly: "{amount}",
  },
  shell: { save: "Save changes" },
};

describe("screenshot context: keys found on a page rendered in en-XA (X-01-T24)", () => {
  it("finds the messages a page shows, arguments filled in", () => {
    const t = createTranslator({ locale: "en-XA", messages: pseudoCatalog(english) });
    const page = [
      t("sales.title" as never),
      t("sales.due" as never, { date: "26 Oct 2026" } as never),
      t("sales.overdue" as never, { count: 3 } as never),
    ].join("\n");
    const matchers = keyMatchers(flatten(english as Record<string, unknown>));
    expect(matchers.map((m) => m.key)).not.toContain("sales.amountOnly"); // no letters of its own
    expect(keysInText(page, matchers).sort()).toEqual([
      "sales.due",
      "sales.overdue",
      "sales.title",
    ]);
  });

  it("does not match the plain English text", () => {
    const matchers = keyMatchers(flatten(english as Record<string, unknown>));
    expect(keysInText("Invoices · Save changes", matchers)).toEqual([]);
  });
});

describe("the real catalogue", () => {
  it("compiles a matcher for at least 95 % of the en-CA messages", async () => {
    const catalogue = (await import("../../messages/en-CA.json")).default as Record<
      string,
      unknown
    >;
    const all = flatten(catalogue);
    const matchers = keyMatchers(all);
    expect(matchers.length / Object.keys(all).length).toBeGreaterThan(0.95);
  });
});
