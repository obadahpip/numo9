import { fireEvent, screen, waitFor } from "@testing-library/react";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import type { PortalLetter } from "../api";
import { json, mockFetch, ORG, ORGS, session } from "../fixtures";
import { PortalShell } from "../PortalShell";
import { SignatureBlock } from "./SignatureBlock";

/**
 * O-05-T12 — the signature UI: consent text, typed name, Sign → the evidence summary and
 * "engaged". Acceptance "Signed → engagement engaged" (the API answers the engaged engagement).
 * Playwright not executed — see the commit.
 */

vi.mock("next/navigation", () => ({
  usePathname: () => `/portal/${ORG}/documents/sign/l1`,
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
}));

const BASE = `/api/v1/o/${ORG}/portal/`;
const CONSENT =
  "I have read the engagement letter ENG-0001 (version 1) and agree to its terms on behalf of Maple & Pine Supply Co.";

function letter(overrides: Partial<PortalLetter> = {}): PortalLetter {
  return {
    id: "l1",
    version: 1,
    status: "sent",
    status_label: "Sent",
    language: "en-ca",
    text: "Lakeview CPA will prepare the T2 return…",
    sha256: "3f9a00c21",
    document: "doc1",
    sent_at: "2026-07-20T12:00:00Z",
    signed_at: null,
    signer: null,
    signer_ip: null,
    signer_user_agent: "",
    consent_text: "",
    certificate: null,
    certificate_sha256: "",
    consent: CONSENT,
    engagement: {
      id: "e1",
      number: "ENG-0001",
      title: "Year-end 2026",
      status: "awaiting_signature",
      practice: "Lakeview CPA",
    },
    may_sign: true,
    ...overrides,
  };
}

function renderBlock(first: PortalLetter, answers: Record<string, () => Response> = {}) {
  const spy = mockFetch({
    [`GET ${BASE}session`]: () => json(session()),
    ["GET /api/v1/me/portal-organisations"]: () => json(ORGS),
    [`GET ${BASE}signatures/l1`]: () => json(first),
    ...answers,
  });
  const view = renderWithIntl(
    <PortalShell org={ORG}>
      <SignatureBlock id="l1" />
    </PortalShell>,
  );
  return { spy, ...view };
}

afterEach(() => vi.restoreAllMocks());

it("signs with consent and typed name, then shows the evidence and engaged", async () => {
  const signed = letter({
    status: "signed",
    signed_at: "2026-07-20T15:00:00Z",
    signer: { name: "Ana Ruiz", email: "ana@maple.ca" },
    signer_ip: "203.0.113.7",
    signer_user_agent: "Firefox/140",
    certificate: "cert1",
    engagement: { ...letter().engagement, status: "engaged" },
  });
  const { container, spy } = renderBlock(letter(), {
    [`POST ${BASE}signatures/l1/sign`]: () => json(signed),
  });
  await screen.findByRole("heading", { level: 1, name: "Sign the engagement letter" });
  await expectNoAxeViolations(container);
  const sign = screen.getByRole("button", { name: "Sign" });
  expect(sign).toBeDisabled();
  fireEvent.click(screen.getByRole("checkbox", { name: CONSENT }));
  fireEvent.change(screen.getByLabelText("Type your full name"), { target: { value: "Ana Ruiz" } });
  expect(screen.getByText("As on your account: Ana Ruiz")).toBeVisible();
  fireEvent.click(sign);
  await screen.findByRole("heading", { level: 1, name: "Engagement letter signed" });
  expect(
    screen.getByText("Your accountant can start: the engagement is now in place."),
  ).toBeVisible();
  expect(screen.getByText("203.0.113.7")).toBeVisible();
  expect(screen.getByText("Ana Ruiz <ana@maple.ca>")).toBeVisible();
  expect(screen.getByRole("button", { name: "Download the signature certificate" })).toBeVisible();
  const posted = spy.mock.calls.find(
    ([url, init]) => String(url).endsWith("/sign") && init?.method === "POST",
  );
  expect(JSON.parse(String(posted?.[1]?.body))).toEqual({ consent: true, typed_name: "Ana Ruiz" });
});

it("shows the refusal of a wrong typed name", async () => {
  renderBlock(letter(), {
    [`POST ${BASE}signatures/l1/sign`]: () =>
      json(
        {
          detail: "Type your full name as it appears on your account: Ana Ruiz.",
          code: "portal.signature.typed_name",
        },
        400,
      ),
  });
  await screen.findByRole("button", { name: "Sign" });
  fireEvent.click(screen.getByRole("checkbox", { name: CONSENT }));
  fireEvent.change(screen.getByLabelText("Type your full name"), { target: { value: "Bob" } });
  fireEvent.click(screen.getByRole("button", { name: "Sign" }));
  await waitFor(() =>
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Type your full name as it appears on your account: Ana Ruiz.",
    ),
  );
});

it("non-owners read it view-only", async () => {
  renderBlock(letter({ may_sign: false }));
  await screen.findByText("Only an owner of the organisation signs engagement letters.");
  expect(screen.queryByRole("button", { name: "Sign" })).toBeNull();
});
