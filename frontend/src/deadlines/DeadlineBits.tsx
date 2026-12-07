"use client";

/**
 * Shared pieces of the deadline calendar (O-04-T14, wireframe o04-630): each type has a colour
 * **and** an icon (never colour alone), a status badge whose text names the state, the risk
 * badge [E3] and the legend.
 */
import { Badge, type BadgeTone, cn } from "@numo9/ui";

import type { FormatMessage } from "@/i18n";

import type { Deadline, DeadlineStatus, DeadlineType } from "./api";
import { m } from "./messages";

/** The chip's risk mark (the accessible name and the panel say "At risk"). */
const RISK_MARK = "!";

export type TypeGroup =
  "sales_tax" | "qst" | "payroll" | "corporate" | "slips" | "engagement" | "custom";

export const GROUP_OF: Record<DeadlineType, TypeGroup> = {
  gst_hst_return: "sales_tax",
  gst_hst_payment: "sales_tax",
  qst_return: "qst",
  qst_payment: "qst",
  payroll_remittance: "payroll",
  corp_instalment: "corporate",
  corp_balance_due: "corporate",
  t2: "corporate",
  t4: "slips",
  t4a: "slips",
  t5: "slips",
  rl1: "slips",
  engagement: "engagement",
  custom: "custom",
};

/** Icon and colour bar of each group (the legend's order). */
export const GROUP_STYLE: Record<TypeGroup, { icon: string; bar: string }> = {
  sales_tax: { icon: "◆", bar: "border-blue-700" },
  qst: { icon: "◇", bar: "border-blue-800" },
  payroll: { icon: "●", bar: "border-green-700" },
  corporate: { icon: "▲", bar: "border-amber-700" },
  slips: { icon: "■", bar: "border-red-700" },
  engagement: { icon: "★", bar: "border-neutral-900" },
  custom: { icon: "✎", bar: "border-neutral-500" },
};

export const GROUPS = Object.keys(GROUP_STYLE) as TypeGroup[];

export function typeText(t: FormatMessage, type: DeadlineType): string {
  return t(m[`type_${type}`]);
}

export function statusText(t: FormatMessage, status: DeadlineStatus): string {
  return t(m[`status_${status}`]);
}

export const STATUS_TONE: Record<DeadlineStatus, BadgeTone> = {
  overdue: "danger",
  due_soon: "warning",
  upcoming: "neutral",
  filed: "success",
  paid: "success",
};

export function TypeIcon({ type, className }: { type: DeadlineType; className?: string }) {
  const style = GROUP_STYLE[GROUP_OF[type]];
  return (
    <span aria-hidden="true" className={cn("inline-block w-4 text-center", className)}>
      {style.icon}
    </span>
  );
}

export function StatusBadge({ t, status }: { t: FormatMessage; status: DeadlineStatus }) {
  return <Badge tone={STATUS_TONE[status]}>{statusText(t, status)}</Badge>;
}

export function RiskBadge({ t, deadline }: { t: FormatMessage; deadline: Deadline }) {
  if (deadline.risk.level === "none") return null;
  return (
    <Badge tone={deadline.risk.level === "high" ? "danger" : "warning"} dot data-risk="">
      {t(m.atRisk)}
    </Badge>
  );
}

/** A deadline as a compact chip (month and week cells). */
export function Chip({
  t,
  deadline,
  onOpen,
  dateText,
}: {
  t: FormatMessage;
  deadline: Deadline;
  onOpen: (deadline: Deadline) => void;
  dateText: string;
}) {
  const style = GROUP_STYLE[GROUP_OF[deadline.type]];
  return (
    <button
      type="button"
      data-deadline={deadline.id}
      onClick={() => onOpen(deadline)}
      aria-label={t(m.row, {
        type: typeText(t, deadline.type),
        client: deadline.organisation.name,
        date: dateText,
        status: statusText(t, deadline.status),
      })}
      className={cn(
        "flex w-full items-center gap-1 truncate rounded border border-s-4 border-border bg-surface px-1 py-0.5 text-start text-xs text-fg hover:bg-surface-subtle focus-visible:outline-2 focus-visible:outline-border-focus",
        style.bar,
      )}
    >
      <TypeIcon type={deadline.type} />
      <span className="truncate">{deadline.organisation.name}</span>
      {deadline.risk.level !== "none" ? (
        <span aria-hidden="true" className="ms-auto font-bold text-fg-danger">
          {RISK_MARK}
        </span>
      ) : null}
    </button>
  );
}

export function Legend({ t }: { t: FormatMessage }) {
  return (
    <section aria-labelledby="deadlines-legend" className="rounded border border-border p-2">
      <h2 id="deadlines-legend" className="text-xs font-semibold text-fg-muted">
        {t(m.legend)}
      </h2>
      <ul className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-xs text-fg">
        {GROUPS.map((group) => (
          <li key={group} className="flex items-center gap-1">
            <span
              aria-hidden="true"
              className={cn("inline-block h-3 border-s-4", GROUP_STYLE[group].bar)}
            />
            <span aria-hidden="true">{GROUP_STYLE[group].icon}</span>
            {t(m[`group_${group}`])}
          </li>
        ))}
      </ul>
    </section>
  );
}
