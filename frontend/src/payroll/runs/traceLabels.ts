import { type FormatMessage, defineMessages, type MessageDescriptor } from "@/i18n";

/**
 * Labels of the calculation-trace variables (N-04-T27): what each T4127 / TP-1015.F variable of
 * "Explain this deduction" means, in plain words (en-CA / fr-CA). The trace stores the variable
 * name and the formula reference as the engine wrote them (English T4127 wording); the drawer
 * shows this label under the variable so the explanation reads in the user's language. The
 * mapping to the code is documented in docs/payroll/calculation-reference.md.
 */
export const tl = defineMessages({
  pi: {
    id: "payroll.trace.pi",
    defaultMessage: "Pensionable earnings of the pay",
    description: "Trace variable PI",
  },
  pm: {
    id: "payroll.trace.pm",
    defaultMessage: "Months pensionable in the year",
    description: "Trace variable PM",
  },
  d: {
    id: "payroll.trace.d",
    defaultMessage: "Contributions year to date (this employer)",
    description: "Trace variable D",
  },
  dOther: {
    id: "payroll.trace.dOther",
    defaultMessage: "Other plan's contributions this year, converted (province change)",
    description: "Trace variable D_other",
  },
  dTotal: {
    id: "payroll.trace.dTotal",
    defaultMessage: "Contributions counted toward the maximum",
    description: "Trace variable D_total",
  },
  max: {
    id: "payroll.trace.max",
    defaultMessage: "Maximum contribution for the year (pro-rated by months)",
    description: "Trace variable max",
  },
  exemption: {
    id: "payroll.trace.exemption",
    defaultMessage: "Basic exemption for the pay",
    description: "Trace variable exemption",
  },
  room: {
    id: "payroll.trace.room",
    defaultMessage: "Room left under the maximum",
    description: "Trace variable room",
  },
  rateXEarnings: {
    id: "payroll.trace.rateXEarnings",
    defaultMessage: "Rate × earnings of the pay",
    description: "Trace variable rate_x_earnings",
  },
  c: {
    id: "payroll.trace.c",
    defaultMessage: "CPP contribution of the pay",
    description: "Trace variable C",
  },
  qc: {
    id: "payroll.trace.qc",
    defaultMessage: "QPP contribution of the pay",
    description: "Trace variable QC",
  },
  cEmployer: {
    id: "payroll.trace.cEmployer",
    defaultMessage: "Employer contribution (same amount)",
    description: "Trace variable C_employer",
  },
  qcEmployer: {
    id: "payroll.trace.qcEmployer",
    defaultMessage: "Employer contribution (same amount)",
    description: "Trace variable QC_employer",
  },
  piytd: {
    id: "payroll.trace.piytd",
    defaultMessage: "Pensionable earnings year to date",
    description: "Trace variable PIYTD",
  },
  w: {
    id: "payroll.trace.w",
    defaultMessage: "Earnings already assessed for the base plan (YMPE threshold)",
    description: "Trace variable W",
  },
  d2: {
    id: "payroll.trace.d2",
    defaultMessage: "Second additional contributions year to date",
    description: "Trace variable D2",
  },
  d2Other: {
    id: "payroll.trace.d2Other",
    defaultMessage: "Other plan's second contributions this year, converted",
    description: "Trace variable D2_other",
  },
  d2Total: {
    id: "payroll.trace.d2Total",
    defaultMessage: "Second contributions counted toward the maximum",
    description: "Trace variable D2_total",
  },
  c2: {
    id: "payroll.trace.c2",
    defaultMessage: "Second additional contribution of the pay",
    description: "Trace variable C2",
  },
  c2Employer: {
    id: "payroll.trace.c2Employer",
    defaultMessage: "Employer second contribution (same amount)",
    description: "Trace variable C2_employer",
  },
  ie: {
    id: "payroll.trace.ie",
    defaultMessage: "Insurable earnings of the pay",
    description: "Trace variable IE",
  },
  d1: {
    id: "payroll.trace.d1",
    defaultMessage: "EI premiums year to date (this employer)",
    description: "Trace variable D1",
  },
  mie: {
    id: "payroll.trace.mie",
    defaultMessage: "Maximum insurable earnings for the year",
    description: "Trace variable MIE",
  },
  ei: {
    id: "payroll.trace.ei",
    defaultMessage: "EI premium of the pay",
    description: "Trace variable EI",
  },
  eiEmployer: {
    id: "payroll.trace.eiEmployer",
    defaultMessage: "Employer EI premium (multiplier × EI)",
    description: "Trace variable EI_employer",
  },
  qie: {
    id: "payroll.trace.qie",
    defaultMessage: "QPIP-insurable earnings of the pay",
    description: "Trace variable QIE",
  },
  ppip: {
    id: "payroll.trace.ppip",
    defaultMessage: "QPIP premium of the pay",
    description: "Trace variable PPIP",
  },
  ppipEmployer: {
    id: "payroll.trace.ppipEmployer",
    defaultMessage: "Employer QPIP premium",
    description: "Trace variable PPIP_employer",
  },
  p: {
    id: "payroll.trace.p",
    defaultMessage: "Pay periods in the year",
    description: "Trace variable P",
  },
  i: {
    id: "payroll.trace.i",
    defaultMessage: "Gross taxable pay of the period",
    description: "Trace variable I",
  },
  f: {
    id: "payroll.trace.f",
    defaultMessage: "RPP / RRSP contributions deducted at source",
    description: "Trace variable F",
  },
  f1: {
    id: "payroll.trace.f1",
    defaultMessage: "Annual deductions authorised (TD1 / CRA letter)",
    description: "Trace variable F1",
  },
  f2: {
    id: "payroll.trace.f2",
    defaultMessage: "Support payments deducted",
    description: "Trace variable F2",
  },
  f5: {
    id: "payroll.trace.f5",
    defaultMessage: "CPP / QPP enhancement deduction of the pay",
    description: "Trace variable F5",
  },
  f5a: {
    id: "payroll.trace.f5a",
    defaultMessage: "Enhancement deduction on regular pay",
    description: "Trace variable F5A",
  },
  u1: { id: "payroll.trace.u1", defaultMessage: "Union dues", description: "Trace variable U1" },
  hd: {
    id: "payroll.trace.hd",
    defaultMessage: "Northern residents deduction (annual)",
    description: "Trace variable HD",
  },
  bAnnual: {
    id: "payroll.trace.bAnnual",
    defaultMessage: "Non-periodic payments added to annual income (bonus method)",
    description: "Trace variable B_annual",
  },
  a: {
    id: "payroll.trace.a",
    defaultMessage: "Annual taxable income",
    description: "Trace variable A",
  },
  lowestRate: {
    id: "payroll.trace.lowestRate",
    defaultMessage: "Lowest tax rate (rate of the credits)",
    description: "Trace variable lowest_rate",
  },
  r: {
    id: "payroll.trace.r",
    defaultMessage: "Federal tax rate for A's bracket",
    description: "Trace variable R",
  },
  k: {
    id: "payroll.trace.k",
    defaultMessage: "Federal constant for A's bracket",
    description: "Trace variable K",
  },
  ni: {
    id: "payroll.trace.ni",
    defaultMessage: "Net income for the basic personal amount",
    description: "Trace variable NI",
  },
  tc: {
    id: "payroll.trace.tc",
    defaultMessage: "Federal personal claim amount (TD1)",
    description: "Trace variable TC",
  },
  k1: {
    id: "payroll.trace.k1",
    defaultMessage: "Personal tax credits",
    description: "Trace variable K1",
  },
  k2: {
    id: "payroll.trace.k2",
    defaultMessage: "CPP and EI tax credits",
    description: "Trace variable K2",
  },
  k2q: {
    id: "payroll.trace.k2q",
    defaultMessage: "QPP, EI and QPIP tax credits",
    description: "Trace variable K2Q",
  },
  k2PensionMax: {
    id: "payroll.trace.k2PensionMax",
    defaultMessage: "Base pension contributions eligible for the credit (cap)",
    description: "Trace variable K2_pension_max",
  },
  k3: {
    id: "payroll.trace.k3",
    defaultMessage: "Other authorised tax credits",
    description: "Trace variable K3",
  },
  k4: {
    id: "payroll.trace.k4",
    defaultMessage: "Canada employment credit",
    description: "Trace variable K4",
  },
  t3: {
    id: "payroll.trace.t3",
    defaultMessage: "Basic federal tax (annual)",
    description: "Trace variable T3",
  },
  lcf: {
    id: "payroll.trace.lcf",
    defaultMessage: "Labour-sponsored funds credit",
    description: "Trace variable LCF",
  },
  t: { id: "payroll.trace.t", defaultMessage: "Federal tax", description: "Trace variable T" },
  abatement: {
    id: "payroll.trace.abatement",
    defaultMessage: "Quebec abatement (16.5 % of basic federal tax)",
    description: "Trace variable abatement",
  },
  t1: {
    id: "payroll.trace.t1",
    defaultMessage: "Annual federal tax payable",
    description: "Trace variable T1",
  },
  t1PerPeriod: {
    id: "payroll.trace.t1PerPeriod",
    defaultMessage: "Federal tax of the period (T1 ÷ P, to the cent)",
    description: "Trace variable T1_per_period",
  },
  l: {
    id: "payroll.trace.l",
    defaultMessage: "Additional tax requested per pay (TD1)",
    description: "Trace variable L",
  },
  federalTax: {
    id: "payroll.trace.federalTax",
    defaultMessage: "Federal tax deducted this pay",
    description: "Trace variable federal_tax",
  },
  bpap: {
    id: "payroll.trace.bpap",
    defaultMessage: "Provincial basic personal amount",
    description: "Trace variable BPAP",
  },
  tcp: {
    id: "payroll.trace.tcp",
    defaultMessage: "Provincial claim amount (TD1)",
    description: "Trace variable TCP",
  },
  v: {
    id: "payroll.trace.v",
    defaultMessage: "Provincial tax rate for A's bracket",
    description: "Trace variable V",
  },
  kp: {
    id: "payroll.trace.kp",
    defaultMessage: "Provincial constant for A's bracket",
    description: "Trace variable KP",
  },
  k1p: {
    id: "payroll.trace.k1p",
    defaultMessage: "Provincial personal tax credits",
    description: "Trace variable K1P",
  },
  k2p: {
    id: "payroll.trace.k2p",
    defaultMessage: "Provincial CPP / QPP and EI credits",
    description: "Trace variable K2P",
  },
  k3p: {
    id: "payroll.trace.k3p",
    defaultMessage: "Other provincial credits authorised",
    description: "Trace variable K3P",
  },
  k4p: {
    id: "payroll.trace.k4p",
    defaultMessage: "Provincial / territorial employment credit",
    description: "Trace variable K4P",
  },
  k5p: {
    id: "payroll.trace.k5p",
    defaultMessage: "Provincial supplemental credit",
    description: "Trace variable K5P",
  },
  t4: {
    id: "payroll.trace.t4",
    defaultMessage: "Basic provincial tax",
    description: "Trace variable T4",
  },
  v1: {
    id: "payroll.trace.v1",
    defaultMessage: "Provincial surtax",
    description: "Trace variable V1",
  },
  v2: {
    id: "payroll.trace.v2",
    defaultMessage: "Ontario Health Premium",
    description: "Trace variable V2",
  },
  s: {
    id: "payroll.trace.s",
    defaultMessage: "Provincial tax reduction",
    description: "Trace variable S",
  },
  y: {
    id: "payroll.trace.y",
    defaultMessage: "Tax reduction for dependants",
    description: "Trace variable Y",
  },
  lcp: {
    id: "payroll.trace.lcp",
    defaultMessage: "Provincial labour-sponsored funds credit",
    description: "Trace variable LCP",
  },
  t2: {
    id: "payroll.trace.t2",
    defaultMessage: "Annual provincial tax payable",
    description: "Trace variable T2",
  },
  t2PerPeriod: {
    id: "payroll.trace.t2PerPeriod",
    defaultMessage: "Provincial tax of the period (T2 ÷ P, to the cent)",
    description: "Trace variable T2/P",
  },
  b: {
    id: "payroll.trace.b",
    defaultMessage: "Non-periodic payment of this pay",
    description: "Trace variable B",
  },
  b1: {
    id: "payroll.trace.b1",
    defaultMessage: "Non-periodic payments earlier this year",
    description: "Trace variable B1",
  },
  f3: {
    id: "payroll.trace.f3",
    defaultMessage: "RPP / RRSP deducted from the payment",
    description: "Trace variable F3",
  },
  f5b: {
    id: "payroll.trace.f5b",
    defaultMessage: "Enhancement deduction on the payment",
    description: "Trace variable F5B",
  },
  f5bytd: {
    id: "payroll.trace.f5bytd",
    defaultMessage: "Enhancement deductions on payments year to date",
    description: "Trace variable F5BYTD",
  },
  aWithout: {
    id: "payroll.trace.aWithout",
    defaultMessage: "Annual taxable income without the payment",
    description: "Trace variable A_without",
  },
  aWith: {
    id: "payroll.trace.aWith",
    defaultMessage: "Annual taxable income with the payment",
    description: "Trace variable A_with",
  },
  federalTaxOnB: {
    id: "payroll.trace.federalTaxOnB",
    defaultMessage: "Federal tax on the payment",
    description: "Trace variable federal_tax_on_B",
  },
  federalTaxPeriodic: {
    id: "payroll.trace.federalTaxPeriodic",
    defaultMessage: "Federal tax on the regular pay",
    description: "Trace variable federal_tax_periodic",
  },
  provincialTax: {
    id: "payroll.trace.provincialTax",
    defaultMessage: "Provincial tax deducted this pay",
    description: "Trace variable provincial_tax",
  },
  provincialTaxOnB: {
    id: "payroll.trace.provincialTaxOnB",
    defaultMessage: "Provincial tax on the payment",
    description: "Trace variable provincial_tax_on_B",
  },
  provincialTaxPeriodic: {
    id: "payroll.trace.provincialTaxPeriodic",
    defaultMessage: "Provincial tax on the regular pay",
    description: "Trace variable provincial_tax_periodic",
  },
  qcG: {
    id: "payroll.trace.qcG",
    defaultMessage: "Remuneration of the period",
    description: "Trace variable G",
  },
  qcF: {
    id: "payroll.trace.qcF",
    defaultMessage: "Deductions of the period (RPP, union dues …)",
    description: "Trace variable F",
  },
  qcH: {
    id: "payroll.trace.qcH",
    defaultMessage: "Deduction for workers",
    description: "Trace variable H",
  },
  qcCsa: {
    id: "payroll.trace.qcCsa",
    defaultMessage: "Deduction for additional QPP contributions",
    description: "Trace variable CSA",
  },
  qcJ: {
    id: "payroll.trace.qcJ",
    defaultMessage: "Annual deductions (TP-1015.3)",
    description: "Trace variable J",
  },
  qcJ1: {
    id: "payroll.trace.qcJ1",
    defaultMessage: "Annual deductions authorised by Revenu Québec",
    description: "Trace variable J1",
  },
  qcBAnnual: {
    id: "payroll.trace.qcBAnnual",
    defaultMessage: "Non-periodic payments added to I (bonus method)",
    description: "Trace variable B_annual",
  },
  qcI: {
    id: "payroll.trace.qcI",
    defaultMessage: "Annual taxable income (Quebec)",
    description: "Trace variable I",
  },
  qcT: {
    id: "payroll.trace.qcT",
    defaultMessage: "Quebec tax rate for I's bracket",
    description: "Trace variable T",
  },
  qcK: {
    id: "payroll.trace.qcK",
    defaultMessage: "Quebec constant for I's bracket",
    description: "Trace variable K",
  },
  qcE: {
    id: "payroll.trace.qcE",
    defaultMessage: "Personal tax credit amounts (TP-1015.3)",
    description: "Trace variable E",
  },
  qcK1: {
    id: "payroll.trace.qcK1",
    defaultMessage: "Other credits authorised by Revenu Québec",
    description: "Trace variable K1",
  },
  qcY: {
    id: "payroll.trace.qcY",
    defaultMessage: "Annual Quebec tax",
    description: "Trace variable Y",
  },
  qcYPerPeriod: {
    id: "payroll.trace.qcYPerPeriod",
    defaultMessage: "Quebec tax of the period (Y ÷ P, to the cent)",
    description: "Trace variable Y/P",
  },
  qcL: {
    id: "payroll.trace.qcL",
    defaultMessage: "Additional tax per pay (TP-1015.3)",
    description: "Trace variable L",
  },
  rounded: {
    id: "payroll.trace.rounded",
    defaultMessage: "Per-pay amount after rounding",
    description: "Trace entry of the rounding step",
  },
});

