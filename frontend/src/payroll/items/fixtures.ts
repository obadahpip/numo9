import type { BoxCode, Flags, ItemType } from "./itemsApi";

const NO_FLAGS: Flags = {
  taxable_federal: false,
  taxable_provincial: false,
  taxable_quebec: false,
  pensionable: false,
  insurable: false,
  qpip_insurable: false,
  vacationable: false,
  non_cash: false,
  insurable_with_cash_pay: false,
};
const TAX = { taxable_federal: true, taxable_provincial: true, taxable_quebec: true };
const LOCKED = ["code", "category", "calc_method", "t4_box", "t4_code", "rl1_box"];

export function itemType(fields: Partial<ItemType>): ItemType {
  return {
    id: "type-x",
    code: "x",
    name: "X",
    display_name: "X",
    description: "",
    category: "earning",
    category_label: "Earning",
    kind: "earning",
    flags: { ...NO_FLAGS },
    calc_method: "fixed",
    multiplier: "1.0000",
    percent_base: "",
    base_type: null,
    formula: "",
    gl_account: null,
    t4_box: "",
    t4_code: "",
    t4a_box: "",
    rl1_box: "",
    not_reported: false,
    reporting: [],
    is_system: true,
    locked: LOCKED,
    active: true,
    sort: 100,
    ...fields,
  };
}

export const overtime = itemType({
  id: "type-ot",
  code: "overtime",
  name: "Overtime 1.5×",
  display_name: "Overtime 1.5×",
  calc_method: "hours",
  multiplier: "1.5000",
  flags: {
    ...NO_FLAGS,
    ...TAX,
    pensionable: true,
    insurable: true,
    qpip_insurable: true,
    vacationable: true,
  },
  t4_box: "14",
  rl1_box: "A",
  reporting: [
    { slip: "T4", code: "14" },
    { slip: "RL1", code: "A" },
  ],
  sort: 12,
});

export const unionDues = itemType({
  id: "type-union",
  code: "union_dues",
  name: "Union dues",
  display_name: "Union dues",
  category: "pre_tax_deduction",
  kind: "deduction",
  flags: { ...NO_FLAGS, ...TAX },
  t4_box: "44",
  rl1_box: "F",
  reporting: [
    { slip: "T4", code: "44" },
    { slip: "RL1", code: "F" },
  ],
  sort: 31,
});

export const automobile = itemType({
  id: "type-auto",
  code: "automobile",
  name: "Automobile standby & operating",
  display_name: "Automobile standby & operating",
  category: "taxable_benefit",
  kind: "benefit",
  calc_method: "formula",
  formula: "automobile",
  flags: { ...NO_FLAGS, ...TAX, pensionable: true, qpip_insurable: true, non_cash: true },
  t4_box: "14",
  t4_code: "34",
  rl1_box: "W",
  reporting: [
    { slip: "T4", code: "14" },
    { slip: "T4", code: "34" },
    { slip: "RL1", code: "A" },
    { slip: "RL1", code: "W" },
  ],
  sort: 41,
});

export const ALL_TYPES = [overtime, unionDues, automobile];

export const lodging: BoxCode = {
  slip: "T4",
  kind: "code",
  code: "30",
  title: "Board and lodging",
  description: "Housing, rent-free or low-rent lodging, meals provided.",
  included_in: "14",
};
export const otherBenefits: BoxCode = {
  slip: "T4",
  kind: "code",
  code: "40",
  title: "Other taxable allowances and benefits",
  description: "Car or meal allowances, group term life premiums, gifts over the limit.",
  included_in: "14",
};
export const box14: BoxCode = {
  slip: "T4",
  kind: "box",
  code: "14",
  title: "Employment income",
  description: "Earnings and every taxable allowance and benefit before deductions.",
  included_in: "",
};
