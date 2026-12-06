import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { json, PRACTICE, SERVICES } from "./fixtures";
import { cardFromService, cardFromValues, chargesTax, ServiceCard } from "./ServiceCard";
import { ServicesScreen } from "./ServicesScreen";

/**
 * O-01-T12 — the "Client sees" live preview is the portal's card component. Acceptance: the
 * preview equals the portal card snapshot — the editor's preview of a service renders exactly the
 * markup the portal renders from the saved service (and that markup is pinned by a snapshot);
 * it follows the form as it is typed.
 */

afterEach(() => vi.restoreAllMocks());

it("renders price, period, tax and Buy; archived can't be bought", () => {
  const { container, rerender } = renderWithIntl(
    <ServiceCard data={cardFromService(SERVICES[1]!, "Lakeview CPA")} />,
  );
  const card = container.querySelector("[data-service-card]")!;
  expect(card).toHaveTextContent("Payroll run");
  expect(card).toHaveTextContent("Lakeview CPA");
  expect(card).toHaveTextContent("$12.00/ employee+ tax");
  expect(within(card as HTMLElement).getByRole("button", { name: "Buy" })).toBeVisible();
  rerender(<ServiceCard data={cardFromService(SERVICES[2]!)} />);
  expect(screen.getByText("Archived — can't be bought")).toBeVisible();
  expect(screen.queryByRole("button", { name: "Buy" })).toBeNull();
});

it("knows which tax codes add tax", () => {
  expect(chargesTax("sales.ON.standard")).toBe(true);
  expect(chargesTax("sales.out_of_scope")).toBe(false);
  expect(chargesTax("sales.zero_rated")).toBe(false);
  expect(chargesTax("sales.exempt")).toBe(false);
});

it("the editor's preview equals the portal card of the saved service", async () => {
  const saved = SERVICES[0]!;
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const url = new URL(String(input), "http://numo9.test");
    if (url.pathname === "/api/v1/practice/services")
      return json({ practice: PRACTICE, count: 1, archived_count: 0, services: [saved] });
    if (url.pathname.endsWith("/tax-codes"))
      return json({ registered: true, billing_organisation: null, codes: [] });
    if (url.pathname.endsWith("/service-categories")) return json({ categories: [] });
    if (url.pathname.endsWith("/prices")) return json({ prices: [saved.price_today] });
    return json({}, 404);
  });
  const user = userEvent.setup();
  renderWithIntl(<ServicesScreen practice={PRACTICE} />);
  await user.click(await screen.findByText("Monthly bookkeeping"));
  const drawer = await screen.findByRole("dialog", { name: "Edit Monthly bookkeeping" });
  const preview = drawer.querySelector("[data-client-sees] [data-service-card]")!;
  const portal = renderWithIntl(<ServiceCard data={cardFromService(saved)} headingLevel={4} />);
  const portalCard = portal.container.querySelector("[data-service-card]")!;
  expect(preview.outerHTML).toBe(portalCard.outerHTML);
  expect(portalCard.outerHTML).toMatchSnapshot();
  await expectNoAxeViolations(portal.container);

  // Live: the preview follows the form.
  const name = within(drawer).getByLabelText("Name");
  await user.clear(name);
  await user.type(name, "Bookkeeping (monthly)");
  await act(async () => undefined);
  expect(drawer.querySelector("[data-client-sees]")).toHaveTextContent("Bookkeeping (monthly)");
}, 30_000);

it("previews a new service from the typed values", () => {
  const data = cardFromValues(
    {
      name: " T2 year-end ",
      description: "",
      billing_type: "one_off",
      unit_label: "x",
      default_tax_code: "sales.out_of_scope",
      price: "1500.00",
    },
    null,
    null,
  );
  expect(data).toMatchObject({
    name: "T2 year-end",
    unitLabel: "",
    amount: "1500.00",
    taxed: false,
  });
});
