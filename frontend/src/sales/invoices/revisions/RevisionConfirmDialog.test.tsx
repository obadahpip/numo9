import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl, testFormatMessage } from "@/test/intl";

import { INVOICE_ID, ORG, invoiceHandler, serveJson } from "../fixtures";
import { InvoiceScreen } from "../InvoiceScreen";
import { LIST, PREVIEW, posted, revised, row, ROW_1 } from "./fixtures";
import { RevisionConfirmDialog, deltaItems } from "./RevisionConfirmDialog";

/**
 * D-03b-T19 — Save revision shows what saving posts, from the server's preview (the revision run
 * and rolled back): "AR for Acme −113.00 · GST/HST −13.00 · Reverses JE 1045 · Posts JE 1046".
 * Back to editing (the focused, safe button) saves nothing; Confirm saves what was previewed.
 */
const replace = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace, push: replace }) }));
afterEach(() => vi.unstubAllGlobals());

function serve() {
  const calls: { url: string; method: string; body: unknown }[] = [];
  const handler = invoiceHandler(calls, (url, method) => {
    if (url.endsWith(`/invoices/${INVOICE_ID}`) && method === "GET") return { body: posted() };
    if (url.endsWith("/revisions/preview")) return { body: PREVIEW };
    if (url.endsWith("/revisions") && method === "GET")
      return { body: { ...LIST, current: 0, revisions: [row()] } };
    if (url.endsWith("/revisions") && method === "POST")
      return { status: 201, body: { revision: ROW_1, invoice: revised() } };
    return undefined;
  });
  vi.stubGlobal("fetch", vi.fn(serveJson(handler)));
  return calls;
}

async function confirmation() {
  renderWithIntl(<InvoiceScreen org={ORG} id={INVOICE_ID} />);
  await screen.findByRole("heading", { name: "Invoice 101" });
  await userEvent.click(screen.getByRole("button", { name: "Revise" }));
  await userEvent.click(screen.getByRole("button", { name: "Quantity" }));
  await userEvent.click(screen.getByRole("button", { name: "Save revision" }));
  return screen.findByRole("dialog", { name: "Save revision 101-1?" });
}

it("shows the server preview's deltas; Back to editing is focused and saves nothing", async () => {
  const calls = serve();
  const dialog = await confirmation();
  const deltas = within(dialog).getByRole("list", { name: "Ledger changes" });
  expect(deltas).toHaveAttribute(
    "data-revision-deltas",
    "AR for Acme −113.00 · GST/HST −13.00 · Reverses JE 1045 · Posts JE 1046",
  );
  expect(
    within(deltas)
      .getAllByRole("listitem")
      .map((li) => li.textContent),
  ).toEqual(["AR for Acme −113.00", "·GST/HST −13.00", "·Reverses JE 1045", "·Posts JE 1046"]);
  expect(dialog).toHaveTextContent("Invoice total 1,130.00 → 1,017.00 (−113.00).");
  const back = within(dialog).getByRole("button", { name: "Back to editing" });
  await waitFor(() => expect(back).toHaveFocus());

  const preview = calls.find((c) => c.url.endsWith("/revisions/preview"))!;
  expect(preview.body).toMatchObject({ reason: "Quantity" });
  await userEvent.click(back);
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(calls.some((c) => c.url.endsWith("/revisions") && c.method === "POST")).toBe(false);
  expect(screen.getByRole("region", { name: "Revising invoice 101" })).toBeVisible();
});

it("Confirm saves exactly what was previewed", async () => {
  const calls = serve();
  const dialog = await confirmation();
  await userEvent.click(within(dialog).getByRole("button", { name: "Save revision 101-1" }));
  expect(
    await screen.findByText("Revision 101-1 saved. The previous version stays in history."),
  ).toBeVisible();
  const previewed = calls.find((c) => c.url.endsWith("/revisions/preview"))!.body;
  const saved = calls.find((c) => c.url.endsWith("/revisions") && c.method === "POST")!.body;
  expect(saved).toEqual(previewed);
});

it("names each tax account, the credit released and the late adjustment", () => {
  const fm = testFormatMessage();
  const preview = {
    ...PREVIEW,
    tax: [
      { account: "2200", name: "GST/HST payable", role: "gst_hst_payable", delta: "-5.00" },
      { account: "2210", name: "PST payable", role: "pst_payable", delta: "-7.00" },
    ],
    ar: { ...PREVIEW.ar, delta: "12.00" },
    credit_released: "113.00",
    late_adjustment: true,
  };
  expect(deltaItems(preview, fm, "en-CA")).toEqual([
    "AR for Acme +12.00",
    "GST/HST −5.00",
    "PST −7.00",
    "Reverses JE 1045",
    "Posts JE 1046",
  ]);
  renderWithIntl(
    <RevisionConfirmDialog preview={preview} busy={false} onConfirm={vi.fn()} onCancel={vi.fn()} />,
  );
  const dialog = screen.getByRole("dialog");
  expect(dialog).toHaveTextContent(
    "113.00 already paid is more than the new total: it will be held as customer credit for Acme.",
  );
  expect(dialog).toHaveTextContent(
    "The tax difference is reported on the next open GST/HST return.",
  );
});
