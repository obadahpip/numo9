import { render, screen, waitFor, within } from "@testing-library/react";
import { vi } from "vitest";

import frCA from "../../messages/fr-CA.json";
import { IntlWrapper } from "@/test/intl";

import { ACCOUNTS, ORG, serveJson } from "./fixtures";
import { TransferDialog } from "./TransferDialog";
import { TransfersList } from "./TransfersList";

/**
 * F-06-T09 — i18n: the transfer dialog and the transfers list in French (Canada): every label,
 * the balances and amounts in the French format.
 */
const [CHEQUING, , PETTY] = ACCOUNTS as [
  (typeof ACCOUNTS)[0],
  (typeof ACCOUNTS)[0],
  (typeof ACCOUNTS)[0],
];

beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        if (url.includes("/bank-accounts?")) return { body: { results: ACCOUNTS } };
        if (url.includes("/bank-transfers?"))
          return {
            body: {
              results: [
                {
                  id: "t1",
                  from_account: { id: CHEQUING.id, name: "TD Business Chequing", type: "chequing" },
                  to_account: { id: PETTY.id, name: "Petty Cash", type: "cash" },
                  date: "2026-06-15",
                  amount: "1000.00",
                  currency: "CAD",
                  reference: "",
                  status: "voided",
                  voided_at: "2026-06-16T10:00:00Z",
                  journal: null,
                  override: null,
                },
              ],
            },
          };
        return {
          body: { ok: true, errors: [], shortfalls: [], adviser: false, may_override: true },
        };
      }),
    ),
  );
});
afterEach(() => vi.unstubAllGlobals());

const french = {
  wrapper: ({ children }: { children?: React.ReactNode }) => (
    <IntlWrapper locale="fr-CA" messages={frCA}>
      {children}
    </IntlWrapper>
  ),
};

it("the dialog in French", async () => {
  render(
    <TransferDialog
      org={ORG}
      open
      onOpenChange={() => undefined}
      initial={{ from: CHEQUING.id, to: PETTY.id }}
    />,
    french,
  );
  const dialog = await screen.findByRole("dialog", { name: "Virer de l’argent" });
  await waitFor(() =>
    expect(within(dialog).getByRole("combobox", { name: "De" })).toHaveValue(CHEQUING.id),
  );
  expect(within(dialog).getByRole("combobox", { name: "De" })).toHaveAccessibleDescription(
    /^Solde\s: 12\s450,30\s\$$/,
  );
  expect(within(dialog).getByRole("combobox", { name: "Vers" })).toBeInTheDocument();
  expect(within(dialog).getByRole("button", { name: "Intervertir les comptes" })).toBeVisible();
  expect(within(dialog).getByRole("button", { name: "Alimenter la petite caisse" })).toBeVisible();
  expect(within(dialog).getByRole("textbox", { name: "Montant" })).toBeVisible();
  expect(within(dialog).getByRole("button", { name: "Virer" })).toBeDisabled();
});

it("the transfers list in French", async () => {
  render(<TransfersList org={ORG} account={PETTY.id} />, french);
  expect(await screen.findByRole("heading", { name: "Virements" })).toBeVisible();
  const row = screen.getByRole("row", { name: /De TD Business Chequing/ });
  expect(row).toHaveTextContent(/1\s000,00\s\$/);
  expect(row).toHaveTextContent("Annulé");
});
