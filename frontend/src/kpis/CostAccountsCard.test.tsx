import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { CostAccountsCard } from "./CostAccountsCard";
import { account, costMapping } from "./fixtures";

/**
 * H-13-T07 — cost accounts for KPIs: fixed and variable lists of accounts (a parent with its
 * sub-account count) and account groups; the add select hides what is in either list; Save sends
 * the whole mapping; a refused item shows its reason beside it; the last change links to the
 * history.
 */
afterEach(() => vi.unstubAllGlobals());

function serve(put: (body: Record<string, unknown>) => { status?: number; body: unknown }) {
  const sent: Record<string, unknown>[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((_url, init) => {
        if ((init?.method ?? "GET") === "GET") return { body: costMapping() };
        const body = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        sent.push(body);
        return put(body);
      }),
    ),
  );
  return sent;
}

it("adds accounts and groups, saves the whole mapping and shows the last change", async () => {
  const saved = costMapping({
    fixed: [
      {
        id: "r1",
        type: "account",
        account: account("6905", "Premises", 1),
        subtype: "",
        label: "",
      },
      { id: "r2", type: "group", account: null, subtype: "amortisation", label: "Amortization" },
    ],
    variable: [
      {
        id: "r3",
        type: "account",
        account: account("5100", "Freight out"),
        subtype: "",
        label: "",
      },
    ],
    last_change: { at: "2026-12-04T15:00:00Z", by: "Dana Lee" },
  });
  const sent = serve(() => ({ body: saved }));
  const { container } = renderWithIntl(<CostAccountsCard org="acme" />);
  await screen.findByText("Fixed costs");
  const fixed = container.querySelector<HTMLElement>("[data-cost-kind=fixed]")!;
  const fixedAdd = within(fixed).getByLabelText("Add account or account group");
  await userEvent.selectOptions(fixedAdd, "a:a-6905");
  await userEvent.selectOptions(fixedAdd, "g:amortisation");
  const variable = container.querySelector<HTMLElement>("[data-cost-kind=variable]")!;
  const variableAdd = within(variable).getByRole("combobox");
  // Already fixed: not offered as a variable cost.
  expect(within(variableAdd).queryByRole("option", { name: /Premises/ })).toBeNull();
  await userEvent.selectOptions(variableAdd, "a:a-5100");
  expect(screen.getByText("6905 · Premises (+1 sub-account)")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("saved"));
  expect(sent).toEqual([
    {
      fixed: [{ account: "a-6905" }, { subtype: "amortisation" }],
      variable: [{ account: "a-5100" }],
    },
  ]);
  expect(container.querySelector("[data-last-change]")).toHaveTextContent("Dana Lee");
  expect(screen.getByRole("link", { name: "History" })).toHaveAttribute(
    "href",
    "/o/acme/settings/audit-log?object_type=kpis.KpiCostAccount&from=2000-01-01",
  );
  await expectNoAxeViolations(container);
});

it("shows a refused item's reason beside it and removes items", async () => {
  serve(() => ({
    status: 400,
    body: { code: "kpis.cost_accounts.invalid", errors: { "fixed.0": "5400 Rent is archived." } },
  }));
  const { container } = renderWithIntl(<CostAccountsCard org="acme" />);
  await screen.findByText("Fixed costs");
  const fixed = container.querySelector<HTMLElement>("[data-cost-kind=fixed]")!;
  await userEvent.selectOptions(within(fixed).getByRole("combobox"), "a:a-5400");
  await userEvent.selectOptions(within(fixed).getByRole("combobox"), "a:a-5100");
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Nothing was saved");
  expect(container.querySelector("[data-cost-error]")).toHaveTextContent("5400 Rent is archived.");
  await userEvent.click(screen.getByRole("button", { name: "Remove 5100 · Freight out" }));
  expect(within(fixed).getAllByRole("listitem")).toHaveLength(1);
});
