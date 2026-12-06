/**
 * Fixtures of the classification screens (N-11-T09 / T10): Maple & Pine Supply Co., Ravi Singh
 * (contractor), a two-factor excerpt of the CRA factor set v1 — enough to walk the questionnaire.
 */
import type {
  Assessment,
  Badge,
  BadgesAnswer,
  Determination,
  GuidanceAnswer,
  Guidance,
  History,
  Questionnaire,
} from "./api";

export { ORG } from "../fixtures";
export const RAVI = "00000000-0000-4000-8000-0000000000a1";
export const ASSESSMENT = "00000000-0000-4000-8000-0000000000b1";

export const GUIDANCE: Guidance = {
  disclaimer:
    "This questionnaire helps you document whether a worker is an employee or a self-employed contractor. Numo9 is software, not a legal or tax adviser.",
  disclaimer_short:
    "Numo9 records your decision; it is not legal or tax advice. When in doubt, ask the CRA for a ruling (form CPT1) or Revenu Québec.",
  suggestion_not_decision: "This is a suggestion from your answers, not a decision.",
  incomplete: "Answer at least one question of each factor to get a suggestion.",
  outcomes: {
    employee_leaning: "Most of the points go to employee.",
    contractor_leaning: "Most of the points go to contractor.",
    inconclusive: "The answers don't clearly point either way.",
  },
  treatments: {
    contractor:
      "Contractor treatment selected: no CPP, EI or income tax will be withheld, and payments will appear on a T4A.",
    employee:
      "Employee treatment selected: CPP or QPP, EI and income tax will be withheld (QPIP too in Québec), and earnings will appear on a T4 (and an RL-1 in Québec).",
  },
  ytd_kept:
    "Year-to-date earnings and deductions before the effective date stay on the worker's record and slips.",
  reassess:
    "A new assessment takes effect from its own date; earlier determinations are never changed.",
  evidence: "Attach what supports your answers.",
  quebec: "",
};

export const QUESTIONNAIRE: Questionnaire = {
  code: "cra",
  name: "CRA factors — employee or self-employed",
  version: 1,
  lean_threshold: "0.650",
  client_confirmed: false,
  factors: [
    {
      code: "intention",
      title: "Intention",
      guidance: "What did both parties mean to create?",
      quebec_note: "",
      questions: [
        {
          code: "intention_agreement",
          text: "Is there a written agreement that says the worker is self-employed?",
          help: "A contract for services.",
          points_to: { yes: "contractor", no: "employee" },
        },
        {
          code: "intention_business",
          text: "Does the worker run a business?",
          help: "",
          points_to: { yes: "contractor", no: "neither" },
        },
      ],
    },
    {
      code: "control",
      title: "Control",
      guidance: "Who decides how, when and where the work is done?",
      quebec_note: "",
      questions: [
        {
          code: "control_hours",
          text: "Does the organisation set the worker's hours?",
          help: "",
          points_to: { yes: "employee", no: "contractor" },
        },
      ],
    },
  ],
};

export function assessment(overrides: Partial<Assessment> = {}): Assessment {
  return {
    id: ASSESSMENT,
    worker: { id: RAVI, name: "Ravi Singh" },
    status: "draft",
    factor_set: { code: "cra", version: 1 },
    suggestion: "",
    employee_points: 0,
    contractor_points: 0,
    determination: "",
    treatment: "",
    effective_from: null,
    created_at: "2026-11-23T15:00:00Z",
    determined_at: null,
    quebec: false,
    questionnaire: QUESTIONNAIRE,
    answers: {},
    progress: {
      answered: 0,
      total: 3,
      complete: false,
      factors: [
        { code: "intention", title: "Intention", answered: 0, total: 2 },
        { code: "control", title: "Control", answered: 0, total: 1 },
      ],
    },
    suggestion_now: {
      outcome: "inconclusive",
      outcome_label: "Inconclusive",
      employee_points: 0,
      contractor_points: 0,
      threshold: "0.650",
      employee_share: null,
      contractor_share: null,
      answered: 0,
      total: 3,
      missing_factors: ["intention", "control"],
      why: [],
    },
    determination_detail: null,
    guidance: GUIDANCE,
    locked: false,
    ...overrides,
  };
}

