/**
 * Remittance status chip (N-07-T13): icon + word, never colour alone (wireframe N-07.1, marker
 * 5). The icon is decorative; the word carries the meaning.
 */
import { useFormatMessage } from "@/i18n";

import { rmm } from "./messages";
import type { RemittanceStatus } from "./remittanceApi";

const STYLE: Record<RemittanceStatus, { icon: string; className: string }> = {
  open: { icon: "○", className: "text-fg" },
  due: { icon: "●", className: "text-fg-warning" },
  overdue: { icon: "⚠", className: "text-fg-danger" },
  paid: { icon: "✓", className: "text-fg-success" },
};

const LABEL = {
  open: rmm.statusOpen,
  due: rmm.statusDue,
  overdue: rmm.statusOverdue,
  paid: rmm.statusPaid,
} as const;

export function StatusChip({ status }: Readonly<{ status: RemittanceStatus }>) {
  const fm = useFormatMessage();
  const style = STYLE[status];
  return (
    <span
      data-status={status}
      className={`inline-flex items-center gap-1 rounded-full border border-border px-2 py-0.5 text-xs font-bold ${style.className}`}
    >
      <span aria-hidden="true">{style.icon}</span> {fm(LABEL[status])}
    </span>
  );
}
