/** The words of the reminder screens (D-07-T10, T11): steps, templates, channels, reasons. */
import type { FormatMessage } from "@/i18n";

import type { ReminderChannel, ReminderEscalation, ReminderTemplate, StepState } from "./api";
import { rem } from "./messages";

export function stepWhen(fm: FormatMessage, offset: number): string {
  if (offset < 0) return fm(rem.stepBefore, { days: -offset });
  if (offset === 0) return fm(rem.stepOn);
  return fm(rem.stepAfter, { days: offset });
}

const TEMPLATES = {
  invoice_reminder_before_due: rem.tplBefore,
  invoice_reminder_due: rem.tplDue,
  invoice_reminder_overdue: rem.tplOverdue,
  invoice_reminder_final: rem.tplFinal,
} as const;

export function templateLabel(fm: FormatMessage, template: ReminderTemplate): string {
  return fm(TEMPLATES[template]);
}

const CHANNELS = { email: rem.chEmail, sms: rem.chSms, whatsapp: rem.chWhatsapp } as const;

export function channelLabel(fm: FormatMessage, channel: ReminderChannel): string {
  return fm(CHANNELS[channel]);
}

const ESCALATIONS = {
  notify_owner: rem.escOwner,
  notify_salesperson: rem.escSalesperson,
  credit_hold: rem.escHold,
} as const;

export function escalationLabel(fm: FormatMessage, action: ReminderEscalation): string {
  return fm(ESCALATIONS[action]);
}

const STATES = {
  sent: rem.stSent,
  would_send: rem.stWouldSend,
  skipped: rem.stSkipped,
  failed: rem.stFailed,
  due: rem.stDue,
  upcoming: rem.stUpcoming,
} as const;

export function stateLabel(fm: FormatMessage, state: StepState): string {
  return fm(STATES[state]);
}

const REASONS: Record<string, (typeof rem)[keyof typeof rem]> = {
  not_posted: rem.rsNotPosted,
  void: rem.rsVoid,
  paid: rem.rsPaid,
  disputed: rem.rsDisputed,
  opted_out: rem.rsOptedOut,
  paused: rem.rsPaused,
  no_due_date: rem.rsNoDueDate,
  below_minimum: rem.rsBelowMinimum,
  credit_covered: rem.rsCreditCovered,
  no_email: rem.rsNoEmail,
  no_phone: rem.rsNoPhone,
  superseded: rem.rsSuperseded,
  missed: rem.rsMissed,
};

/** Why a reminder didn't go out, in words (the server's reason codes). */
export function reasonText(fm: FormatMessage, code: string): string {
  const known = REASONS[code];
  return known ? fm(known) : fm(rem.rsOther, { code });
}
