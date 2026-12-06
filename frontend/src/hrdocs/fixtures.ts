import type { FieldGroup, LetterTemplate, PolicyDetail } from "./api";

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

// ---- policy library (M-05-T09) ---------------------------------------------------------------

export const HARASSMENT: PolicyDetail = {
  id: "33333333-3333-4333-8333-333333333333",
  title: "Workplace harassment and violence",
  description: "",
  audience: "all_employees",
  departments: [],
  active: true,
  current: {
    id: "44444444-4444-4444-8444-444444444443",
    version: 3,
    status: "published",
    body: "We do not tolerate harassment or violence.",
    change_note: "Reporting line.",
    document: null,
    published_at: "2026-11-01T15:00:00Z",
    published_by: "Dana Lee",
  },
  draft: null,
  acknowledged: 37,
  audience_size: 42,
  percent: 88,
  outstanding: 5,
  versions: [
    {
      id: "44444444-4444-4444-8444-444444444443",
      version: 3,
      status: "published",
      body: "",
      change_note: "",
      document: null,
      published_at: "2026-11-01T15:00:00Z",
      published_by: "Dana Lee",
      acknowledged: 37,
    },
    {
      id: "44444444-4444-4444-8444-444444444442",
      version: 2,
      status: "retired",
      body: "",
      change_note: "",
      document: null,
      published_at: "2026-01-04T15:00:00Z",
      published_by: "Dana Lee",
      acknowledged: 37,
    },
  ],
  not_acknowledged: [
    {
      worker: { id: "w-1", name: "Arjun Mehta" },
      worker_status: "active",
      hire_date: "2024-03-01",
      requested_at: "2026-11-01T15:00:00Z",
      last_reminded_at: "2026-11-28T15:00:00Z",
      reminder_count: 1,
    },
    {
      worker: { id: "w-2", name: "Priya Nair" },
      worker_status: "on_leave",
      hire_date: "2023-05-01",
      requested_at: "2026-11-01T15:00:00Z",
      last_reminded_at: null,
      reminder_count: 0,
    },
    {
      worker: { id: "w-3", name: "Sofia Rossi" },
      worker_status: "active",
      hire_date: "2026-12-01",
      requested_at: null,
      last_reminded_at: null,
      reminder_count: 0,
    },
    {
      worker: { id: "w-4", name: "Liam Tremblay" },
      worker_status: "active",
      hire_date: "2025-02-01",
      requested_at: "2026-11-01T15:00:00Z",
      last_reminded_at: null,
      reminder_count: 0,
    },
    {
      worker: { id: "w-5", name: "Ethan Wong" },
      worker_status: "active",
      hire_date: "2025-02-01",
      requested_at: "2026-11-01T15:00:00Z",
      last_reminded_at: null,
      reminder_count: 0,
    },
  ],
};

export const SAFETY: PolicyDetail = {
  ...HARASSMENT,
  id: "55555555-5555-4555-8555-555555555555",
  title: "Health and safety",
  current: { ...HARASSMENT.current!, id: "66666666-6666-4666-8666-666666666662", version: 2 },
  acknowledged: 42,
  percent: 100,
  outstanding: 0,
  versions: [],
  not_acknowledged: [],
};

export const CONDUCT: PolicyDetail = {
  ...HARASSMENT,
  id: "77777777-7777-4777-8777-777777777777",
  title: "Code of conduct",
  current: { ...HARASSMENT.current!, id: "88888888-8888-4888-8888-888888888883", version: 3 },
  draft: {
    id: "88888888-8888-4888-8888-888888888884",
    version: 4,
    status: "draft",
    body: "Be kind and honest.",
    change_note: "",
    document: null,
    published_at: null,
    published_by: "",
  },
  acknowledged: 40,
  percent: 95,
  outstanding: 2,
  versions: [],
  not_acknowledged: [],
};