/** Every question answered toward contractor (6 : 0 points). */
export function completed(overrides: Partial<Assessment> = {}): Assessment {
  return assessment({
    answers: {
      intention_agreement: { id: "a1", answer: "yes", note: "", evidence: 1 },
      intention_business: { id: "a2", answer: "yes", note: "", evidence: 0 },
      control_hours: { id: "a3", answer: "no", note: "Sets own hours", evidence: 0 },
    },
    progress: {
      answered: 3,
      total: 3,
      complete: true,
      factors: [
        { code: "intention", title: "Intention", answered: 2, total: 2 },
        { code: "control", title: "Control", answered: 1, total: 1 },
      ],
    },
    suggestion_now: {
      outcome: "contractor_leaning",
      outcome_label: "Contractor-leaning",
      employee_points: 0,
      contractor_points: 6,
      threshold: "0.650",
      employee_share: "0.000",
      contractor_share: "1.000",
      answered: 3,
      total: 3,
      missing_factors: [],
      why: [
        {
          kind: "answer",
          factor: "intention",
          factor_title: "Intention",
          question: "intention_agreement",
          side: "contractor",
          points: 2,
          text: "A written agreement says the worker is self-employed. (Intention)",
        },
        {
          kind: "answer",
          factor: "control",
          factor_title: "Control",
          question: "control_hours",
          side: "contractor",
          points: 4,
          text: "The worker sets their own hours. (Control)",
        },
      ],
    },
    ...overrides,
  });
}

export function determination(overrides: Partial<Determination> = {}): Determination {
  return {
    assessment: ASSESSMENT,
    determination: "contractor",
    determination_label: "Contractor",
    treatment: "no_withholding",
    treatment_label: "No withholding — payments on a T4A (box 048)",
    effective_from: "2026-07-01",
    previous_type: "employee",
    suggestion: "contractor_leaning",
    suggestion_label: "Contractor-leaning",
    employee_points: 0,
    contractor_points: 6,
    differs_from_suggestion: false,
    reason: "Contract for services, own van",
    determined_by: { id: "u1", name: "Dana Owen" },
    determined_at: "2026-06-20T14:00:00Z",
    factor_set: { code: "cra", version: 1 },
    ...overrides,
  };
}

export function badge(overrides: Partial<Badge> = {}): Badge {
  return {
    worker: RAVI,
    name: "Ravi Singh",
    type: "contractor",
    state: "contractor",
    draft: null,
    answered: 0,
    total: 0,
    determination: ASSESSMENT,
    effective_from: "2026-07-01",
    upcoming: null,
    ...overrides,
  };
}

export function badges(results: Badge[] = [badge()]): BadgesAnswer {
  const counts = { undecided: 0, in_progress: 0, employee: 0, contractor: 0, needs_review: 0 };
  for (const item of results) counts[item.state] += 1;
  return { results, counts };
}

export function history(overrides: Partial<History> = {}): History {
  return {
    worker: { id: RAVI, name: "Ravi Singh", type: "contractor" },
    today: "2026-11-23",
    type_today: "contractor",
    treatment_today: {
      code: "no_withholding",
      slip: "T4A",
      t4a_box: "048",
      withhold_cpp_qpp: false,
      withhold_ei: false,
      withhold_income_tax: false,
      regular_run_allowed: false,
    },
    determinations: [],
    draft: null,
    badge: null,
    guidance: GUIDANCE,
    ...overrides,
  };
}

export const GUIDANCE_ANSWER: GuidanceAnswer = {
  guidance: GUIDANCE,
  questionnaire: QUESTIONNAIRE,
  quebec: false,
};