/** Variable → label (every step but Quebec provincial tax). */
const VARIABLES: Record<string, MessageDescriptor> = {
  PI: tl.pi,
  PM: tl.pm,
  D: tl.d,
  D_other: tl.dOther,
  D_total: tl.dTotal,
  max: tl.max,
  exemption: tl.exemption,
  room: tl.room,
  rate_x_earnings: tl.rateXEarnings,
  C: tl.c,
  QC: tl.qc,
  C_employer: tl.cEmployer,
  QC_employer: tl.qcEmployer,
  PIYTD: tl.piytd,
  W: tl.w,
  D2: tl.d2,
  D2_other: tl.d2Other,
  D2_total: tl.d2Total,
  C2: tl.c2,
  C2_employer: tl.c2Employer,
  IE: tl.ie,
  D1: tl.d1,
  MIE: tl.mie,
  EI: tl.ei,
  EI_employer: tl.eiEmployer,
  QIE: tl.qie,
  PPIP: tl.ppip,
  PPIP_employer: tl.ppipEmployer,
  P: tl.p,
  I: tl.i,
  F: tl.f,
  F1: tl.f1,
  F2: tl.f2,
  F5: tl.f5,
  F5A: tl.f5a,
  U1: tl.u1,
  HD: tl.hd,
  B_annual: tl.bAnnual,
  A: tl.a,
  lowest_rate: tl.lowestRate,
  R: tl.r,
  K: tl.k,
  NI: tl.ni,
  TC: tl.tc,
  K1: tl.k1,
  K2: tl.k2,
  K2Q: tl.k2q,
  K2_pension_max: tl.k2PensionMax,
  K3: tl.k3,
  K4: tl.k4,
  T3: tl.t3,
  LCF: tl.lcf,
  T: tl.t,
  abatement: tl.abatement,
  T1: tl.t1,
  T1_per_period: tl.t1PerPeriod,
  L: tl.l,
  federal_tax: tl.federalTax,
  BPAP: tl.bpap,
  TCP: tl.tcp,
  V: tl.v,
  KP: tl.kp,
  K1P: tl.k1p,
  K2P: tl.k2p,
  K3P: tl.k3p,
  K4P: tl.k4p,
  K5P: tl.k5p,
  T4: tl.t4,
  V1: tl.v1,
  V2: tl.v2,
  S: tl.s,
  Y: tl.y,
  LCP: tl.lcp,
  T2: tl.t2,
  "T2/P": tl.t2PerPeriod,
  B: tl.b,
  B1: tl.b1,
  F3: tl.f3,
  F5B: tl.f5b,
  F5BYTD: tl.f5bytd,
  A_without: tl.aWithout,
  A_with: tl.aWith,
  federal_tax_on_B: tl.federalTaxOnB,
  federal_tax_periodic: tl.federalTaxPeriodic,
  provincial_tax: tl.provincialTax,
  provincial_tax_on_B: tl.provincialTaxOnB,
  provincial_tax_periodic: tl.provincialTaxPeriodic,
};

