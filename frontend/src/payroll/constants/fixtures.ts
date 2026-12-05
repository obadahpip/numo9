import type { PayrollConstants } from "./constantsApi";

/** The constants of the seeded July 2026 edition for Ontario (N-01-T06 answer). */
export function ontarioJuly(over: Partial<PayrollConstants> = {}): PayrollConstants {
  return {
    pay_date: "2026-07-17",
    edition: {
      id: "e-2026-07",
      name: "T4127 July 2026",
      tax_year: 2026,
      effective_from: "2026-07-01",
    },
    jurisdiction: "ON",
    quebec: false,
    federal: {
      brackets: [
        { lower: "0", upper: "58523", rate: "0.14", constant: "0" },
        { lower: "58523", upper: "117045", rate: "0.205", constant: "3804" },
      ],
      bpaf_max: "16452",
      bpaf_min: "14829",
      canada_employment_amount: "1501",
      quebec_abatement: "0.165",
    },
    provincial: {
      brackets: [{ lower: "0", upper: "53891", rate: "0.0505", constant: "0" }],
      bpa: "12989",
      constants: { surtax_rate_1: "0.2" },
    },
    pension: {
      plan: "CPP",
      rate: "0.0595",
      ympe: "74600",
      basic_exemption: "3500",
      max_contribution: "4230.45",
      second_rate: "0.04",
      yampe: "85000",
      second_max_contribution: "416",
    },
    ei: { rate: "0.0163", mie: "68900", max_premium: "1123.07", employer_multiplier: "1.4" },
    qpip: null,
    ...over,
  };
}

/** The same date for Quebec: QPP, Quebec EI and QPIP. */
export function quebecJuly(): PayrollConstants {
  const on = ontarioJuly();
  return {
    ...on,
    jurisdiction: "QC",
    quebec: true,
    pension: { ...on.pension, plan: "QPP", rate: "0.063", max_contribution: "4479.3" },
    ei: { ...on.ei, rate: "0.013", max_premium: "895.7" },
    qpip: {
      employee_rate: "0.0043",
      employer_rate: "0.00602",
      max_insurable: "103000",
      max_employee: "442.9",
      max_employer: "620.06",
    },
  };
}
