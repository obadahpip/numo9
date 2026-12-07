import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";

import type { PayLinkSetting } from "./api";
import { ORG } from "./fixtures";
import { ContactPayLinkSetting, InvoicePayLinkSetting, OrgPayLinkSetting } from "./PayLinkSettings";

/**
 * D-08-T06 — pay-link settings: the organisation default switch (Settings ▸ Payments), the
 * contact's override (default / always / never) and the invoice's toggle with where its value comes
 * from; each change is a PUT of include_pay_link (null = inherit) and is announced; axe.
 */
const CONTACT = "1a2b3c4d-0000-4000-8000-000000000001";
const INVOICE = "0b1c2d3e-4f50-4617-8899-aabbccddeeff";
afterEach(() => vi.unstubAllGlobals());

function server(initial: PayLinkSetting, next: (value: boolean | null) => PayLinkSetting) {
  const puts: { url: string; value: boolean | null }[] = [];
  let current = initial;
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        if (init?.method === "PUT") {
          const value = (JSON.parse(String(init.body)) as { include_pay_link: boolean | null })
            .include_pay_link;
          puts.push({ url, value });
          current = next(value);
        }
        return { body: current };
      }),
    ),
  );
  return puts;
}

it("organisation default: switch off, saved and announced", async () => {
  const puts = server(
    { value: true, effective: true, source: "organisation", inherited: true },
    (value) => ({ value, effective: Boolean(value), source: "organisation", inherited: true }),
  );
  const { container } = renderWithIntl(<OrgPayLinkSetting org={ORG} canManage />);
  const toggle = await screen.findByRole("switch", {
    name: /Include a pay link on invoices, reminders and statements/,
  });
  expect(toggle).toBeChecked();
  await expectNoAxeViolations(container);
  await userEvent.click(toggle);
  await waitFor(() => expect(toggle).not.toBeChecked());
  expect(puts).toEqual([{ url: `/api/v1/o/${ORG}/payments/pay-link-setting`, value: false }]);
  expect(screen.getByRole("status")).toHaveTextContent("Saved.");
});

it("organisation default is read-only without the permission", async () => {
  server({ value: true, effective: true, source: "organisation", inherited: true }, () => {
    throw new Error("no PUT expected");
  });
  renderWithIntl(<OrgPayLinkSetting org={ORG} canManage={false} />);
  expect(await screen.findByRole("switch")).toBeDisabled();
});

it("contact override: default shows the organisation's state; never / back to default", async () => {
  const puts = server(
    { value: null, effective: false, source: "organisation", inherited: false },
    (value) => ({
      value,
      effective: value ?? false,
      source: value === null ? "organisation" : "contact",
      inherited: false,
    }),
  );
  const { container } = renderWithIntl(<ContactPayLinkSetting org={ORG} contact={CONTACT} />);
  const inherit = await screen.findByRole("radio", { name: "Use the organisation default (off)" });
  expect(inherit).toBeChecked();
  await expectNoAxeViolations(container);
  await userEvent.click(screen.getByRole("radio", { name: "Always include" }));
  await waitFor(() => expect(screen.getByRole("radio", { name: "Always include" })).toBeChecked());
  await userEvent.click(screen.getByRole("radio", { name: "Use the organisation default (off)" }));
  await waitFor(() => expect(puts).toHaveLength(2));
  expect(puts.map((p) => p.value)).toEqual([true, null]);
  expect(puts[0]?.url).toBe(`/api/v1/o/${ORG}/contacts/${CONTACT}/pay-link-setting`);
});

it("invoice toggle: inherited from the contact, switched off, then back to the contact's", async () => {
  const puts = server(
    { value: null, effective: true, source: "contact", inherited: true },
    (value) =>
      value === null
        ? { value: null, effective: true, source: "contact", inherited: true }
        : { value, effective: value, source: "invoice", inherited: true },
  );
  const { container } = renderWithIntl(<InvoicePayLinkSetting org={ORG} invoice={INVOICE} />);
  const toggle = await screen.findByRole("switch", {
    name: "Include the pay link on this invoice's emails and PDF",
  });
  expect(toggle).toBeChecked();
  expect(screen.getByText(/From the contact: included\./)).toBeInTheDocument();
  await expectNoAxeViolations(container);
  await userEvent.click(toggle);
  expect(await screen.findByText(/Set on this invoice\./)).toBeInTheDocument();
  expect(toggle).not.toBeChecked();
  await userEvent.click(screen.getByRole("button", { name: "Use the contact's setting" }));
  expect(await screen.findByText(/From the contact: included\./)).toBeInTheDocument();
  expect(puts.map((p) => p.value)).toEqual([false, null]);
  expect(puts[0]?.url).toBe(`/api/v1/o/${ORG}/invoices/${INVOICE}/pay-link-setting`);
});
