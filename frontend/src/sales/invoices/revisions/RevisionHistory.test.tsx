import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { INVOICE_ID, ORG, invoice, invoiceHandler, serveJson } from "../fixtures";
import { InvoiceList } from "../InvoiceList";
import { InvoiceScreen } from "../InvoiceScreen";
import { LIST, posted, revised, row } from "./fixtures";

/**
 * D-03b-T20 — a revised invoice: the purple "Revised" badge (heading and list rows), the
 * selector 101 · 101-1 (radio group, ←/→ switch) and the history timeline. Choosing a superseded
 * revision shows it as issued (its PDF, the notice naming the current one); choosing the current
 * one opens the editor again.
 */
const replace = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace, push: replace }) }));
afterEach(() => vi.unstubAllGlobals());

function serve(current = revised(), list = LIST) {
  const calls: { url: string; method: string; body: unknown }[] = [];
  const handler = invoiceHandler(calls, (url, method) => {
    if (url.endsWith(`/invoices/${INVOICE_ID}`) && method === "GET") return { body: current };
    if (url.endsWith("/revisions") && method === "GET") return { body: list };
    if (url.includes("/credit-notes"))
      return { body: { count: 0, page: 1, pages: 1, counts: {}, results: [] } };
    if (/\/invoices(\?|$)/.test(url))
      return {
        body: {
          count: 3,
          page: 1,
          pages: 1,
          counts: {},
          results: [
            current,
            posted({ id: "i2", number: "102", number_display: "102", url: "/x/102" }),
            invoice({ id: "i3", url: "/x/draft", revision: null, number_display: "" }),
          ],
        },
      };
    return undefined;
  });
  vi.stubGlobal("fetch", vi.fn(serveJson(handler)));
  return calls;
}

it("a revised invoice shows the badge, the selector and the history", async () => {
  serve();
  renderWithIntl(<InvoiceScreen org={ORG} id={INVOICE_ID} />);
  const heading = await screen.findByRole("heading", { name: "Invoice 101-1" });
  expect(heading.parentElement).toHaveTextContent("Revised");
  const selector = await screen.findByRole("radiogroup", { name: "Revisions" });
  expect(selector).toHaveAttribute("data-revision-selector", "101 · 101-1");
  expect(within(selector).getByRole("radio", { name: "101-1 (current)" })).toBeChecked();
  expect(within(selector).getByRole("radio", { name: "101" })).not.toBeChecked();

  const history = await screen.findByRole("region", { name: "History" });
  const items = within(history).getAllByRole("listitem");
  expect(items.map((li) => li.getAttribute("data-revision"))).toEqual(["1", "0"]);
  expect(items[0]).toHaveTextContent("101-1 revised 2 Nov 2026");
  expect(items[0]).toHaveTextContent("Current");
  expect(items[0]).toHaveTextContent("Price correction");
  expect(items[0]).toHaveTextContent("Total 1,017.00 · tax 117.00");
  expect(items[0]).toHaveTextContent("Reversal JE 1046 · posted JE 1047");
  expect(items[1]).toHaveTextContent("101 issued 26 Oct 2026");
  expect(items[1]).toHaveTextContent("Superseded");
  expect(items[1]).toHaveTextContent("Posted JE 1045");
  expect(within(items[1]!).getByRole("link", { name: "PDF of 101" })).toHaveAttribute(
    "href",
    `/api/v1/o/${ORG}/invoices/${INVOICE_ID}/pdf?revision=0`,
  );
});

it("the selector switches to a superseded revision and back (arrow keys too)", async () => {
  serve();
  renderWithIntl(<InvoiceScreen org={ORG} id={INVOICE_ID} />);
  const selector = await screen.findByRole("radiogroup", { name: "Revisions" });
  within(selector).getByRole("radio", { name: "101-1 (current)" }).focus();
  await userEvent.keyboard("{ArrowLeft}");

  expect(await screen.findByRole("heading", { name: "Invoice 101" })).toBeVisible();
  expect(window.location.search).toBe("?revision=0");
  const view = screen.getByRole("note");
  expect(view).toHaveTextContent(
    "You're viewing 101 as issued on 26 Oct 2026. It was superseded on 2 Nov 2026 by 101-1; the ledger and reports use 101-1.",
  );
  const actions = screen.getByRole("button", { name: "Open the current version (101-1)" });
  expect(within(actions.parentElement!).getByRole("link", { name: "PDF of 101" })).toHaveAttribute(
    "href",
    `/api/v1/o/${ORG}/invoices/${INVOICE_ID}/pdf?revision=0`,
  );
  expect(screen.queryByRole("form")).toBeNull(); // nothing to edit in a superseded revision
  const again = screen.getByRole("radiogroup", { name: "Revisions" });
  await waitFor(() => expect(within(again).getByRole("radio", { name: "101" })).toHaveFocus());

  await userEvent.click(screen.getByRole("button", { name: "Open the current version (101-1)" }));
  expect(await screen.findByRole("heading", { name: "Invoice 101-1" })).toBeVisible();
  expect(window.location.search).toBe("");
});

it("opens the revision of the link (?revision=0)", async () => {
  serve();
  renderWithIntl(<InvoiceScreen org={ORG} id={INVOICE_ID} revision={0} />);
  const heading = await screen.findByRole("heading", { name: "Invoice 101" });
  expect(heading.parentElement).toHaveTextContent("Invoice 101Superseded");
});

it("an invoice never revised has no badge and no selector", async () => {
  serve(posted(), { ...LIST, current: 0, revisions: [row()] });
  renderWithIntl(<InvoiceScreen org={ORG} id={INVOICE_ID} />);
  await screen.findByRole("heading", { name: "Invoice 101" });
  const history = await screen.findByRole("region", { name: "History" });
  expect(history).toHaveTextContent("101 issued 26 Oct 2026");
  expect(screen.queryByRole("radiogroup")).toBeNull();
  expect(screen.queryByText("Revised")).toBeNull();
});

it("list rows show the number they are known by and the Revised badge", async () => {
  serve();
  renderWithIntl(<InvoiceList org={ORG} />);
  const table = await screen.findByRole("grid", { name: "Invoices" });
  await within(table).findByText("102");
  const rows = within(table).getAllByRole("row").slice(1);
  // cell 0 is the row checkbox (D-09-T09 selection)
  expect(rows.map((r) => within(r).getAllByRole("gridcell")[1]!.textContent)).toEqual([
    "101-1Revised",
    "102",
    "Draft",
  ]);
  expect(within(rows[0]!).getByText("Revised")).toHaveAttribute("data-revised", "1");
});
