import { screen } from "@testing-library/react";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../../packages/ui/src/test/axe";
import { serveJson } from "../fixtures";
import { PublicInvoice, type PublicInvoiceData } from "./PublicInvoice";

/**
 * D-03b-T23 — the public invoice page: an old "View invoice" link lands here once the invoice
 * was revised and shows the current revision with "This invoice was revised"; a bad or void
 * link says so.
 */
afterEach(() => vi.unstubAllGlobals());

const TOKEN = "tok:en";
const data = (over: Partial<PublicInvoiceData> = {}): PublicInvoiceData => ({
  organisation: "Refined Books Inc.",
  customer: "Acme",
  number: "101-1",
  sent_number: "101",
  revised: true,
  revised_on: "2026-11-02",
  revision: 1,
  date: "2026-10-26",
  due_date: "2026-11-25",
  currency: "CAD",
  total: "1017.00",
  amount_due: "1017.00",
  pdf: `/api/v1/invoice-view/${TOKEN}/pdf`,
  ...over,
});

function serve(status: number, body: unknown) {
  const fetcher = vi.fn(serveJson(() => ({ status, body })));
  vi.stubGlobal("fetch", fetcher);
  return fetcher;
}

it("an old link shows the current revision with the notice", async () => {
  const fetcher = serve(200, data());
  const { container } = renderWithIntl(<PublicInvoice token={TOKEN} />);
  const notice = await screen.findByRole("status");
  expect(notice).toHaveTextContent("This invoice was revised");
  expect(notice).toHaveTextContent(
    "The link you opened was for invoice 101. It was replaced by 101-1 on 2 Nov 2026: this is the current version.",
  );
  expect(screen.getByRole("heading", { level: 1, name: "Invoice 101-1" })).toBeVisible();
  expect(screen.getByText("Amount due $1,017.00")).toBeVisible();
  expect(screen.getByRole("link", { name: "View invoice 101-1 (PDF)" })).toHaveAttribute(
    "href",
    `/api/v1/invoice-view/${TOKEN}/pdf`,
  );
  expect(String(fetcher.mock.calls[0]![0])).toBe(
    `/api/v1/invoice-view/${encodeURIComponent(TOKEN)}/current`,
  );
  await expectNoAxeViolations(container);
});

it("a current link has no notice", async () => {
  serve(200, data({ revised: false, number: "101", revision: 0, revised_on: null }));
  renderWithIntl(<PublicInvoice token={TOKEN} />);
  expect(await screen.findByRole("heading", { name: "Invoice 101" })).toBeVisible();
  expect(screen.queryByText("This invoice was revised")).toBeNull();
});

it("a bad or void link says it isn't valid", async () => {
  serve(404, { detail: "This invoice link isn't valid any more." });
  renderWithIntl(<PublicInvoice token={TOKEN} />);
  expect(
    await screen.findByRole("heading", { name: "This invoice link isn't valid any more." }),
  ).toBeVisible();
});
