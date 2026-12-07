import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";

import type { InvoiceOnline } from "./api";
import { ORG } from "./fixtures";
import { InvoiceOnlinePayments } from "./InvoiceOnlinePayments";

/**
 * P-02-T15 — the invoice page's online payments: the list with status chips and the revision paid,
 * the pending PAD note, creating a link (shown once, copy), regenerating and revoking (the link
 * turns "Revoked"); axe.
 */
const INVOICE = "0b1c2d3e-4f50-4617-8899-aabbccddeeff";
afterEach(() => vi.unstubAllGlobals());

function data(active = true): InvoiceOnline {
  return {
    available: true,
    payments: [
      {
        id: "p1",
        created_at: "2026-12-06T10:00:00Z",
        succeeded_at: "2026-12-06T10:01:00Z",
        method: "card",
        method_detail: "Visa •••• 4242",
        amount: "500.00",
        currency: "CAD",
        status: "succeeded",
        revision: "INV-0101-1",
        failure_message: "",
        receipt_number: "R-2026-0001",
      },
      {
        id: "p2",
        created_at: "2026-12-07T10:00:00Z",
        succeeded_at: null,
        method: "acss_debit",
        method_detail: "TD •••• 6789",
        amount: "517.00",
        currency: "CAD",
        status: "processing",
        revision: "INV-0101-1",
        failure_message: "",
        receipt_number: "",
      },
    ],
    pending: { count: 1, amount: "517.00" },
    links: [
      {
        id: "l1",
        hint: "TzY2",
        created_at: "2026-12-02T10:00:00Z",
        expires_at: null,
        allow_partial: false,
        revoked_at: active ? null : "2026-12-08T10:00:00Z",
        active,
        views: 3,
        last_viewed_at: null,
      },
    ],
  };
}

it("lists payments, pending PAD and manages the link", async () => {
  let active = true;
  const posts: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        if (init?.method === "POST") {
          posts.push(url);
          if (url.endsWith("/revoke")) {
            active = false;
            return { body: { link: data(false).links[0], url: null } };
          }
          return {
            status: url.endsWith("/links") ? 201 : 200,
            body: { link: data().links[0], url: "https://app.numo9.ca/pay/NEWTOKEN" },
          };
        }
        if (url.endsWith("/pay-link-setting"))
          return { body: { value: null, effective: true, source: "default", inherited: true } };
        return { body: data(active) };
      }),
    ),
  );
  const { container } = renderWithIntl(<InvoiceOnlinePayments org={ORG} invoice={INVOICE} />);
  expect(await screen.findByText("Visa •••• 4242")).toBeInTheDocument();
  expect(screen.getByText("Succeeded")).toBeInTheDocument();
  expect(screen.getAllByText("Payment pending").length).toBeGreaterThan(0);
  expect(screen.getByText(/\$517\.00 payment pending — not deducted/)).toBeInTheDocument();
  await expectNoAxeViolations(container);
  await userEvent.click(screen.getByRole("button", { name: "Create pay link" }));
  expect(await screen.findByDisplayValue("https://app.numo9.ca/pay/NEWTOKEN")).toBeInTheDocument();
  const row = container.querySelector("[data-pay-link]") as HTMLElement;
  await userEvent.click(within(row).getByRole("button", { name: "Revoke" }));
  await waitFor(() =>
    expect(container.querySelector("[data-pay-link]")).toHaveAttribute("data-pay-link", "inactive"),
  );
  expect(screen.getByText("Revoked")).toBeInTheDocument();
  expect(posts.some((u) => u.endsWith(`/online-payments/links/l1/revoke`))).toBe(true);
});

it("shows the chain pay link and issues a new one after it was revoked (D-08-T08)", async () => {
  const posts: string[] = [];
  const empty = { qr_svg: null, views: 0, last_viewed_at: null };
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        if (url.endsWith("/pay-link-setting"))
          return { body: { value: null, effective: true, source: "default", inherited: true } };
        if (init?.method === "POST") {
          posts.push(url);
          return {
            body: {
              ...data(),
              chain: { status: "active", url: "https://app.numo9.ca/pay/CHAIN2", ...empty },
            },
          };
        }
        return { body: { ...data(), chain: { status: "revoked", url: null, ...empty } } };
      }),
    ),
  );
  const { container } = renderWithIntl(<InvoiceOnlinePayments org={ORG} invoice={INVOICE} />);
  await userEvent.click(await screen.findByRole("button", { name: "Issue a new link" }));
  expect(await screen.findByDisplayValue("https://app.numo9.ca/pay/CHAIN2")).toBeInTheDocument();
  expect(container.querySelector("[data-chain-link]")).toHaveAttribute("data-chain-link", "active");
  expect(posts).toEqual([`/api/v1/o/${ORG}/invoices/${INVOICE}/online-payments/links/chain`]);
});
