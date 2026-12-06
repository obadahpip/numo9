import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";

import { payPage, paymentStatus, TOKEN } from "./fixtures";
import { PayPage } from "./PayPage";

/**
 * P-02-T12 / T13 / T14 — the public pay page: the current revision with the "updated to" banner,
 * one "Pay $1,017.00" button, Stripe's Payment Element mounted with the session secret on the
 * connected account, pre-confirm check then confirm → receipt with "Download receipt (PDF)" (the
 * stored file); a revision during checkout → amber banner and the new amount, no charge; paid,
 * voided, expired, unavailable and pending-PAD states; unknown link; live status region; axe.
 */
const confirm = vi.fn();
const mounts: unknown[] = [];
vi.mock("./stripeClient", () => ({
  mountPaymentElement: (el: HTMLElement, options: unknown) => {
    mounts.push(options);
    el.textContent = "Stripe Payment Element";
    return Promise.resolve({ confirm, destroy: () => undefined });
  },
}));
afterEach(() => {
  vi.unstubAllGlobals();
  confirm.mockReset();
  mounts.length = 0;
});

function serve(handler: (url: string, init?: RequestInit) => { status?: number; body: unknown }) {
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        calls.push(`${init?.method ?? "GET"} ${url}`);
        return handler(url, init);
      }),
    ),
  );
  return calls;
}

it("pays the current revision and shows the receipt", async () => {
  confirm.mockResolvedValue({ status: "succeeded" });
  const calls = serve((url) => {
    if (url.endsWith("/intent"))
      return {
        body: { payment: "p1", client_secret: "pi_1_secret_x", amount: "1017.00", currency: "CAD" },
      };
    if (url.endsWith("/confirm")) return { body: { ok: true } };
    if (url.includes("/status")) return { body: paymentStatus() };
    return { body: payPage() };
  });
  const { container } = renderWithIntl(<PayPage token={TOKEN} />);
  expect(
    await screen.findByRole("heading", { name: "Maple & Pine Supply Co." }),
  ).toBeInTheDocument();
  expect(screen.getByRole("note")).toHaveTextContent(
    "This invoice was updated to INV-0101-1 on 2026-12-02",
  );
  const button = await screen.findByRole("button", { name: "Pay $1,017.00" });
  await waitFor(() => expect(button).toBeEnabled());
  expect(mounts[0]).toMatchObject({
    publishableKey: "pk_test_pub",
    stripeAccount: "acct_1QmapleTEST0001",
    clientSecret: "pi_1_secret_x",
  });
  expect(screen.getByRole("status")).toHaveTextContent("Ready to pay.");
  await expectNoAxeViolations(container);
  await userEvent.click(button);
  expect(await screen.findByRole("heading", { name: "Payment received" })).toBeInTheDocument();
  expect(calls.indexOf(`POST /api/v1/public/pay/${TOKEN}/confirm`)).toBeLessThan(
    calls.findIndex((c) => c.includes("/status")),
  );
  expect(confirm).toHaveBeenCalledTimes(1);
  const download = screen.getByRole("link", { name: "Download receipt (PDF)" });
  expect(download).toHaveAttribute("href", `/api/v1/public/pay/${TOKEN}/receipt?payment=p1`);
  expect(screen.getByText("R-2026-0001")).toBeInTheDocument();
  await expectNoAxeViolations(container);
});

it("a revision during checkout charges nothing and shows the new amount", async () => {
  serve((url) => {
    if (url.endsWith("/intent"))
      return { body: { payment: "p1", client_secret: "s", amount: "1017.00", currency: "CAD" } };
    if (url.endsWith("/confirm"))
      return {
        status: 409,
        body: {
          code: "payments.pay.revision_changed",
          detail: "This invoice changed while you were paying.",
          page: payPage({
            invoice: {
              ...payPage().invoice!,
              balance: "904.00",
              total: "904.00",
              number: "INV-0101-2",
            },
          }),
        },
      };
    return { body: payPage() };
  });
  renderWithIntl(<PayPage token={TOKEN} />);
  const button = await screen.findByRole("button", { name: "Pay $1,017.00" });
  await waitFor(() => expect(button).toBeEnabled());
  await userEvent.click(button);
  expect(await screen.findByRole("alert")).toHaveTextContent("Nothing was charged");
  expect(await screen.findByRole("button", { name: "Pay $904.00" })).toBeInTheDocument();
  expect(confirm).not.toHaveBeenCalled();
});

it.each([
  ["paid", payPage({ state: "paid" }), "Paid in full."],
  ["void", payPage({ state: "void" }), "This invoice was cancelled."],
  [
    "expired",
    payPage({ state: "expired", invoice: null, payment: null, superseded: null }),
    "This payment link has expired. Ask Maple & Pine Supply Co. for a new link.",
  ],
  [
    "unavailable",
    payPage({ payment: { ...payPage().payment!, available: false } }),
    "Online payment isn't available right now.",
  ],
  [
    "pending",
    payPage({ payment: { ...payPage().payment!, pending: { count: 1, amount: "1017.00" } } }),
    "Your bank payment of $1,017.00 is processing.",
  ],
])("renders the %s state", async (_name, data, text) => {
  serve(() => ({ body: data }));
  const { container } = renderWithIntl(<PayPage token={TOKEN} />);
  expect(await screen.findByText(new RegExp(text.replace(/[.$()]/g, "\\$&")))).toBeInTheDocument();
  await expectNoAxeViolations(container);
});

it("an unknown link says so", async () => {
  serve(() => ({ status: 404, body: {} }));
  renderWithIntl(<PayPage token="nope" />);
  expect(await screen.findByText("This payment link isn't valid.")).toBeInTheDocument();
});
