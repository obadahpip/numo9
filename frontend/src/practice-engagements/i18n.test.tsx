import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { GoToOrganisationSlot } from "@/directory/GoToOrganisationSlot";
import { pseudoCatalog } from "@/i18n/pseudo";
import { matchPracticePages } from "@/search/practicePages";
import { IntlWrapper, testFormatMessage, testMessages } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import enCA from "../../messages/en-CA.json";
import frCA from "../../messages/fr-CA.json";
import { EngagementsScreen } from "./EngagementsScreen";
import { ENGAGEMENTS, json, PRACTICE } from "./fixtures";

/**
 * O-02-T17 — i18n + shortcuts. Acceptance: every practiceEngagements.* key is in en-CA and
 * translated in fr-CA; the board renders in English, French and the +30 % pseudo-locale without
 * hard-coded text; the shortcuts are registered: `g e` opens the engagements from any practice
 * page, "engagements" in global search lists the page, j / k / → on the board (EngagementsBoard
 * tests).
 */

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

type Tree = { [key: string]: string | Tree };
function flat(tree: Tree, prefix = ""): Record<string, string> {
  return Object.entries(tree).reduce<Record<string, string>>((all, [key, value]) => {
    const id = prefix ? `${prefix}.${key}` : key;
    return typeof value === "string" ? { ...all, [id]: value } : { ...all, ...flat(value, id) };
  }, {});
}

afterEach(() => vi.restoreAllMocks());

it("translates every practiceEngagements message to Canadian French", () => {
  const en = flat(enCA as Tree);
  const fr = flat(frCA as Tree);
  const keys = Object.keys(en).filter((k) => k.startsWith("practiceEngagements."));
  expect(keys.length).toBeGreaterThan(90);
  const same = new Set([
    "practiceEngagements.board.card",
    "practiceEngagements.detail.line",
    "practiceEngagements.detail.total",
    "practiceEngagements.detail.heading",
    "practiceEngagements.detail.periodRange",
    "practiceEngagements.letter.version",
    "practiceEngagements.letter.fingerprint",
    "practiceEngagements.activity.row",
    "practiceEngagements.activity.meta",
    "practiceEngagements.filter.organisation",
    "practiceEngagements.col.client",
    "practiceEngagements.col.services",
    "practiceEngagements.detail.client",
  ]);
  expect(keys.filter((k) => fr[k] === undefined || (fr[k] === en[k] && !same.has(k)))).toEqual([]);
});

describe.each([
  ["English", "en-CA", enCA],
  ["French", "fr-CA", frCA],
  ["pseudo-locale (+30 %)", "en-CA", pseudoCatalog(testMessages)],
] as [string, string, Record<string, unknown>][])("board in %s", (name, locale, messages) => {
  it("renders without axe violations or hard-coded text", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      json({ count: 3, counts: {}, engagements: ENGAGEMENTS }),
    );
    const { container } = render(
      <IntlWrapper locale={locale} messages={messages}>
        <EngagementsScreen practice={PRACTICE} />
      </IntlWrapper>,
    );
    const headings = await screen.findAllByRole("heading", { level: 2 });
    await expectNoAxeViolations(container);
    if (name.startsWith("pseudo")) {
      expect(headings.map((h) => h.textContent ?? "").filter((h) => !h.includes("["))).toEqual([]);
    }
    if (name === "French") expect(headings[0]).toHaveTextContent("Proposé");
  }, 30_000);
});

it("g e opens the engagements; global search lists the page", async () => {
  const t = testFormatMessage();
  expect(matchPracticePages(t, PRACTICE, "engagements").map((p) => p.href)).toEqual([
    `/p/${PRACTICE}/engagements`,
  ]);
  expect(matchPracticePages(t, PRACTICE, "mandats").map((p) => p.id)).toEqual([
    "practice-engagements",
  ]);
  const user = userEvent.setup();
  render(
    <IntlWrapper>
      <GoToOrganisationSlot practice={PRACTICE} />
    </IntlWrapper>,
  );
  await user.keyboard("ge");
  expect(push).toHaveBeenCalledWith(`/p/${PRACTICE}/engagements`);
  push.mockClear();
  await user.keyboard("e"); // e alone does nothing
  expect(push).not.toHaveBeenCalled();
});
