import type { FieldGroup, LetterTemplate } from "./api";

/** HR documents fixtures (M-05): two built-in templates and part of the merge-field registry. */
export const ORG = "8b0f5f3e-2f34-4c8e-9a51-6f3c2d1e0a11";

export const OFFER: LetterTemplate = {
  id: "11111111-1111-4111-8111-111111111111",
  key: "employment_offer",
  letter_type: "employment_offer",
  language: "en-ca",
  name: "Employment offer",
  subject: "Offer of employment — {{ org.display_name }}",
  body: "Dear {{ worker.first_name }},\n\nYour salary will be .",
  version: 3,
  is_builtin: true,
  i18n_key: "hrdocs.template.employment_offer",
  active: true,
  archived: false,
  slot: false,
  updated_at: "2026-12-05T10:00:00Z",
};

export const REFERENCE: LetterTemplate = {
  ...OFFER,
  id: "22222222-2222-4222-8222-222222222222",
  key: "reference",
  letter_type: "reference",
  name: "Reference letter",
  subject: "Reference for {{ worker.full_name }}",
  body: "To whom it may concern,",
  version: 1,
  i18n_key: "hrdocs.template.reference",
};

export const OFFER_FR: LetterTemplate = {
  ...OFFER,
  id: "33333333-3333-4333-8333-333333333333",
  language: "fr-ca",
  name: "Offre d’emploi",
  subject: "",
  body: "",
  version: 1,
  slot: true,
};

export const GROUPS: FieldGroup[] = [
  {
    key: "worker",
    label: "Employee",
    fields: [
      {
        key: "worker.first_name",
        tag: "{{ worker.first_name }}",
        label: "First name",
        kind: "text",
        typed: false,
      },
      {
        key: "worker.full_name",
        tag: "{{ worker.full_name }}",
        label: "Full legal name",
        kind: "text",
        typed: false,
      },
    ],
  },
  {
    key: "salary",
    label: "Salary",
    fields: [
      {
        key: "salary.annual",
        tag: "{{ salary.annual }}",
        label: "Annual salary",
        kind: "money",
        typed: true,
      },
    ],
  },
];
