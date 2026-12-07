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
import { detail, json, ORG, PRACTICE, REQUEST } from "./fixtures";
import { PortalChecklist } from "./PortalChecklist";
import { RequestStatus } from "./RequestStatus";

/**
 * O-03-T14 — i18n and search. Acceptance (lint passes): every practiceRequests.* and
 * portalRequests.* key is in en-CA and translated in fr-CA; the status view and the portal
 * checklist render in English, French and the +30 % pseudo-locale without hard-coded text and
 * without axe violations; "requests" / "demandes" in global search list the page and `g r` opens
 * it from any practice page.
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

it("translates every document request message to Canadian French", () => {
  const en = flat(enCA as Tree);
  const fr = flat(frCA as Tree);
  const keys = Object.keys(en).filter(
    (k) => k.startsWith("practiceRequests.") || k.startsWith("portalRequests."),
  );
  expect(keys.length).toBeGreaterThan(130);
  // Same in both languages on purpose: placeholders and symbols only.
  const same = new Set([
    "practiceRequests.requestNoDue",
    "practiceRequests.headerMeta",
    "practiceRequests.fileLine",
    "practiceRequests.percent",
    "practiceRequests.builder.client",
    "practiceRequests.builder.mobile",
    "practiceRequests.col.client",
    "portalRequests.listMeta",
  ]);
  expect(keys.filter((k) => fr[k] === undefined || (fr[k] === en[k] && !same.has(k)))).toEqual([]);
});

describe.each([
  ["English", "en-CA", enCA],
  ["French", "fr-CA", frCA],
  ["pseudo-locale (+30 %)", "en-CA", pseudoCatalog(testMessages)],
] as [string, string, Record<string, unknown>][])("screens in %s", (name, locale, messages) => {
  it("status view renders without axe violations or hard-coded text", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(json(detail()));
    const { container } = render(
      <IntlWrapper locale={locale} messages={messages}>
        <RequestStatus requestId={REQUEST} />
      </IntlWrapper>,
    );
    await screen.findByRole("heading", { level: 1 });
    await expectNoAxeViolations(container);
    const headers = screen.getAllByRole("columnheader").map((h) => h.textContent ?? "");
    if (name.startsWith("pseudo")) expect(headers.filter((h) => !h.includes("["))).toEqual([]);
    if (name === "French") expect(headers).toContain("Vérification");
  }, 30_000);

  it("portal checklist renders without axe violations or hard-coded text", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(json(detail()));
    const { container } = render(
      <IntlWrapper locale={locale} messages={messages}>
        <PortalChecklist org={ORG} requestId={REQUEST} />
      </IntlWrapper>,
    );
    await screen.findByRole("heading", { level: 1 });
    await expectNoAxeViolations(container);
    const buttons = screen.getAllByRole("button").map((b) => b.textContent ?? "");
    if (name.startsWith("pseudo")) expect(buttons.filter((b) => !b.includes("["))).toEqual([]);
    if (name === "French") expect(buttons).toContain("Prendre une photo");
  }, 30_000);
});

it("global search lists the page and g r opens it", async () => {
  const t = testFormatMessage();
  expect(matchPracticePages(t, PRACTICE, "requests").map((p) => p.href)).toEqual([
    `/p/${PRACTICE}/document-requests`,
  ]);
  expect(matchPracticePages(t, PRACTICE, "demandes").map((p) => p.id)).toEqual([
    "practice-requests",
  ]);
  const user = userEvent.setup();
  render(
    <IntlWrapper>
      <GoToOrganisationSlot practice={PRACTICE} />
    </IntlWrapper>,
  );
  await user.keyboard("gr");
  expect(push).toHaveBeenCalledWith(`/p/${PRACTICE}/document-requests`);
});
