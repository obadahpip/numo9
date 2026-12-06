import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { pseudoCatalog } from "@/i18n/pseudo";
import { IntlWrapper, testMessages } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import enCA from "../../messages/en-CA.json";
import frCA from "../../messages/fr-CA.json";
import { json, PRACTICE, SERVICES } from "./fixtures";
import { ServicesScreen } from "./ServicesScreen";

/**
 * O-01-T14 — i18n of the service catalogue screens. Acceptance: every practiceServices.* key is
 * in en-CA and translated in fr-CA (Canadian French); the list and the editor render in English,
 * French and the +30 % pseudo-locale with no axe violation and no hard-coded (unlocalised) text
 * in headings, buttons, column headers and labels.
 */

type Tree = { [key: string]: string | Tree };

function flat(tree: Tree, prefix = ""): Record<string, string> {
  return Object.entries(tree).reduce<Record<string, string>>((all, [key, value]) => {
    const id = prefix ? `${prefix}.${key}` : key;
    return typeof value === "string" ? { ...all, [id]: value } : { ...all, ...flat(value, id) };
  }, {});
}

function serve() {
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const url = new URL(String(input), "http://numo9.test");
    if (url.pathname === "/api/v1/practice/services")
      return json({ practice: PRACTICE, count: 2, archived_count: 1, services: SERVICES });
    if (url.pathname.endsWith("/tax-codes"))
      return json({ registered: false, billing_organisation: null, codes: [] });
    if (url.pathname.endsWith("/service-categories")) return json({ categories: [] });
    if (url.pathname.endsWith("/prices")) return json({ prices: [] });
    return json({}, 404);
  });
}

afterEach(() => vi.restoreAllMocks());

it("translates every practiceServices message to Canadian French", () => {
  const en = flat(enCA as Tree);
  const fr = flat(frCA as Tree);
  const keys = Object.keys(en).filter(
    (k) => k.startsWith("practiceServices.") || k === "shell.practiceNav.services",
  );
  expect(keys.length).toBeGreaterThan(100);
  // Identical in both languages on purpose.
  const same = new Set([
    "practiceServices.title",
    "practiceServices.breadcrumb",
    "practiceServices.grid.name",
    "practiceServices.col.service",
    "practiceServices.perUnit",
    "practiceServices.card.perUnit",
    "practiceServices.field.code",
    "practiceServices.kind.document",
    "practiceServices.tax.taxable",
    "practiceServices.toast.region",
    "shell.practiceNav.services",
  ]);
  expect(keys.filter((k) => fr[k] === undefined || (fr[k] === en[k] && !same.has(k)))).toEqual([]);
});

const LOCALES: [string, string, Record<string, unknown>][] = [
  ["English", "en-CA", enCA],
  ["French", "fr-CA", frCA],
  ["pseudo-locale (+30 %)", "en-CA", pseudoCatalog(testMessages)],
];

describe.each(LOCALES)("service catalogue in %s", (name, locale, messages) => {
  it("renders the list and the editor without axe violations", async () => {
    serve();
    const user = userEvent.setup();
    const { container } = render(
      <IntlWrapper locale={locale} messages={messages}>
        <ServicesScreen practice={PRACTICE} />
      </IntlWrapper>,
    );
    const grid = await screen.findByRole("grid");
    await expectNoAxeViolations(container);
    const headers = within(grid)
      .getAllByRole("columnheader")
      .map((h) => h.textContent ?? "");
    if (name.startsWith("pseudo")) {
      // Every header and button is localised text (pseudo text is bracketed).
      expect(headers.filter((h) => h.trim() && !h.includes("["))).toEqual([]);
      const buttons = screen.getAllByRole("button").map((b) => b.textContent ?? "");
      expect(buttons.filter((b) => b.trim() && !b.includes("["))).toEqual([]);
    }
    if (name === "French") expect(headers.join(" ")).toContain("Facturation");
    await user.click(screen.getByText("Monthly bookkeeping"));
    const drawer = await screen.findByRole("dialog");
    await expectNoAxeViolations(drawer);
    if (name.startsWith("pseudo")) {
      const labels = [...drawer.querySelectorAll("label")].map((l) => l.textContent ?? "");
      expect(labels.filter((l) => l.trim() && !l.includes("["))).toEqual([]);
    }
  }, 30_000);
});
