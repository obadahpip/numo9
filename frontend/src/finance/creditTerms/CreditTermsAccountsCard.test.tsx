import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { CreditTermsAccountsCard } from "./CreditTermsAccountsCard";
import { creditTermsAccounts } from "./fixtures";

/**
 * FN-04-T11 — the credit terms accounts card: five labelled selects with "Default: <account>"
 * and the accounts each role accepts; Save sends only the changed roles (null = back to the
 * default); a refused account shows under its field; the last change links to the history.
 */
afterEach(() => vi.unstubAllGlobals());

function serve(patch: (body: Record<string, unknown>) => { status?: number; body: unknown }) {
  const sent: Record<string, unknown>[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((_url, init) => {
        if ((init?.method ?? "GET") === "GET") return { body: creditTermsAccounts() };
        const body = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        sent.push(body);
        return patch(body);
      }),
    ),
  );
  return sent;
}

it("saves the changed roles and shows the last change", async () => {
  const saved = creditTermsAccounts({
    last_change: { at: "2026-12-02T15:00:00Z", by: "Dana Lee" },
  });
  saved.accounts[4] = {
    ...saved.accounts[4]!,
    account: { id: "a-6055", code: "6055", name: "Interest and penalties" },
  };
  const sent = serve(() => ({ body: saved }));
  const { container } = renderWithIntl(<CreditTermsAccountsCard org="acme" />);
  const penalty = await screen.findByLabelText("Penalties (not deductible)");
  expect(screen.getByLabelText("Interest income")).toHaveDisplayValue(
    "Default: 4500 Interest income",
  );
  await userEvent.selectOptions(penalty, "a-6055");
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("saved"));
  expect(sent).toEqual([{ penalty: "a-6055" }]);
  expect(penalty).toHaveDisplayValue("6055 Interest and penalties");
  expect(container.querySelector("[data-last-change]")).toHaveTextContent("Dana Lee");
  expect(screen.getByRole("link", { name: "History" })).toHaveAttribute(
    "href",
    "/o/acme/settings/audit-log?object_type=finance.FinanceSettings&from=2000-01-01",
  );
  await expectNoAxeViolations(container);
});

it("shows a refused account under its field", async () => {
  serve(() => ({
    status: 400,
    body: {
      code: "finance.credit_terms.invalid_account",
      errors: { interest_income: ["Choose an account of type: revenue."] },
    },
  }));
  renderWithIntl(<CreditTermsAccountsCard org="acme" />);
  const income = await screen.findByLabelText("Interest income");
  await userEvent.selectOptions(income, "a-4590");
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(await screen.findByText("Choose an account of type: revenue.")).toBeInTheDocument();
  expect(income).toHaveAttribute("aria-invalid", "true");
  expect(screen.getByRole("alert")).toHaveTextContent("couldn't be saved");
});
