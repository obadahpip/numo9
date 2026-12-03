import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";

import { DisposalDrawer } from "./DisposalDrawer";
import { DisposalList } from "./DisposalList";
import { ASSET, ORG, disposal, preview } from "./fixtures";

/**
 * I-05-T10 — the disposal drawer with its dual-book preview (wireframe i05-137): the preview fills
 * the accounting and tax-book columns and the summary sentence; Post sends exactly the previewed
 * values; a lock refusal is shown and Post stays disabled; the disposal list's Undo needs a
 * reason.
 */
afterEach(() => vi.unstubAllGlobals());

type Handler = (url: URL, init?: RequestInit) => { status?: number; body: unknown } | undefined;

function serve(handler: Handler) {
  const calls: { url: URL; method: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((raw, init) => {
        const url = new URL(raw, "http://x");
        const method = init?.method ?? "GET";
        calls.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : null });
        if (url.pathname.endsWith("/disposal-proceeds")) {
          return {
            body: {
              results: [
                {
                  kind: "invoice",
                  id: "inv-42",
                  label: "Invoice INV-0042",
                  date: "2026-06-15",
                  amount: "2000.00",
                  currency: "",
                  foreign: null,
                },
              ],
            },
          };
        }
        return handler(url, init) ?? { body: {} };
      }),
    ),
  );
  return calls;
}

it("shows both books side by side and posts what it previewed", async () => {
  const user = userEvent.setup();
  const onPosted = vi.fn();
  const calls = serve((url) => {
    if (url.pathname.endsWith("/dispose/preview")) return { body: preview() };
    if (url.pathname.endsWith("/dispose")) return { status: 201, body: disposal() };
    return undefined;
  });
  renderWithIntl(
    <DisposalDrawer
      org={ORG}
      asset={ASSET}
      open
      onOpenChange={() => undefined}
      onPosted={onPosted}
      initialDate="2026-06-15"
    />,
  );
  const dialog = await screen.findByRole("dialog", {
    name: "Dispose of FA-0007 · Showroom shelving",
  });
  expect(
    await within(dialog).findByText(
      "Accounting: loss 450.00 · Tax: reduces Class 8 UCC by 2,000.00",
    ),
  ).toBeInTheDocument();
  const accounting = dialog.querySelector('[data-disposal-book="accounting"]') as HTMLElement;
  expect(within(accounting).getByText(/Catch-up amortization \(3 months\)/)).toBeInTheDocument();
  expect(within(accounting).getByText("$150.00")).toBeInTheDocument();
  expect(within(accounting).getByText("$3,550.00")).toBeInTheDocument();
  expect(within(accounting).getByText("$2,450.00")).toBeInTheDocument();
  expect(within(accounting).getByText("Loss on disposal")).toBeInTheDocument();
  expect(within(accounting).getByText("($450.00)")).toBeInTheDocument();
  const tax = dialog.querySelector('[data-disposal-book="tax"]') as HTMLElement;
  expect(within(tax).getByText("Tax book")).toBeInTheDocument(); // the TAX BOOK label
  expect(within(tax).getByText("Class 8 · tax year 2026")).toBeInTheDocument();
  expect(within(tax).getByText("Class 8 UCC before")).toBeInTheDocument();
  expect(within(tax).getByText("$9,000.00")).toBeInTheDocument();
  expect(within(tax).getByText("$7,000.00")).toBeInTheDocument();
  expect(within(tax).getByText("None")).toBeInTheDocument();
  const journal = dialog.querySelector("[data-disposal-journal]") as HTMLElement;
  expect(within(journal).getAllByRole("row")).toHaveLength(8);
  expect(within(journal).getByText("2320 Asset disposal proceeds clearing")).toBeInTheDocument();
  expect(within(journal).getAllByText("Both books")).toHaveLength(2);

  // Choosing the invoice and a sale amount previews again with them.
  await user.selectOptions(within(dialog).getByLabelText("Proceeds received by"), "invoice:inv-42");
  await user.type(within(dialog).getByLabelText("Proceeds (CAD)"), "2000");
  await waitFor(() => {
    const last = calls.filter((c) => c.url.pathname.endsWith("/dispose/preview")).at(-1);
    expect(last?.body).toMatchObject({ invoice: "inv-42", proceeds: "2000" });
  });
  await within(dialog).findByText("Accounting: loss 450.00 · Tax: reduces Class 8 UCC by 2,000.00");
  await expectNoAxeViolations(dialog);
  const post = within(dialog).getByRole("button", { name: "Post disposal" });
  await waitFor(() => expect(post).toBeEnabled());
  await user.click(post);
  await waitFor(() => expect(onPosted).toHaveBeenCalledWith(disposal()));
  const posted = calls.find((c) => c.method === "POST" && c.url.pathname.endsWith("/dispose"));
  const previewed = calls.filter((c) => c.url.pathname.endsWith("/dispose/preview")).at(-1);
  expect(posted?.body).toEqual(previewed?.body); // what is posted is what was previewed
  expect(posted?.body).toMatchObject({
    disposal_date: "2026-06-15",
    kind: "sale",
    cost_pct: "100",
    invoice: "inv-42",
  });
}, 20000);

