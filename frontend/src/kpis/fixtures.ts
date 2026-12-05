/** Test fixtures of the management KPIs (H-13): cost-account mapping and KPI grid answers. */
import type { CostMapping } from "./kpiApi";

export const account = (code: string, name: string, sub = 0) => ({
  id: `a-${code}`,
  code,
  name,
  subtype: "operating_expense",
  sub_accounts: sub,
});

export function costMapping(over: Partial<CostMapping> = {}): CostMapping {
  return {
    fixed: [],
    variable: [],
    choices: {
      accounts: [
        account("5400", "Rent"),
        account("6905", "Premises", 1),
        account("5100", "Freight out"),
      ],
      groups: [
        { subtype: "cost_of_sales", label: "Cost of sales" },
        { subtype: "operating_expense", label: "Operating expense" },
        { subtype: "amortisation", label: "Amortization" },
        { subtype: "other_expense", label: "Other expense" },
      ],
    },
    last_change: null,
    ...over,
  };
}
