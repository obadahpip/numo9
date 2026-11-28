import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { bankAccount, ORG, serveJson } from "../fixtures";
import type { ReconcileSettings } from "./api";
import { ReconcileSettingsAction } from "./ReconcileSettingsAction";

/**
 * F-05-T12 — reconciliation from the account page: the Reconcile link only when the account has
 * reconciliation on; the settings dialog turns it on (PATCH settings) and the link appears.
 */
afterEach(() => vi.unstubAllGlobals());

const ID = bankAccount().id;

function serve(state: { settings: ReconcileSettings; patches: unknown[] }) {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        if (url.endsWith("/reconcile/settings")) {
          if (init?.method === "PATCH") {
            const body = JSON.parse(String(init.body)) as Partial<ReconcileSettings>;
            state.patches.push(body);
            state.settings = { ...state.settings, ...body };
          }
          return { body: state.settings };
        }
        return { status: 404, body: {} };
      }),
    ),
  );
}

it("hides Reconcile while off; turning it on in the settings shows the link", async () => {
  const state = {
    settings: { enabled: false, opening_balance: "0.00", opening_date: null, date_window: 7 },
    patches: [] as unknown[],
  };
  serve(state);
  const user = userEvent.setup();
  renderWithIntl(<ReconcileSettingsAction org={ORG} account={ID} />);
  await user.click(await screen.findByRole("button", { name: "Reconciliation settings" }));
  expect(screen.queryByRole("link", { name: "Reconcile" })).not.toBeInTheDocument();
  await user.click(screen.getByRole("switch", { name: "Reconcile this account" }));
  await user.clear(screen.getByLabelText("Opening reconciled balance"));
  await user.type(screen.getByLabelText("Opening reconciled balance"), "9880.00");
  await user.type(screen.getByLabelText("Reconciled up to"), "2026-01-01");
  await user.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() =>
    expect(state.patches).toEqual([
      {
        enabled: true,
        opening_balance: "9880.00",
        opening_date: "2026-01-01",
        date_window: 7,
      },
    ]),
  );
  expect(await screen.findByRole("link", { name: "Reconcile" })).toHaveAttribute(
    "href",
    `/o/${ORG}/banking/${ID}/reconcile`,
  );
});
