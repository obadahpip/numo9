import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";

import type { ContactPaymentMethods } from "./api";
import { AutoCollectSetting, PaymentMethodPanel } from "./AutoCollect";
import { ORG } from "./fixtures";

/**
 * P-04-T10 — the contact's "Payment method on file" panel (status chip, bank •••• last 4, Remove,
 * Send / copy setup link, the contact's "Collect automatically", collections) and the "Collect
 * automatically" switch on an invoice / recurring invoice / the organisation (retry policy); axe.
 */
const CONTACT = "1a2b3c4d-0000-4000-8000-000000000001";
afterEach(() => vi.unstubAllGlobals());

function methods(overrides: Partial<ContactPaymentMethods> = {}): ContactPaymentMethods {
  return {
    available: true,
    methods: ["acss_debit", "card"],
    mandates: [
      {
        id: "m1",
        method: "acss_debit",
        status: "active",
        display_last4: "6789",
        bank_name: "Td Canada Trust",
        authorized_at: "2026-12-02T10:00:00Z",
        ended_at: null,
        ended_reason: "",
        setup_expires_at: null,
      },
    ],
    auto_collect: { value: true, effective: true, source: "contact", inherited: false },
    collections: [
      {
        invoice: "i1",
        number: "INV-0107",
        amount: "226.00",
        status: "scheduled",
        attempts: 1,
        next_attempt_on: "2026-12-06",
        last_error: "NSF",
        stop_reason: "",
      },
    ],
    ...overrides,
  };
}

it("shows the method on file, removes it and sends a setup link", async () => {
  let current = methods();
  const posts: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        if (url.endsWith("/auto-collect-setting")) return { body: current.auto_collect };
        if (init?.method === "POST") {
          posts.push(url);
          if (url.endsWith("/remove")) {
            current = methods({
              mandates: [{ ...current.mandates[0]!, status: "removed" }],
              auto_collect: { value: false, effective: false, source: "contact", inherited: false },
            });
            return { body: current };
          }
          const email = (JSON.parse(String(init.body)) as { email: boolean }).email;
          return {
            status: 201,
            body: { ...current, url: email ? "" : "https://app.numo9.ca/mandate/TOKEN123" },
          };
        }
        return { body: current };
      }),
    ),
  );
  const { container } = renderWithIntl(<PaymentMethodPanel org={ORG} contact={CONTACT} />);
  expect(
    await screen.findByText("Pre-authorized debit · Td Canada Trust •••• 6789"),
  ).toBeInTheDocument();
  expect(screen.getByText("Active")).toBeInTheDocument();
  expect(
    screen.getByText("INV-0107 · scheduled · next try 2026-12-06 · last failure: NSF"),
  ).toBeInTheDocument();
  expect(
    await screen.findByRole("switch", { name: /Collect this customer's invoices automatically/ }),
  ).toBeChecked();
  await expectNoAxeViolations(container);
  await userEvent.click(screen.getByRole("button", { name: "Send setup link" }));
  await waitFor(() =>
    expect(
      within(container.querySelector("[data-payment-methods]") as HTMLElement)
        .getAllByRole("status")
        .some((s) => s.textContent === "Setup link emailed to the customer."),
    ).toBe(true),
  );
  await userEvent.click(screen.getByRole("button", { name: "Get setup link to copy" }));
  expect(
    await screen.findByDisplayValue("https://app.numo9.ca/mandate/TOKEN123"),
  ).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Remove" }));
  await waitFor(() => expect(screen.getByText("No payment method on file.")).toBeInTheDocument());
  expect(posts).toEqual([
    `/api/v1/o/${ORG}/contacts/${CONTACT}/payment-methods/setup-link`,
    `/api/v1/o/${ORG}/contacts/${CONTACT}/payment-methods/setup-link`,
    `/api/v1/o/${ORG}/contacts/${CONTACT}/payment-methods/m1/remove`,
  ]);
});

it("invoice toggle inherits from the recurring invoice and can be overridden", async () => {
  const puts: unknown[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((_url, init) => {
        if (init?.method === "PUT") {
          const body = JSON.parse(String(init.body)) as { auto_collect: boolean | null };
          puts.push(body.auto_collect);
          return {
            body:
              body.auto_collect === null
                ? { value: null, effective: true, source: "recurring_invoice", inherited: true }
                : {
                    value: body.auto_collect,
                    effective: body.auto_collect,
                    source: "invoice",
                    inherited: true,
                  },
          };
        }
        return {
          body: { value: null, effective: true, source: "recurring_invoice", inherited: true },
        };
      }),
    ),
  );
  renderWithIntl(<AutoCollectSetting org={ORG} scope={{ kind: "invoice", id: "inv1" }} />);
  const toggle = await screen.findByRole("switch", { name: /Collect automatically/ });
  expect(toggle).toBeChecked();
  expect(screen.getByText(/From the recurring invoice: on\./)).toBeInTheDocument();
  await userEvent.click(toggle);
  expect(await screen.findByText(/Set here\./)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Use the inherited setting" }));
  expect(await screen.findByText(/From the recurring invoice: on\./)).toBeInTheDocument();
  expect(puts).toEqual([false, null]);
});

it("organisation: retry policy saved with the switch", async () => {
  const bodies: unknown[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((_url, init) => {
        if (init?.method === "PUT") bodies.push(JSON.parse(String(init.body)));
        return {
          body: {
            value: true,
            effective: true,
            source: "organisation",
            inherited: false,
            retries: init?.method === "PUT" ? 1 : 2,
            retry_days: init?.method === "PUT" ? 5 : 3,
          },
        };
      }),
    ),
  );
  renderWithIntl(<AutoCollectSetting org={ORG} scope={{ kind: "organisation" }} />);
  const retries = await screen.findByLabelText("Retries after a failed debit");
  expect(retries).toHaveValue(2);
  await userEvent.clear(retries);
  await userEvent.type(retries, "1");
  const days = screen.getByLabelText("Days between retries");
  await userEvent.clear(days);
  await userEvent.type(days, "5");
  await userEvent.click(screen.getByRole("button", { name: "Save retry policy" }));
  await waitFor(() => expect(bodies).toEqual([{ auto_collect: true, retries: 1, retry_days: 5 }]));
});
