import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { INVOICE_ID, ORG, invoiceHandler, serveJson } from "../fixtures";
import { InvoiceScreen } from "../InvoiceScreen";
import { LIST, PREVIEW, posted, revised, row, ROW_1 } from "./fixtures";

/**
 * D-03b-T18 — Edit on a posted invoice opens revision mode: the notice (§3.4 flow 2 text), the
 * reason chips and the required reason — Save revision without one names the field, focuses it
 * and sends nothing; with one the revision is saved against the version opened (If-Match). A
 * filed-period refusal offers the late adjustment; Cancel puts the invoice back.
 */
const replace = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace, push: replace }) }));
afterEach(() => vi.unstubAllGlobals());

type Call = { url: string; method: string; body: unknown; headers?: HeadersInit };

function serve(extra?: Parameters<typeof invoiceHandler>[1]) {
  const calls: Call[] = [];
  const handler = invoiceHandler(calls, (url, method) => {
    const special = extra?.(url, method);
    if (special) return special;
    if (url.endsWith(`/invoices/${INVOICE_ID}`) && method === "GET") return { body: posted() };
    if (url.endsWith("/revisions/preview")) return { body: PREVIEW };
    if (url.endsWith("/revisions") && method === "GET")
      return { body: { ...LIST, current: 0, revisions: [row()] } };
    return undefined;
  });
  const fetcher = vi.fn(serveJson(handler));
  vi.stubGlobal("fetch", fetcher);
  return { calls, fetcher };
}

function headersOf(fetcher: ReturnType<typeof vi.fn>, path: string): Headers {
  const call = fetcher.mock.calls.find(
    ([url, init]) => String(url).endsWith(path) && (init as RequestInit)?.method === "POST",
  );
  return new Headers((call?.[1] as RequestInit | undefined)?.headers);
}

async function startRevision() {
  renderWithIntl(<InvoiceScreen org={ORG} id={INVOICE_ID} />);
  await screen.findByRole("heading", { name: "Invoice 101" });
  const bar = screen.getByRole("toolbar", { name: "Invoice actions" });
  await userEvent.click(within(bar).getByRole("button", { name: "Revise" }));
  return screen.getByRole("region", { name: "Revising invoice 101" });
}

it("opens revision mode with the notice, chips and an editable form", async () => {
  serve();
  const mode = await startRevision();
  expect(mode).toHaveTextContent(
    "Editing a posted invoice creates revision 101-1. The original stays in history.",
  );
  const chips = within(mode).getByRole("group", { name: "What changed" });
  expect(
    within(chips)
      .getAllByRole("button")
      .map((b) => b.textContent),
  ).toEqual(["Price correction", "Quantity", "Tax", "Other"]);
  expect(screen.getByRole("group", { name: "Invoice details" })).toBeEnabled();
  expect(screen.queryByRole("note")).toBeNull();
  expect(screen.getByRole("toolbar", { name: "Revision actions" })).toBeVisible();
  expect(screen.queryByRole("toolbar", { name: "Invoice actions" })).toBeNull();
});

it("cannot save without a reason", async () => {
  const { calls } = serve();
  const mode = await startRevision();
  await userEvent.click(screen.getByRole("button", { name: "Save revision" }));
  const reason = within(mode).getByRole("textbox", { name: "Reason for the revision" });
  expect(reason).toHaveAccessibleDescription(/Say why the invoice is revised\./);
  expect(reason).toHaveAttribute("aria-invalid", "true");
  expect(reason).toHaveFocus();
  expect(calls.some((c) => c.url.includes("/revisions") && c.method === "POST")).toBe(false);

  await userEvent.type(reason, "   ");
  await userEvent.click(screen.getByRole("button", { name: "Save revision" }));
  expect(calls.some((c) => c.url.includes("/revisions") && c.method === "POST")).toBe(false);
});

