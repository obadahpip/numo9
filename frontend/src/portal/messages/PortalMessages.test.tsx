import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import type { ThreadDetail, ThreadRow } from "../api";
import { json, mockFetch, ORG, ORGS, session } from "../fixtures";
import { PortalShell } from "../PortalShell";
import { PortalMessages, ThreadView } from "./PortalMessages";

/**
 * O-05-T10 — messages in the portal: threads with unread counts (and the navigation badge), a
 * thread with the accountant's replies marked, attachments, reply; "no practice" explanation.
 */

vi.mock("next/navigation", () => ({
  usePathname: () => `/portal/${ORG}/messages`,
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
}));

const BASE = `/api/v1/o/${ORG}/portal/`;
const T1 = "aaaaaaaa-1111-4222-8333-444444444444";

const ROW: ThreadRow = {
  id: T1,
  subject: "Year-end questions",
  organisation: { id: ORG, name: "Maple & Pine Supply Co." },
  practice: { id: "lk", name: "Lakeview CPA" },
  last_message_at: "2026-07-20T14:00:00Z",
  last_message: { author: "Sam Patel", excerpt: "Yes please — December too." },
  unread: 1,
};

const DETAIL: ThreadDetail = {
  ...ROW,
  unread: 0,
  messages: [
    {
      id: "m1",
      author: { id: "a", name: "Ana Ruiz", side: "organisation" },
      body: "Do you need the bank statements?",
      created_at: "2026-07-20T13:00:00Z",
      attachments: [{ id: "d1", name: "dec.pdf", size: 1200, mime: "application/pdf" }],
    },
    {
      id: "m2",
      author: { id: "s", name: "Sam Patel", side: "practice" },
      body: "Yes please — December too.",
      created_at: "2026-07-20T14:00:00Z",
      attachments: [],
    },
  ],
};

function renderIn(
  children: React.ReactNode,
  answers: Record<string, () => Response>,
  practices = true,
) {
  mockFetch({
    [`GET ${BASE}session`]: () => json(session(practices ? {} : { practices: [] })),
    ["GET /api/v1/me/portal-organisations"]: () => json(ORGS),
    ...answers,
  });
  return renderWithIntl(<PortalShell org={ORG}>{children}</PortalShell>);
}

afterEach(() => vi.restoreAllMocks());

it("lists the threads with unread counts and badges the navigation", async () => {
  const { container } = renderIn(<PortalMessages />, {
    [`GET ${BASE}threads`]: () => json({ threads: [ROW], unread: 1, practices: [] }),
  });
  const link = await screen.findByRole("link", { name: /Year-end questions/ });
  expect(link).toHaveAttribute("href", `/portal/${ORG}/messages/${T1}`);
  expect(within(link).getByText("1 unread")).toBeVisible();
  expect(within(link).getByText(/With Lakeview CPA/)).toBeVisible();
  const nav = screen.getAllByRole("navigation", { name: "Portal" })[0]!;
  await waitFor(() =>
    expect(within(nav).getByRole("link", { name: "Messages (1)" })).toBeVisible(),
  );
  await expectNoAxeViolations(container);
});

it("explains when no practice serves the organisation", async () => {
  renderIn(
    <PortalMessages />,
    { [`GET ${BASE}threads`]: () => json({ threads: [], unread: 0, practices: [] }) },
    false,
  );
  await screen.findByText(/No accounting practice serves this organisation yet/);
  expect(await screen.findByRole("heading", { name: "No conversations yet" })).toBeVisible();
});

it("shows a thread, marks the accountant's replies and sends a reply", async () => {
  const sent = {
    id: "m3",
    author: { id: "a", name: "Ana Ruiz", side: "organisation" },
    body: "Attached.",
    created_at: "2026-07-20T15:00:00Z",
    attachments: [],
  };
  const fetch = renderIn(<ThreadView id={T1} />, {
    [`GET ${BASE}threads/${T1}`]: () => json(DETAIL),
    [`POST ${BASE}threads/${T1}/messages`]: () => json(sent, 201),
  });
  await screen.findByRole("heading", { level: 1, name: "Year-end questions" });
  expect(screen.getByText(/Sam Patel \(your accountant\)/)).toBeVisible();
  expect(screen.getByRole("button", { name: "Download dec.pdf" })).toBeVisible();
  fireEvent.change(screen.getByLabelText("Message"), { target: { value: "Attached." } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  await screen.findByText("Message sent.");
  expect(screen.getByText("Attached.", { selector: "p" })).toBeVisible();
  await expectNoAxeViolations(fetch.container);
});
