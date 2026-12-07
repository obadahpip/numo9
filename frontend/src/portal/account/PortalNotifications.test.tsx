import { fireEvent, screen, waitFor } from "@testing-library/react";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import type { PortalPreference } from "../api";
import { json, mockFetch, ORG, ORGS, session } from "../fixtures";
import { PortalShell } from "../PortalShell";
import { AccountSection } from "./AccountTabs";
import { PortalNotifications } from "./PortalNotifications";

/** O-05-T17 — notification settings: per event type, in the app and by email, saved at once. */

vi.mock("next/navigation", () => ({
  usePathname: () => `/portal/${ORG}/account/notifications`,
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
}));

const URL = `/api/v1/o/${ORG}/portal/notifications`;
const ROWS: PortalPreference[] = [
  { event_type: "messages", label: "Messages from your accountant", in_app: true, email: true },
  { event_type: "signatures", label: "Engagement letters to sign", in_app: true, email: true },
];

afterEach(() => vi.restoreAllMocks());

it("turns an event type's email off and saves it", async () => {
  const spy = mockFetch({
    [`GET /api/v1/o/${ORG}/portal/session`]: () => json(session()),
    ["GET /api/v1/me/portal-organisations"]: () => json(ORGS),
    [`GET ${URL}`]: () => json({ preferences: ROWS }),
    [`PUT ${URL}`]: () => json({ ...ROWS[0]!, email: false }),
  });
  const { container } = renderWithIntl(
    <PortalShell org={ORG}>
      <AccountSection tab="notifications">
        <PortalNotifications />
      </AccountSection>
    </PortalShell>,
  );
  const email = await screen.findByRole("switch", {
    name: "Messages from your accountant by email",
  });
  expect(email).toHaveAttribute("aria-checked", "true");
  expect(screen.getByRole("link", { name: "Notifications" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await expectNoAxeViolations(container);
  fireEvent.click(email);
  await screen.findByText("Saved.");
  await waitFor(() => expect(email).toHaveAttribute("aria-checked", "false"));
  const put = spy.mock.calls.find(([, init]) => init?.method === "PUT");
  expect(JSON.parse(String(put?.[1]?.body))).toEqual({ event_type: "messages", email: false });
});
