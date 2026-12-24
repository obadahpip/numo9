import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl, testFormatMessage } from "@/test/intl";

import { INVOICE_ID, ORG, invoiceHandler, serveJson } from "../fixtures";
import { InvoiceScreen } from "../InvoiceScreen";
import { DIFF, LIST, PREVIEW, ROW_1, posted, revised, row } from "./fixtures";
import { inputText, minutesSince } from "./RevisionConflictDialog";

/**
 * D-03b-T22 — a second editor saves against a stale version: 409, and the conflict dialog says
 * who saved which revision when ("Dana Fox saved revision 101-1 2 minutes ago — reload to
 * continue"). The editor's own input is never lost: shown as text, "Copy my changes" (focused)
 * puts it on the clipboard; "View their changes" shows their diff; "Reload" loads their version
 * and keeps revising with the reason, so the next save goes against the new version.
 */
const replace = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace, push: replace }) }));
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const CONFLICT = {
  status: 409,
  body: {
    code: "sales.revision.conflict",
    detail: "Someone else revised 101 since you opened it: reload it to see their changes.",
    version: 5,
  },
};

function serve({ onPreview = true } = {}) {
  const state = { reloaded: false, saves: 0 };
  const theirs = { ...ROW_1, created_at: new Date(Date.now() - 2 * 60_000 - 5_000).toISOString() };
  const calls: { url: string; method: string; body: unknown }[] = [];
  const handler = invoiceHandler(calls, (url, method) => {
    if (url.endsWith(`/invoices/${INVOICE_ID}`) && method === "GET")
      return { body: state.reloaded ? revised() : posted() };
    if (url.endsWith("/revisions") && method === "GET")
      return { body: { ...LIST, revisions: [theirs, row({ current: false })] } };
    if (url.includes("/revisions/1/diff")) return { body: DIFF };
    if (url.endsWith("/revisions/preview"))
      return onPreview && !state.reloaded ? CONFLICT : { body: PREVIEW };
    if (url.endsWith("/revisions") && method === "POST") {
      state.saves += 1;
      return state.reloaded
        ? {
            status: 201,
            body: {
              revision: { ...ROW_1, revision: 2, number_display: "101-2" },
              invoice: revised({ version: 6 }),
            },
          }
        : CONFLICT;
    }
    return undefined;
  });
  const fetcher = vi.fn(serveJson(handler));
  vi.stubGlobal("fetch", fetcher);
  return { calls, state, fetcher };
}

async function conflict() {
  renderWithIntl(<InvoiceScreen org={ORG} id={INVOICE_ID} />);
  await screen.findByRole("heading", { name: "Invoice 101" });
  await userEvent.click(screen.getByRole("button", { name: "Revise" }));
  await userEvent.click(screen.getByRole("button", { name: "Price correction" }));
  const reference = screen.getByRole("textbox", { name: "Reference" });
  await userEvent.clear(reference);
  await userEvent.type(reference, "PO-900");
  await userEvent.click(screen.getByRole("button", { name: "Save revision" }));
  return screen.findByRole("dialog", { name: "Someone else saved this invoice" });
}

it("names who saved; keeps and copies the editor's own input", async () => {
  serve();
  const writeText = vi.fn().mockResolvedValue(undefined);
  vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } });
  const dialog = await conflict();
  await waitFor(() =>
    expect(dialog).toHaveAccessibleDescription(
      "Dana Fox saved revision 101-1 2 minutes ago — reload to continue.",
    ),
  );
  const mine = within(dialog).getByRole("textbox", { name: "Your changes (not saved)" });
  expect(mine).toHaveAttribute("readonly");
  expect((mine as HTMLTextAreaElement).value).toContain("Reason: Price correction");
  expect((mine as HTMLTextAreaElement).value).toContain("Reference: PO-900");
  const copy = within(dialog).getByRole("button", { name: "Copy my changes" });
  await waitFor(() => expect(copy).toHaveFocus());
  await userEvent.click(copy);
  expect(writeText).toHaveBeenCalledWith((mine as HTMLTextAreaElement).value);
  expect(within(dialog).getByRole("status")).toHaveTextContent(
    "Your changes are on the clipboard.",
  );

  await userEvent.keyboard("{Escape}"); // a decision is needed: Esc doesn't drop the input
  expect(screen.getByRole("dialog", { name: "Someone else saved this invoice" })).toBeVisible();
});

