import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { ApprovalInbox } from "../ApprovalInbox";
import { ORG, entryPage, timeEntry } from "../fixtures";

/** J-03-T08 — the billed badge in the time list: billed time links to its invoice and can't be
 * selected or unapproved. */
afterEach(() => vi.unstubAllGlobals());

it("lists billed time with the badge and its invoice", async () => {
  const entry = timeEntry({
    status: "billed",
    status_label: "Billed",
    can_edit: false,
    can_approve: false,
    blocked: "status",
    billed_on: { id: "i1", number: "INV-0107-1", url: `/o/${ORG}/sales/invoices/i1` },
  });
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        const status = new URL(url, "http://x").searchParams.get("status");
        return {
          body: entryPage(status === "billed" ? [entry] : [], {
            counts: { draft: 0, submitted: 0, approved: 0, rejected: 0, billed: 1 },
            can_approve: true,
            can_view_all: true,
          }),
        };
      }),
    ),
  );
  renderWithIntl(<ApprovalInbox org={ORG} />);
  await userEvent.click(await screen.findByRole("button", { name: "Billed 1" }));
  const link = await screen.findByRole("link", { name: "Billed on INV-0107-1" });
  expect(link).toHaveAttribute("href", `/o/${ORG}/sales/invoices/i1`);
  const row = link.closest("tr") as HTMLElement;
  expect(within(row).getByText("Billed")).toBeVisible();
  expect(within(row).queryByRole("checkbox")).toBeNull();
  expect(within(row).queryByRole("button", { name: "Unapprove" })).toBeNull();
});
