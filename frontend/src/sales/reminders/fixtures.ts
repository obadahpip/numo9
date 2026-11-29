/** Shared mocks of the reminder screens' tests (D-07-T10…T12): the shapes of reminders_api.py. */
import type {
  InvoiceReminders,
  ReminderLogEntry,
  ReminderSchedule,
  ReminderStep,
  ScheduleOptions,
} from "./api";

export const ORG = "acme";
export const SCHEDULE_ID = "5c5c5c5c-0000-4000-8000-000000000001";
export const INVOICE_ID = "1a1a1a1a-0000-4000-8000-000000000009";

export const OPTIONS: ScheduleOptions = {
  templates: [
    "invoice_reminder_before_due",
    "invoice_reminder_due",
    "invoice_reminder_overdue",
    "invoice_reminder_final",
  ],
  channels: ["email", "sms", "whatsapp"],
  escalations: ["notify_owner", "notify_salesperson", "credit_hold"],
  offset_min: -90,
  offset_max: 365,
};

export function step(offset: number, over: Partial<ReminderStep> = {}): ReminderStep {
  return {
    id: `57e957e9-0000-4000-8000-${String(1000 + offset + 100).padStart(12, "0")}`,
    offset_days: offset,
    template:
      offset < 0
        ? "invoice_reminder_before_due"
        : offset === 0
          ? "invoice_reminder_due"
          : offset >= 30
            ? "invoice_reminder_final"
            : "invoice_reminder_overdue",
    channel: "email",
    min_amount: "1.00",
    escalation: offset >= 30 ? ["notify_owner"] : [],
    is_active: true,
    ...over,
  };
}

export function schedule(over: Partial<ReminderSchedule> = {}): ReminderSchedule {
  return {
    id: SCHEDULE_ID,
    name: "Standard reminders",
    is_active: true,
    is_default: true,
    window_start: "09:00",
    window_end: "17:00",
    business_days_only: true,
    daily_cap_per_contact: 1,
    time_zone: "America/Toronto",
    steps: [step(0), step(7), step(14), step(30)],
    ...over,
  };
}

export function preview(offset: number, template: string, language = "en-ca") {
  const french = language === "fr-ca";
  return {
    template,
    offset_days: offset,
    language,
    subject: french ? "La facture INV-0042 arrive à échéance" : "Invoice INV-0042 is due soon",
    text: french
      ? "Bonjour Maple Dental,\n\nLa facture INV-0042 de 1 130,00 $ CAD arrive à échéance."
      : `Hello Maple Dental,\n\nInvoice INV-0042 for $1,130.00 CAD is due in ${Math.abs(offset)} days.`,
    html: "<p>…</p>",
    sample: false,
    invoice: {
      id: INVOICE_ID,
      number: "INV-0042",
      customer: "Maple Dental",
      url: `/o/${ORG}/sales/invoices/${INVOICE_ID}`,
    },
  };
}

export function logEntry(over: Partial<ReminderLogEntry> = {}): ReminderLogEntry {
  return {
    id: "10910910-0000-4000-8000-000000000001",
    invoice: { id: INVOICE_ID, number: "INV-0042", url: `/o/${ORG}/sales/invoices/${INVOICE_ID}` },
    customer: { id: "c0c0c0c0-0000-4000-8000-000000000001", name: "Maple Dental" },
    offset_days: -7,
    channel: "email",
    template: "invoice_reminder_before_due",
    scheduled_for: "2026-07-08",
    status: "sent",
    status_label: "Sent",
    reason: "",
    amount_due: "1130.00",
    recipients: ["ap@mapledental.ca"],
    escalations: [],
    text: "",
    at: "2026-07-08T14:14:00Z",
    ...over,
  };
}

export function invoiceReminders(over: Partial<InvoiceReminders> = {}): InvoiceReminders {
  return {
    invoice: { id: INVOICE_ID, number: "INV-0042" },
    paused: false,
    disputed: false,
    disputed_at: null,
    dispute_reason: "",
    opted_out: false,
    credit_hold: false,
    credit_hold_reason: "",
    eligible: true,
    reason: "",
    amount_due: "1130.00",
    schedule: { id: SCHEDULE_ID, name: "Standard reminders" },
    steps: [
      { ...step(-7), day: "2026-07-08", state: "sent", reason: "" },
      { ...step(0), day: "2026-07-15", state: "skipped", reason: "below_minimum" },
      { ...step(7), day: "2026-07-22", state: "upcoming", reason: "" },
    ],
    log: [
      logEntry(),
      logEntry({
        id: "10910910-0000-4000-8000-000000000002",
        offset_days: 0,
        scheduled_for: "2026-07-15",
        status: "skipped",
        status_label: "Skipped",
        reason: "below_minimum",
        recipients: [],
      }),
    ],
    ...over,
  };
}