it("View their changes shows their revision's diff", async () => {
  serve();
  const dialog = await conflict();
  await userEvent.click(await within(dialog).findByRole("button", { name: "View their changes" }));
  expect(
    await within(dialog).findByRole("region", { name: "What changed from 101 to 101-1" }),
  ).toBeVisible();
});

it("Reload loads their version and keeps revising with the reason", async () => {
  const { state, fetcher } = serve();
  const dialog = await conflict();
  state.reloaded = true;
  await userEvent.click(within(dialog).getByRole("button", { name: "Reload" }));
  expect(
    await screen.findByText(
      "Reloaded 101-1. You're still revising it: apply your changes again and save.",
    ),
  ).toBeVisible();
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(screen.getByRole("heading", { name: "Invoice 101-1" })).toBeVisible();
  const mode = screen.getByRole("region", { name: "Revising invoice 101-1" });
  expect(mode).toHaveTextContent("creates revision 101-2");
  expect(within(mode).getByRole("textbox", { name: "Reason for the revision" })).toHaveValue(
    "Price correction",
  );

  await userEvent.click(screen.getByRole("button", { name: "Save revision" }));
  const confirm = await screen.findByRole("dialog", { name: "Save revision 101-1?" });
  await userEvent.click(within(confirm).getByRole("button", { name: "Save revision 101-1" }));
  await screen.findByText(/Revision 101-2 saved/);
  const saved = fetcher.mock.calls.filter(
    ([url, init]) => String(url).endsWith("/revisions") && (init as RequestInit)?.method === "POST",
  );
  expect(new Headers((saved.at(-1)![1] as RequestInit).headers).get("If-Match")).toBe('"v5"');
});

it("a conflict on save (after the preview) opens the dialog too; a dead clipboard says so", async () => {
  serve({ onPreview: false });
  vi.stubGlobal("navigator", {
    ...navigator,
    clipboard: { writeText: vi.fn().mockRejectedValue(new Error("denied")) },
  });
  renderWithIntl(<InvoiceScreen org={ORG} id={INVOICE_ID} />);
  await screen.findByRole("heading", { name: "Invoice 101" });
  await userEvent.click(screen.getByRole("button", { name: "Revise" }));
  await userEvent.click(screen.getByRole("button", { name: "Tax" }));
  await userEvent.click(screen.getByRole("button", { name: "Save revision" }));
  const confirm = await screen.findByRole("dialog", { name: "Save revision 101-1?" });
  await userEvent.click(within(confirm).getByRole("button", { name: "Save revision 101-1" }));
  const dialog = await screen.findByRole("dialog", { name: "Someone else saved this invoice" });
  await userEvent.click(within(dialog).getByRole("button", { name: "Copy my changes" }));
  expect(within(dialog).getByRole("status")).toHaveTextContent(
    "The clipboard isn't available: select the text above and copy it.",
  );
  expect(within(dialog).getByRole("textbox", { name: "Your changes (not saved)" })).toHaveFocus();
});

it("writes the input as plain text", () => {
  const text = inputText(testFormatMessage(), "101", {
    reason: "Quantity",
    date: "2026-11-02",
    reference: "",
    lines: [
      {
        description: "Design",
        quantity: "9",
        unit_price: "100.00",
        discount_type: "percent",
        discount_value: "10",
        account: null,
        tax_code: null,
      },
    ],
  });
  expect(text.split("\n")).toEqual([
    "My revision of invoice 101 (not saved)",
    "Reason: Quantity",
    "Invoice date: 2026-11-02",
    "Line 1: Design — 9 × 100.00, discount 10%",
  ]);
  expect(minutesSince("2026-11-02T15:30:00Z", Date.parse("2026-11-02T15:32:59Z"))).toBe(2);
  expect(minutesSince("2026-11-02T15:30:00Z", Date.parse("2026-11-02T15:29:00Z"))).toBe(0);
});
