import { defineMessages, type MessageDescriptor } from "@/i18n";

import type { ObligationKind } from "./api";

/**
 * CRA / Revenu Québec terms of the tax-payment screens (G-09-T34), one key each so the French
 * catalogue carries the official wording ("versement", "acompte provisionnel", "TPS/TVH", "TVQ",
 * "Agence du revenu du Canada") — reviewed again in Phase 6 (French language).
 */
export const terms = defineMessages({
  gstHst: {
    id: "tax.payments.terms.gstHst",
    defaultMessage: "GST/HST",
    description: "CRA term: goods and services / harmonized sales tax",
  },
  qst: {
    id: "tax.payments.terms.qst",
    defaultMessage: "QST",
    description: "Revenu Québec term: Québec sales tax",
  },
  payrollRemittance: {
    id: "tax.payments.terms.payrollRemittance",
    defaultMessage: "Payroll source deductions remittance",
    description:
      "CRA term (PD7A): the remittance of CPP, EI and income tax withheld (fr: versement)",
  },
  corpInstalment: {
    id: "tax.payments.terms.corpInstalment",
    defaultMessage: "Corporate tax instalment",
    description: "CRA term: instalment payment of corporate income tax (fr: acompte provisionnel)",
  },
  corpBalance: {
    id: "tax.payments.terms.corpBalance",
    defaultMessage: "Corporate tax balance due",
    description: "CRA term: balance owing after the year end",
  },
  provPayroll: {
    id: "tax.payments.terms.provPayroll",
    defaultMessage: "Provincial payroll tax",
    description: "e.g. Ontario Employer Health Tax",
  },
  cra: {
    id: "tax.payments.terms.cra",
    defaultMessage: "Canada Revenue Agency",
    description: "Agency name",
  },
  rq: {
    id: "tax.payments.terms.rq",
    defaultMessage: "Revenu Québec",
    description: "Agency name (same in English)",
  },
  businessNumber: {
    id: "tax.payments.terms.businessNumber",
    defaultMessage: "Business Number (BN)",
    description: "CRA term",
  },
  programAccount: {
    id: "tax.payments.terms.programAccount",
    defaultMessage: "program account",
    description: "CRA term: RT, RP, RC accounts",
  },
});

export const KIND_TERM: Record<ObligationKind, MessageDescriptor> = {
  gst_hst: terms.gstHst,
  qst: terms.qst,
  payroll_remittance: terms.payrollRemittance,
  corp_instalment: terms.corpInstalment,
  corp_balance: terms.corpBalance,
  prov_payroll: terms.provPayroll,
};

export const AGENCY_TERM: Record<"cra" | "rq", MessageDescriptor> = {
  cra: terms.cra,
  rq: terms.rq,
};