it("a chip fills the reason; the revision is saved against the version opened", async () => {
  const { calls, fetcher } = serve((url, method) =>
    url.endsWith("/revisions") && method === "POST"
      ? { status: 201, body: { revision: ROW_1, invoice: revised() } }
      : undefined,
  );
  const mode = await startRevision();
  await userEvent.click(within(mode).getByRole("button", { name: "Price correction" }));
  expect(within(mode).getByRole("button", { name: "Price correction" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  const reason = within(mode).getByRole("textbox", { name: "Reason for the revision" });
  expect(reason).toHaveValue("Price correction");
  const price = screen.getByRole("textbox", { name: "Unit price, line 1" });
  await userEvent.clear(price);
  await userEvent.type(price, "225");
  await userEvent.click(screen.getByRole("button", { name: "Save revision" }));
  const dialog = await screen.findByRole("dialog", { name: "Save revision 101-1?" });
  await userEvent.click(within(dialog).getByRole("button", { name: "Save revision 101-1" }));

  expect(
    await screen.findByText("Revision 101-1 saved. The previous version stays in history."),
  ).toBeVisible();
  const saved = calls.find((c) => c.url.endsWith("/revisions") && c.method === "POST")!;
  expect(saved.body).toMatchObject({
    reason: "Price correction",
    lines: [{ description: "Design consultation", unit_price: "225.00" }],
  });
  expect(saved.body).not.toHaveProperty("late_adjustment");
  expect(headersOf(fetcher, "/revisions").get("If-Match")).toBe('"v4"');
  expect(screen.queryByRole("region", { name: /Revising invoice/ })).toBeNull();
  expect(screen.getByRole("group", { name: "Invoice details" })).toBeDisabled();
});

it("'Other' asks for words; a filed period offers the late adjustment", async () => {
  const { calls } = serve((url, method) =>
    url.includes("/revisions") && method === "POST"
      ? {
          status: 400,
          body: {
            code: "sales.invoice.filed_period",
            detail: "The GST/HST period 1 Jul 2026 – 30 Sep 2026 is filed.",
          },
        }
      : undefined,
  );
  const mode = await startRevision();
  await userEvent.click(within(mode).getByRole("button", { name: "Other" }));
  const reason = within(mode).getByRole("textbox", { name: "Reason for the revision" });
  expect(reason).toHaveValue("");
  expect(reason).toHaveFocus();
  await userEvent.type(reason, "Customer asked for the PO number");
  await userEvent.click(screen.getByRole("button", { name: "Save revision" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("1 Jul 2026 – 30 Sep 2026 is filed");
  await userEvent.click(within(mode).getByRole("checkbox", { name: /late adjustment/ }));
  await userEvent.click(screen.getByRole("button", { name: "Save revision" }));
  await waitFor(() =>
    expect(
      calls.filter((c) => c.url.includes("/revisions") && c.method === "POST").at(-1)?.body,
    ).toMatchObject({
      reason: "Customer asked for the PO number",
      late_adjustment: true,
    }),
  );
});

it("Cancel revision puts the invoice back", async () => {
  serve();
  await startRevision();
  const reference = screen.getByRole("textbox", { name: "Reference" });
  await userEvent.clear(reference);
  await userEvent.type(reference, "changed");
  await userEvent.click(screen.getByRole("button", { name: "Cancel revision" }));
  expect(screen.getByRole("textbox", { name: "Reference" })).toHaveValue("PO-778");
  expect(screen.getByRole("group", { name: "Invoice details" })).toBeDisabled();
  expect(screen.getByRole("toolbar", { name: "Invoice actions" })).toBeVisible();
});

it("a draft or void invoice has no Edit", async () => {
  serve((url, method) =>
    url.endsWith(`/invoices/${INVOICE_ID}`) && method === "GET"
      ? { body: posted({ status: "void", status_label: "Void" }) }
      : undefined,
  );
  renderWithIntl(<InvoiceScreen org={ORG} id={INVOICE_ID} />);
  await screen.findByRole("heading", { name: "Invoice 101" });
  expect(screen.queryByRole("button", { name: "Revise" })).toBeNull();
});
