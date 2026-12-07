import { render, screen } from "@testing-library/react";
import { vi } from "vitest";

import { pseudoCatalog } from "@/i18n/pseudo";
import { matchPracticePages } from "@/search/practicePages";
import { IntlWrapper, testFormatMessage, testMessages } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import enCA from "../../messages/en-CA.json";
import frCA from "../../messages/fr-CA.json";
import { DEADLINE_TYPES } from "./api";
import { DeadlineCalendarScreen } from "./DeadlineCalendarScreen";
import { json, list, PRACTICE, TODAY } from "./fixtures";

/**
 * O-04-T17 — i18n. Acceptance: every deadlines.* key is in en-CA and translated in fr-CA (the
 * type labels in CRA / Revenu Québec terms); the calendar renders in English, French and the
 * +30 % pseudo-locale without hard-coded text and without axe violations; global search finds
 * the page in English and French.
 */

type Tree = { [key: string]: string | Tree };
function flat(tree: Tree, prefix = ""): Record<string, string> {
  return Object.entries(tree).reduce<Record<string, string>>((all, [key, value]) => {
    const id = prefix ? `${prefix}.${key}` : key;
    return typeof value === "string" ? { ...all, [id]: value } : { ...all, ...flat(value, id) };
  }, {});
}

afterEach(() => vi.restoreAllMocks());

it("translates every deadlines message to Canadian French, with CRA / RQ terms", () => {
  const en = flat(enCA as Tree);
  const fr = flat(frCA as Tree);
  const keys = Object.keys(en).filter((k) => k.startsWith("deadlines."));
  expect(keys.length).toBeGreaterThan(100);
  const same = new Set([
    "deadlines.filter.client", // "Client" in both
    "deadlines.filter.type",
    "deadlines.nav.label",
    "deadlines.view.agenda",
    "deadlines.agenda.day", // "{date}"
    "deadlines.rowLabel",
    "deadlines.mini.line",
    "deadlines.custom.note",
    "deadlines.panel.client",
    "deadlines.panel.actions",
    "deadlines.panel.source",
  ]);
  expect(keys.filter((k) => fr[k] === undefined || (fr[k] === en[k] && !same.has(k)))).toEqual([]);
  const types = Object.fromEntries(
    DEADLINE_TYPES.map((type) => {
      const id = `deadlines.type.${type.replace(/_([a-z0-9])/g, (_, c: string) => c.toUpperCase())}`;
      return [type, fr[id]];
    }),
  );
  expect(types).toMatchObject({
    gst_hst_return: "Déclaration de TPS/TVH",
    qst_payment: "Paiement de TVQ",
    payroll_remittance: "Versement des retenues à la source",
    corp_instalment: "Acompte provisionnel d’impôt des sociétés",
    rl1: "Relevés 1",
    engagement: "Mandat",
  });
  expect(Object.values(types).every(Boolean)).toBe(true);
});

describe.each([
  ["English", "en-CA", enCA],
  ["French", "fr-CA", frCA],
  ["pseudo-locale (+30 %)", "en-CA", pseudoCatalog(testMessages)],
] as [string, string, Record<string, unknown>][])("calendar in %s", (name, locale, messages) => {
  it("renders without axe violations or hard-coded text", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = new URL(String(input), "http://numo9.test");
      if (url.pathname === "/api/v1/practice/groups") return json({ groups: [] });
      return json(list());
    });
    const { container } = render(
      <IntlWrapper locale={locale} messages={messages}>
        <DeadlineCalendarScreen practice={PRACTICE} today={TODAY} />
      </IntlWrapper>,
    );
    await screen.findAllByRole("button", { name: /Maple & Pine/ }); // the agenda has loaded
    const headings = screen.getAllByRole("heading", { level: 2 });
    await expectNoAxeViolations(container);
    if (name.startsWith("pseudo")) {
      expect(headings.map((h) => h.textContent ?? "").filter((h) => !h.includes("["))).toEqual([]);
    }
    if (name === "French") {
      expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
        "Calendrier des échéances",
      );
      expect(headings[0]).toHaveTextContent("En retard");
    }
  }, 30_000);
});

it("global search lists the page in English and French", () => {
  const t = testFormatMessage();
  expect(matchPracticePages(t, PRACTICE, "deadlines").map((p) => p.href)).toEqual([
    `/p/${PRACTICE}/deadlines`,
  ]);
  expect(matchPracticePages(t, PRACTICE, "échéances").map((p) => p.id)).toEqual([
    "practice-deadlines",
  ]);
});
