import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";

import type { MandatePageData } from "./api";
import { MandatePage } from "./MandatePage";

/**
 * P-04-T09 — the public mandate page: organisation and contact, bank (PAD) / card choice, Stripe's
 * element in setup mode mounted on the connected account with the SetupIntent's secret, "Authorize
 * debits" → confirmSetup → status → "Automatic payments are set up — Td Canada Trust •••• 6789";
 * micro-deposits → verification pending; switching to card starts a card setup; expired and unknown
 * links; live status region; axe. Stripe.js is mocked (no network here).
 */
const TOKEN = "s3tUpT0k3nAbCdEfGhIjKlMnOpQrStUvWxYz0123456";
const confirm = vi.fn();
const mounts: { clientSecret: string; stripeAccount: string }[] = [];
vi.mock("../pay/stripeClient", () => ({
  mountSetupElement: (
    el: HTMLElement,
    options: { clientSecret: string; stripeAccount: string },
  ) => {
    mounts.push(options);
    el.textContent = "Stripe setup element";
    return Promise.resolve({ confirm, destroy: () => undefined });
  },
}));
afterEach(() => {
  vi.unstubAllGlobals();
  confirm.mockReset();
  mounts.length = 0;
});

function page(overrides: Partial<MandatePageData> = {}): MandatePageData {
  return {
    state: "ready",
    organisation: { name: "Maple & Pine Supply Co." },
    contact: "Birch Lane Bakery Ltd.",
    methods: ["acss_debit", "card"],
    available: true,
    publishable_key: "pk_test_pub",
    stripe_account: "acct_1QmapleTEST0001",
    mandate: { method: "acss_debit", status: "setup_pending", display_last4: "", bank_name: "" },
    ...overrides,
  };
}

function serve(after: MandatePageData) {
  const calls: string[] = [];
  let confirmed = false;
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        calls.push(`${init?.method ?? "GET"} ${url}`);
        if (url.endsWith("/setup")) {
          const method = (JSON.parse(String(init?.body)) as { method: string }).method;
          return { body: { client_secret: `seti_${method}_secret`, method } };
        }
        if (url.endsWith("/status")) {
          confirmed = true;
          return { body: after };
        }
        return { body: confirmed ? after : page() };
      }),
    ),
  );
  return calls;
}

it("authorizes a PAD mandate and shows the outcome", async () => {
  confirm.mockResolvedValue({ status: "succeeded" });
  const calls = serve(
    page({
      state: "active",
      mandate: {
        method: "acss_debit",
        status: "active",
        display_last4: "6789",
        bank_name: "Td Canada Trust",
      },
    }),
  );
  const { container } = renderWithIntl(<MandatePage token={TOKEN} />);
  expect(await screen.findByText("For Birch Lane Bakery Ltd.")).toBeInTheDocument();
  const button = await screen.findByRole("button", { name: "Authorize debits" });
  await waitFor(() => expect(button).toBeEnabled());
  expect(mounts[0]).toMatchObject({
    clientSecret: "seti_acss_debit_secret",
    stripeAccount: "acct_1QmapleTEST0001",
  });
  expect(screen.getByRole("status")).toHaveTextContent("Ready to authorize.");
  await expectNoAxeViolations(container);
  await userEvent.click(button);
  expect(
    await screen.findByText("Automatic payments are set up — Td Canada Trust •••• 6789."),
  ).toBeInTheDocument();
  expect(confirm).toHaveBeenCalledTimes(1);
  expect(calls).toContain(`POST /api/v1/public/mandate/${TOKEN}/setup`);
  expect(calls).toContain(`GET /api/v1/public/mandate/${TOKEN}/status`);
});

it("micro-deposits → verification pending; card choice starts a card setup", async () => {
  confirm.mockResolvedValue({ status: "requires_action" });
  serve(page({ state: "verification_pending" }));
  renderWithIntl(<MandatePage token={TOKEN} />);
  await userEvent.click(await screen.findByRole("radio", { name: "Card" }));
  const button = await screen.findByRole("button", { name: "Save card for automatic payments" });
  await waitFor(() => expect(mounts.at(-1)?.clientSecret).toBe("seti_card_secret"));
  await waitFor(() => expect(button).toBeEnabled());
  await userEvent.click(button);
  expect(
    await screen.findByText("We sent two small deposits to your bank account."),
  ).toBeInTheDocument();
});

it("shows a Stripe error in an alert", async () => {
  confirm.mockResolvedValue({ error: "Your bank account couldn't be verified." });
  serve(page());
  renderWithIntl(<MandatePage token={TOKEN} />);
  const button = await screen.findByRole("button", { name: "Authorize debits" });
  await waitFor(() => expect(button).toBeEnabled());
  await userEvent.click(button);
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Your bank account couldn't be verified.",
  );
});

it("expired and unknown links", async () => {
  vi.stubGlobal("fetch", vi.fn(serveJson(() => ({ body: page({ state: "expired" }) }))));
  const { unmount } = renderWithIntl(<MandatePage token={TOKEN} />);
  expect(
    await screen.findByText(
      "This setup link no longer works. Ask Maple & Pine Supply Co. for a new one.",
    ),
  ).toBeInTheDocument();
  unmount();
  vi.stubGlobal("fetch", vi.fn(serveJson(() => ({ status: 404, body: {} }))));
  renderWithIntl(<MandatePage token={TOKEN} />);
  expect(await screen.findByText("This setup link isn't valid.")).toBeInTheDocument();
});
