/**
 * ROE chips (N-09-T09): the status of an ROE and the validation chip of a block or section —
 * icon + word, never colour alone. The icons are decorative; the words carry the meaning.
 */
import { useFormatMessage } from "@/i18n";

import { roem } from "./messages";
import type { BlockStatus, RoeStatus } from "./roeApi";

const CHIP =
  "inline-flex items-center gap-1 rounded-full border border-border px-2 py-0.5 text-xs font-bold";

const STATUS: Record<RoeStatus, { icon: string; className: string }> = {
  draft: { icon: "○", className: "text-fg" },
  ready: { icon: "●", className: "text-fg-warning" },
  submitted: { icon: "✓", className: "text-fg-success" },
  amended: { icon: "↺", className: "text-fg-muted" },
};

const STATUS_LABEL = {
  draft: roem.statusDraft,
  ready: roem.statusReady,
  submitted: roem.statusSubmitted,
  amended: roem.statusAmended,
} as const;

export function StatusChip({ status }: Readonly<{ status: RoeStatus }>) {
  const fm = useFormatMessage();
  const style = STATUS[status];
  return (
    <span data-status={status} className={`${CHIP} ${style.className}`}>
      <span aria-hidden="true">{style.icon}</span> {fm(STATUS_LABEL[status])}
    </span>
  );
}

const CHECK: Record<BlockStatus, { icon: string; className: string }> = {
  ok: { icon: "✓", className: "text-fg-success" },
  warning: { icon: "⚠", className: "text-fg-warning" },
  error: { icon: "✕", className: "text-fg-danger" },
};

const CHECK_LABEL = {
  ok: roem.chipOk,
  warning: roem.chipWarning,
  error: roem.chipError,
} as const;

export function ValidationChip({ status }: Readonly<{ status: BlockStatus }>) {
  const fm = useFormatMessage();
  const style = CHECK[status];
  return (
    <span data-validation={status} className={`${CHIP} ${style.className}`}>
      <span aria-hidden="true">{style.icon}</span> {fm(CHECK_LABEL[status])}
    </span>
  );
}
