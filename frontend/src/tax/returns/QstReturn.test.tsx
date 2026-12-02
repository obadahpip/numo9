import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { CHECKLIST_BLOCKED, QST_RETURN_ID, qstReturn } from "./fixtures";
import { ReturnWorksheet } from "./ReturnWorksheet";
import { ReturnsScreen } from "./ReturnsScreen";

/**
 * G-04-T08 — the QST return on the shared worksheet: the FPZ-500 lines with Revenu Québec's
 * labels and totals from the answer, the typed lines (204, 207, 210, 211), a line click lists
 * its documents, the "Ready to file" checklist lists the blockers, the mark-as-filed dialog
 * names Revenu Québec; the QST returns screen uses the QST route and registrations.
 */
const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));
afterEach(() => vi.unstubAllGlobals());

const DOCS = [
  {
    entry: "e1",
    number: "INV-0001",
    contact: "Épicerie Beaubien",
    date: "2026-06-10",
    url: "/o/acme/sales/invoices/1",
    amount: "99.75",
  },
];

function serve(calls: string[], first = qstReturn(), checklist: unknown = CHECKLIST_BLOCKED) {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        calls.push(`${init?.method ?? "GET"} ${url}`);
        if (url.includes("/drill")) return { body: { line: "203", documents: DOCS } };
        if (url.endsWith("/checklist")) return { body: checklist };
        if (init?.method === "POST") return { body: first };
        return { body: first };
      }),
    ),
  );
}

it("lays out the QST lines from the answer, with their totals and typed lines", async () => {
  serve([]);
  const { container } = renderWithIntl(<ReturnWorksheet org="acme" id={QST_RETURN_ID} />);
  expect(await screen.findByRole("heading", { name: /^QST return/, level: 1 })).toBeVisible();
  const table = await screen.findByTestId("return-lines");
  const net = table.querySelector<HTMLElement>('tr[data-line="209"]')!;
  expect(within(net).getByText("Net QST")).toBeVisible();
  expect(within(net).getByText("$54.86")).toBeVisible();
  expect(net).toHaveClass("font-semibold");
  expect(table.querySelector('tr[data-line="215"]')).not.toHaveClass("font-semibold");
  for (const line of ["204", "207", "210", "211"]) {
    expect(screen.getByRole("textbox", { name: `Amount for line ${line}` })).toBeVisible();
  }
  expect(screen.queryByRole("textbox", { name: "Amount for line 110" })).toBeNull();
  expect(screen.getByTestId("return-form")).toHaveTextContent(
    "Form FPZ-500 (FPZ-500-V) · edition not confirmed yet",
  );
  for (const [name, tail] of [
    ["PDF", "pdf"],
    ["CSV", "csv"],
    ["XLSX", "xlsx"],
  ]) {
    expect(screen.getByRole("link", { name })).toHaveAttribute(
      "href",
      `/api/v1/o/acme/tax/returns/${QST_RETURN_ID}/${tail}`,
    );
  }
  expect(screen.getByRole("link", { name: "All returns" })).toHaveAttribute(
    "href",
    "/o/acme/tax/returns/qst",
  );
  await expectNoAxeViolations(container);
});

it("a line click lists the documents behind it", async () => {
  const calls: string[] = [];
  serve(calls);
  renderWithIntl(<ReturnWorksheet org="acme" id={QST_RETURN_ID} />);
  await userEvent.click(
    await screen.findByRole("button", { name: "Show the documents behind line 203" }),
  );
  const drawer = await screen.findByRole("dialog", {
    name: "Line 203: QST collected or collectible",
  });
  const docs = await within(drawer).findByTestId("drill-documents");
  expect(within(docs).getByRole("link", { name: "INV-0001" })).toBeVisible();
  expect(calls.some((c) => c.endsWith(`/tax/returns/${QST_RETURN_ID}/drill?line=203`))).toBe(true);
});

it("the ready-to-file checklist lists the blockers and warnings", async () => {
  serve([]);
  renderWithIntl(<ReturnWorksheet org="acme" id={QST_RETURN_ID} />);
  const box = await screen.findByTestId("return-checklist");
  expect(box).toHaveAttribute("data-ready", "false");
  expect(within(box).getByText("Fix these before filing:")).toBeVisible();
  const bank = box.querySelector<HTMLElement>('li[data-code="bank_uncoded"]')!;
  expect(within(bank).getByText("Blocker")).toBeVisible();
  expect(within(bank).getByText("Bank statement lines in the period not coded: 2")).toBeVisible();
  expect(within(bank).getByRole("link", { name: "Review" })).toHaveAttribute(
    "href",
    "/o/acme/banking",
  );
  expect(box.querySelector('li[data-code="draft_invoices"]')).toBeNull(); // passing: not listed
  expect(within(box).getByText("Warning")).toBeVisible();
});

it("a clean checklist says nothing blocks filing; a filed return has none", async () => {
  serve([], qstReturn(), { ready: true, difference: "0.00", items: [] });
  renderWithIntl(<ReturnWorksheet org="acme" id={QST_RETURN_ID} />);
  expect(await screen.findByText("Nothing blocks filing this return.")).toBeVisible();
});

it("mark as filed names Revenu Québec on a reviewed QST return", async () => {
  serve([], qstReturn({ status: "reviewed", reviewed_by: { id: "u2", name: "Sam Patel" } }));
  renderWithIntl(<ReturnWorksheet org="acme" id={QST_RETURN_ID} />);
  await userEvent.click(await screen.findByRole("button", { name: "Mark as filed" }));
  const dialog = await screen.findByRole("dialog", { name: "Mark the return as filed" });
  expect(within(dialog).getByText(/File the return with Revenu Québec/)).toBeVisible();
  expect(within(dialog).getByLabelText("Confirmation number")).toBeVisible();
  expect(within(dialog).getByLabelText("Filed on")).toBeVisible();
});

it("the QST returns screen lists the QST registration's periods and prepares on the QST route", async () => {
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        calls.push(`${init?.method ?? "GET"} ${url}`);
        if (url.endsWith("/tax/registrations"))
          return {
            body: {
              results: [
                { id: "reg-rt", type: "rt", number: "123456782RT0001", display_number: "" },
                { id: "reg-qst", type: "qst", number: "1234567890TQ0001", display_number: "" },
              ],
            },
          };
        if (url.includes("/periods"))
          return {
            body: {
              results: [
                {
                  id: "per-jun",
                  start: "2026-06-01",
                  end: "2026-06-30",
                  kind: "regular",
                  frequency: "monthly",
                  due_date: "2026-07-31",
                  status: "open",
                },
              ],
            },
          };
        if (url.endsWith("/tax/returns/qst") && init?.method === "POST")
          return { status: 201, body: qstReturn() };
        return { body: { returns: [] } };
      }),
    ),
  );
  renderWithIntl(<ReturnsScreen org="acme" kind="qst" />);
  expect(await screen.findByRole("heading", { name: "QST returns" })).toBeVisible();
  expect(screen.getByTestId("returns-other-kind")).toHaveAttribute("href", "/o/acme/tax/returns");
  await userEvent.click(await screen.findByRole("button", { name: "Prepare return" }));
  await waitFor(() => expect(push).toHaveBeenCalledWith(`/o/acme/tax/returns/${QST_RETURN_ID}`));
  expect(calls).toContain("GET /api/v1/o/acme/tax/registrations/reg-qst/periods");
  expect(calls).toContain("POST /api/v1/o/acme/tax/returns/qst");
});
