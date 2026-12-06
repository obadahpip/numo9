import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import type { EngagementDetail } from "./api";
import { EngagementPage } from "./EngagementPage";
import { detail, json } from "./fixtures";

/**
 * O-02-T15 — cancel flow. Acceptance: cancelling a billed engagement requires the credit-note
 * decision (issue / keep, with the link to the invoice for D-06) before Cancel is enabled and the
 * decision is sent with the move; an unbilled engagement needs only the reason.
 */

function serve(engagement: EngagementDetail) {
  const posts: unknown[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = new URL(String(input), "http://numo9.test");
    if (url.pathname.endsWith("/csrf")) return json({ csrfToken: "t" });
    if (init?.method === "POST") {
      posts.push(JSON.parse(String(init.body)));
      return json({ ...engagement, status: "cancelled", next: [] });
    }
    return json(engagement);
  });
  return posts;
}

afterEach(() => vi.restoreAllMocks());

it("a billed engagement asks for the credit-note decision", async () => {
  const billed = detail({
    status: "billed",
    next: ["cancelled"],
    invoice: { id: "inv1", number: "INV-0042", organisation: "books1" },
  });
  const posts = serve(billed);
  const user = userEvent.setup();
  renderWithIntl(<EngagementPage engagementId={billed.id} />);
  await user.click(await screen.findByRole("button", { name: "Cancel engagement…" }));
  const dialog = await screen.findByRole("dialog", { name: "Cancel ENG-0001?" });
  const confirm = within(dialog).getByRole("button", { name: "Cancel engagement" });
  await user.type(
    within(dialog).getByLabelText("Why is it cancelled?"),
    "Client sold the business",
  );
  expect(within(dialog).getByText(/billed on invoice INV-0042/)).toBeVisible();
  expect(confirm).toBeDisabled(); // no decision yet
  await user.click(within(dialog).getByRole("radio", { name: "I'll issue a credit note for it" }));
  expect(
    within(dialog).getByRole("link", { name: "Open the invoice to issue the credit note" }),
  ).toHaveAttribute("href", "/o/books1/sales/invoices/inv1");
  await expectNoAxeViolations(dialog);
  await user.click(confirm);
  await waitFor(() => expect(posts).toHaveLength(1));
  expect(posts[0]).toEqual({
    to: "cancelled",
    reason: "Client sold the business",
    meta: { credit_note: "issue" },
  });
}, 30_000);

it("an unbilled engagement needs only the reason", async () => {
  const proposed = detail({ status: "proposed", next: ["cancelled", "engaged"] });
  const posts = serve(proposed);
  const user = userEvent.setup();
  renderWithIntl(<EngagementPage engagementId={proposed.id} />);
  await user.click(await screen.findByRole("button", { name: "Cancel engagement…" }));
  const dialog = await screen.findByRole("dialog");
  expect(within(dialog).queryByRole("radio")).toBeNull();
  await user.type(within(dialog).getByLabelText("Why is it cancelled?"), "Not needed");
  await user.click(within(dialog).getByRole("button", { name: "Cancel engagement" }));
  await waitFor(() => expect(posts).toEqual([{ to: "cancelled", reason: "Not needed", meta: {} }]));
}, 30_000);