/** Quebec provincial tax (Revenu Québec TP-1015.F) uses its own letters. */
const QUEBEC: Record<string, MessageDescriptor> = {
  G: tl.qcG,
  F: tl.qcF,
  H: tl.qcH,
  CSA: tl.qcCsa,
  J: tl.qcJ,
  J1: tl.qcJ1,
  B_annual: tl.qcBAnnual,
  I: tl.qcI,
  T: tl.qcT,
  K: tl.qcK,
  E: tl.qcE,
  K1: tl.qcK1,
  Y: tl.qcY,
  "Y/P": tl.qcYPerPeriod,
  L: tl.qcL,
};

/** The label of a trace variable, or null for a variable without one (shown by name only). */
export function variableLabel(
  fm: FormatMessage,
  step: string,
  variable: string,
  province = "",
): string | null {
  if (step === "inputs" && variable.includes(".")) return fm(tl.rounded);
  if (step === "provincial" && province === "QC" && QUEBEC[variable]) {
    return fm(QUEBEC[variable]);
  }
  const descriptor = VARIABLES[variable];
  return descriptor ? fm(descriptor) : null;
}

/** Every labelled variable (docs and tests). */
export const LABELLED_VARIABLES = Object.keys(VARIABLES);
export const QUEBEC_VARIABLES = Object.keys(QUEBEC);
