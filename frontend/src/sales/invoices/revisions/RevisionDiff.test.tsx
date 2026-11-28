import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../../packages/ui/src/test/axe";
import { INVOICE_ID, ORG, invoiceHandler, serveJson } from "../fixtures";
import { InvoiceScreen } from "../InvoiceScreen";
import { DIFF, LIST, revised } from "./fixtures";
import { DiffView, difference } from "./RevisionDiff";

/**
 * D-03b-T21 — the diff of 101 vs 101-1: the changed line highlighted (changed values struck
 * through and announced "was … / now …"), added and removed lines named, amount and tax deltas,
 * tax per component; no axe violations. Reached from a superseded revision and from the history.
 */
const replace = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace, push: replace }) }));
afterEach(() => vi.unstubAllGlobals());

it("highlights the changed line with its amount and tax deltas", async () => {
  const { container } = renderWithIntl(<DiffView diff={DIFF} />);
  const section = screen.getByRole("region", { name: "What changed from 101 to 101-1" });
  expect(within(section).getByText("Total −113.00 · tax −13.00")).toBeVisible();

  const lines = within(section).getByRole("table", { name: "Lines" });
  const [row] = within(lines).getAllByRole("row").slice(1);
  expect(row).toHaveAttribute("data-line-change", "changed");
  expect(within(row!).getByText("Changed")).toBeVisible();
  const changed = [...row!.querySelectorAll("[data-changed]")].map((c) =>
    c.getAttribute("data-changed"),
  );
  expect(changed).toEqual(["quantity", "amount"]);
  const amount = row!.querySelector('[data-changed="amount"]')!;
  expect(amount).toHaveTextContent(/was 1,000\.00.*now 900\.00/);
  expect(amount.querySelector("del")).toHaveTextContent("1,000.00");
  expect(amount.querySelector("ins")).toHaveTextContent("900.00");
  expect(within(row!).getAllByRole("cell").at(-1)).toHaveTextContent("−100.00");

  const taxes = within(section).getByRole("table", { name: "Tax per component" });
  expect(within(taxes).getByRole("row", { name: /HST \(ON\)/ })).toHaveTextContent(
    "HST (ON)130.00117.00−13.00",
  );
  const details = within(section).getByRole("table", { name: "Invoice details" });
  expect(within(details).getByRole("row", { name: /Total/ })).toHaveTextContent(
    "Total1,130.001,017.00",
  );
  await expectNoAxeViolations(container);
});

it("names added and removed lines", async () => {
  const { container } = renderWithIntl(
    <DiffView
      diff={{
        ...DIFF,
        header: {},
        taxes: {},
        lines: [
          {
            line: 2,
            change: "added",
            before: null,
            after: { description: "Rush fee", amount: "50.00" },
          },
          {
            line: 3,
            change: "removed",
            before: { description: "Travel", amount: "80.00" },
            after: null,
          },
        ],
      }}
    />,
  );
  const rows = within(screen.getByRole("table", { name: "Lines" }))
    .getAllByRole("row")
    .slice(1);
  expect(rows.map((r) => r.getAttribute("data-line-change"))).toEqual(["added", "removed"]);
  expect(rows[0]).toHaveTextContent("2AddedRush fee");
  expect(rows[0]).toHaveTextContent("+50.00");
  expect(rows[1]).toHaveTextContent("3RemovedTravel");
  expect(rows[1]).toHaveTextContent("−80.00");
  await expectNoAxeViolations(container);
});

it("says when nothing printed changed", () => {
  renderWithIntl(
    <DiffView
      diff={{
        ...DIFF,
        header: {},
        taxes: {},
        lines: [],
        totals: {
          total: { before: "1017.00", after: "1017.00", delta: "0.00" },
          tax_total: { before: "117.00", after: "117.00", delta: "0.00" },
        },
      }}
    />,
  );
  expect(screen.getByText(/Nothing printed on the invoice changed/)).toBeVisible();
  expect(screen.getByText("Total 0.00 · tax 0.00")).toBeVisible();
});

it("subtracts in cents", () => {
  expect(difference("13.05", "13.10")).toBe("-0.05");
  expect(difference("900.00", "1000.00")).toBe("-100.00");
  expect(difference(null, "80.00")).toBe("-80.00");
});

function serve() {
  const calls: { url: string; method: string; body: unknown }[] = [];
  const handler = invoiceHandler(calls, (url, method) => {
    if (url.endsWith(`/invoices/${INVOICE_ID}`) && method === "GET") return { body: revised() };
    if (url.endsWith("/revisions") && method === "GET") return { body: LIST };
    if (url.includes("/revisions/1/diff")) return { body: DIFF };
    return undefined;
  });
  vi.stubGlobal("fetch", vi.fn(serveJson(handler)));
  return calls;
}

it("a superseded revision shows what changed in the next one", async () => {
  const calls = serve();
  renderWithIntl(<InvoiceScreen org={ORG} id={INVOICE_ID} revision={0} />);
  expect(
    await screen.findByRole("region", { name: "What changed from 101 to 101-1" }),
  ).toBeVisible();
  expect(calls.some((c) => c.url.endsWith("/revisions/1/diff?against=0"))).toBe(true);
});

it("the history compares a revision with the one before", async () => {
  serve();
  renderWithIntl(<InvoiceScreen org={ORG} id={INVOICE_ID} />);
  const history = await screen.findByRole("region", { name: "History" });
  await userEvent.click(within(history).getByRole("button", { name: "Compare 101 with 101-1" }));
  const dialog = await screen.findByRole("dialog", { name: "Compare 101 with 101-1" });
  expect(
    await within(dialog).findByRole("region", { name: "What changed from 101 to 101-1" }),
  ).toBeVisible();
  await expectNoAxeViolations(dialog);
});
