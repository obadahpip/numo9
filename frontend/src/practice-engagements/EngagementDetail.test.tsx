import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import type { Activity, EngagementDetail as Detail } from "./api";
import { EngagementDetail } from "./EngagementDetail";
import { detail, json } from "./fixtures";

/**
 * O-02-T14 — detail tabs (wireframes o02-612 / o02-613). Acceptance: all tabs render; the activity
 * equals the transition rows (one item per row, newest first, with who and why).
 */

const ACTIVITY: Activity[] = [
  {
    id: "a3",
    at: "2026-12-06T10:42:00Z",
    from: "engaged",
    from_label: "Engaged",
    to: "in_progress",
    to_label: "In progress",
    by: "Sam Patel <sam@lakeview.ca>",
    reason: "",
    via: "",
  },
  {
    id: "a2",
    at: "2026-12-02T15:10:00Z",
    from: "awaiting_signature",
    from_label: "Awaiting signature",
    to: "engaged",
    to_label: "Engaged",
    by: "Ana Owner <ana@mapleandpine.ca>",
    reason: "Engagement letter version 1 signed.",
    via: "signature",
  },
  {
    id: "a1",
    at: "2026-11-28T16:20:00Z",
    from: "",
    from_label: "",
    to: "proposed",
    to_label: "Proposed",
    by: "Olivia Admin <oa@lakeview.ca>",
    reason: "",
    via: "created",
  },
];

const DETAIL: Detail = detail({
  activity: ACTIVITY,
  lines: [
    {
      ...detail().lines[0]!,
      unit_price: "1500.00",
      amount: "1500.00",
      override_reason: "First-year rate",
    },
  ],
  total: "1500.00",
  deliverables: [
    {
      source: "s:1",
      service: "s1",
      key: "docs",
      label: "Year-end documents",
      kind: "document",
      due_date: "2027-01-15",
    },
    {
      source: "s:2",
      service: "s1",
      key: "t2",
      label: "Prepare the T2 return",
      kind: "task",
      due_date: null,
    },
  ],
  letters: [
    {
      id: "l1",
      version: 1,
      status: "signed",
      status_label: "Signed",
      language: "en-ca",
      text: "Engagement letter ENG-0001\n\nServices: T2",
      sha256: "3f9a".padEnd(64, "0"),
      document: "d1",
      sent_at: "2026-12-01T09:00:00Z",
      withdrawn_at: null,
      signed_at: "2026-12-02T15:10:04Z",
      signer: { name: "Ana Owner", email: "ana@mapleandpine.ca" },
      signer_ip: "203.0.113.7",
      signer_user_agent: "Firefox/132.0",
      consent_text: "I have read…",
      certificate: "d2",
      certificate_sha256: "a".repeat(64),
    },
  ],
});

afterEach(() => vi.restoreAllMocks());

it("renders every tab; the activity equals the transition rows", async () => {
  vi.spyOn(globalThis, "fetch").mockResolvedValue(json(DETAIL));
  const user = userEvent.setup();
  const { container } = renderWithIntl(<EngagementDetail engagementId={DETAIL.id} />);
  expect(await screen.findByRole("heading", { name: /ENG-0001/ })).toBeVisible();
  expect(screen.getByRole("button", { name: "Move to In review" })).toBeVisible();
  expect(screen.getByText(/Catalogue price \$1,850.00 — First-year rate/)).toBeVisible();
  expect(screen.getByText("Total $1,500.00")).toBeVisible();
  await expectNoAxeViolations(container);

  await user.click(screen.getByRole("tab", { name: "Letter & signature" }));
  const letter = await screen.findByText(/Version 1 · Signed/);
  expect(letter.closest("article")).toHaveTextContent("Signed by Ana Owner <ana@mapleandpine.ca>");
  expect(letter.closest("article")).toHaveTextContent("IP 203.0.113.7 · Firefox/132.0");
  expect(letter.closest("article")).toHaveTextContent("Engagement letter ENG-0001");

  await user.click(screen.getByRole("tab", { name: /Tasks/ }));
  expect(await screen.findByText("Prepare the T2 return")).toBeVisible();
  await user.click(screen.getByRole("tab", { name: /Requests/ }));
  expect(await screen.findByText("Year-end documents")).toBeVisible();
  await user.click(screen.getByRole("tab", { name: "Billing" }));
  expect(await screen.findByText("Billed once the engagement is completed.")).toBeVisible();

  await user.click(screen.getByRole("tab", { name: /Activity/ }));
  const items = within(container.querySelector("[data-activity]") as HTMLElement).getAllByRole(
    "listitem",
  );
  expect(items).toHaveLength(ACTIVITY.length);
  expect(items[0]).toHaveTextContent("Engaged → In progress");
  expect(items[1]).toHaveTextContent("Ana Owner");
  expect(items[1]).toHaveTextContent("Engagement letter version 1 signed.");
  expect(items[2]).toHaveTextContent("Created");
}, 30_000);

it("bills a completed engagement from the Billing tab", async () => {
  const completed = {
    ...DETAIL,
    status: "completed" as const,
    next: ["cancelled", "in_review"] as Detail["next"],
  };
  const calls: string[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = new URL(String(input), "http://numo9.test");
    if (url.pathname.endsWith("/csrf")) return json({ csrfToken: "t" });
    if (init?.method === "POST") {
      calls.push(url.pathname);
      return json({ ...completed, status: "billed", invoice: { id: "i1", number: "" } });
    }
    return json(completed);
  });
  const user = userEvent.setup();
  renderWithIntl(<EngagementDetail engagementId={DETAIL.id} />);
  await user.click(await screen.findByRole("tab", { name: "Billing" }));
  await user.click(screen.getByRole("button", { name: "Bill" }));
  await waitFor(() => expect(calls).toEqual([`/api/v1/practice/engagements/${DETAIL.id}/bill`]));
  expect(await screen.findByText("Invoice draft in the practice's books")).toBeVisible();
}, 30_000);