it("shows the lock refusal and keeps Post disabled", async () => {
  serve((url) => {
    if (url.pathname.endsWith("/dispose/preview"))
      return {
        status: 409,
        body: {
          code: "assets.disposal.locked",
          detail:
            "GL locked to 30 Jun 2026: a disposal dated 15 Jun 2026 can't be posted or reversed.",
        },
      };
    return undefined;
  });
  renderWithIntl(
    <DisposalDrawer
      org={ORG}
      asset={ASSET}
      open
      onOpenChange={() => undefined}
      onPosted={() => undefined}
      initialDate="2026-06-15"
    />,
  );
  expect(await screen.findByRole("alert")).toHaveTextContent(/^GL locked to 30 Jun 2026/);
  expect(screen.getByRole("button", { name: "Post disposal" })).toBeDisabled();
});

it("shows a field refusal under its field", async () => {
  serve((url) => {
    if (url.pathname.endsWith("/dispose/preview"))
      return {
        status: 400,
        body: {
          disposal_date: [
            "15 Jun 2099 is in the future: record the disposal when it has happened.",
          ],
        },
      };
    return undefined;
  });
  renderWithIntl(
    <DisposalDrawer
      org={ORG}
      asset={ASSET}
      open
      onOpenChange={() => undefined}
      onPosted={() => undefined}
      initialDate="2099-06-15"
    />,
  );
  expect(await screen.findByText(/is in the future/)).toBeInTheDocument();
  expect(screen.getByLabelText("Disposal date")).toHaveAttribute("aria-invalid", "true");
  expect(screen.getByRole("button", { name: "Post disposal" })).toBeDisabled();
});

it("lists disposals with Undo needing a reason, or why it can't", async () => {
  const user = userEvent.setup();
  let reversed = false;
  const calls = serve((url, init) => {
    if (url.pathname.endsWith("/reverse")) {
      reversed = true;
      return {
        body: disposal({ status: "reversed", status_label: "Reversed", can_reverse: false }),
      };
    }
    if (url.pathname.endsWith("/disposals") && (init?.method ?? "GET") === "GET")
      return {
        body: {
          results: reversed
            ? [disposal({ status: "reversed", status_label: "Reversed", can_reverse: false })]
            : [
                disposal(),
                disposal({
                  id: "d-2",
                  asset: { id: "a-3", number: "FA-0003", name: "Old till" },
                  kind: "scrap",
                  cost_pct: "40.00",
                  link: null,
                  can_reverse: false,
                  reverse_blocked: "GL locked to 31 Mar 2026: …",
                }),
              ],
        },
      };
    return undefined;
  });
  const onChanged = vi.fn();
  const { container } = renderWithIntl(<DisposalList org={ORG} onChanged={onChanged} />);
  const first = await screen.findByRole("row", { name: /FA-0007 Showroom shelving/ });
  expect(within(first).getByText("Sale · Invoice INV-0042")).toBeInTheDocument();
  expect(within(first).getByText("($450.00)")).toBeInTheDocument();
  expect(
    screen.getByRole("link", { name: "Disposal schedule (accounting and tax books)" }),
  ).toHaveAttribute("href", "/o/maple/reports/asset-disposals");
  const second = screen.getByRole("row", { name: /FA-0003 Old till/ });
  expect(within(second).getByText("40 %")).toBeInTheDocument();
  expect(within(second).getByText("GL locked to 31 Mar 2026: …")).toBeInTheDocument();
  expect(within(second).queryByRole("button", { name: "Undo disposal" })).toBeNull();
  await expectNoAxeViolations(container);
  await user.click(within(first).getByRole("button", { name: "Undo disposal" }));
  const dialog = await screen.findByRole("dialog", { name: "Undo the disposal of FA-0007" });
  const confirm = within(dialog).getByRole("button", { name: "Undo disposal" });
  expect(confirm).toBeDisabled();
  await user.type(
    within(dialog).getByLabelText("Reason (10 characters at least)"),
    "Sale fell through",
  );
  await user.click(confirm);
  expect(await screen.findByText("Disposal reversed.")).toBeInTheDocument();
  expect(onChanged).toHaveBeenCalled();
  const sent = calls.find((c) => c.url.pathname.endsWith("/disposals/d-1/reverse"));
  expect(sent?.body).toEqual({ reason: "Sale fell through" });
});
