"use client";

import { Badge, type BadgeTone } from "@numo9/ui";
import type { ReactNode } from "react";

import { useFormatMessage, type FormatMessage } from "@/i18n";

import type { ItemStatus, RequestStatus } from "./api";
import { m } from "./messages";

const ITEM_TONE: Record<ItemStatus, BadgeTone> = {
  pending: "neutral",
  uploaded: "info",
  accepted: "success",
  rejected: "danger",
  na: "neutral",
};

export function itemStatusText(t: FormatMessage, status: ItemStatus): string {
  return t(m[`item_${status}`]);
}

export function requestStatusText(t: FormatMessage, status: RequestStatus): string {
  return t(m[`status_${status}`]);
}

/** An item's status as text in a chip (never colour alone). */
export function ItemStatusChip({ status }: { status: ItemStatus }) {
  const t = useFormatMessage();
  return (
    <Badge tone={ITEM_TONE[status]} data-item-status={status}>
      {itemStatusText(t, status)}
    </Badge>
  );
}

/** A labelled progress bar (role progressbar, the percentage as its value). */
export function CompletionBar({ percent, text }: { percent: number; text: string }) {
  const t = useFormatMessage();
  const value = Math.max(0, Math.min(100, Math.round(percent)));
  return (
    <div className="flex flex-col gap-1" data-completion={value}>
      <div
        role="progressbar"
        aria-label={t(m.progressLabel)}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={value}
        aria-valuetext={text}
        className="h-3 w-full overflow-hidden rounded-full bg-surface-muted"
      >
        <div className="h-full rounded-full bg-surface-inverse" style={{ width: `${value}%` }} />
      </div>
      <p className="text-sm font-semibold text-fg">{text}</p>
    </div>
  );
}

export interface ChecklistItem {
  id: string;
  label: string;
  required: boolean;
  due_date: string | null;
  status: ItemStatus;
}

/**
 * The client's checklist (wireframes o03-622 / o03-623): title, who asks and by when, the
 * progress bar, then one large card per item — label, required / optional, due date, status chip
 * and the item's own area (`renderItem`: the upload zone and actions in the portal, O-03-T11; a
 * read-only drop zone in the builder's "preview as the client", O-03-T09). One column, mobile
 * first.
 */
export function Checklist({
  title,
  practice,
  dueDate,
  message,
  items,
  done,
  percent,
  renderItem,
  headingLevel = 2,
}: {
  title: string;
  practice: string;
  dueDate: string | null;
  message?: string;
  items: ChecklistItem[];
  done: number;
  percent: number;
  renderItem?: (item: ChecklistItem) => ReactNode;
  headingLevel?: 1 | 2;
}) {
  const t = useFormatMessage();
  const Heading = headingLevel === 1 ? "h1" : "h2";
  const Item = headingLevel === 1 ? "h2" : "h3";
  return (
    <section className="flex flex-col gap-4" data-checklist="">
      <div className="flex flex-col gap-1">
        <Heading className="text-xl font-bold text-fg sm:text-2xl">{title}</Heading>
        <p className="text-sm text-fg-muted">
          {dueDate ? t(m.requestDue, { practice, date: dueDate }) : t(m.requestNoDue, { practice })}
        </p>
        {message ? <p className="whitespace-pre-line text-sm text-fg">{message}</p> : null}
      </div>
      <CompletionBar percent={percent} text={t(m.progress, { done, total: items.length })} />
      <ul className="flex flex-col gap-3">
        {items.map((item) => (
          <li
            key={item.id}
            className="flex flex-col gap-3 rounded-lg border border-border p-4"
            data-checklist-item={item.id}
          >
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="flex flex-col gap-1">
                <Item className="text-base font-semibold text-fg">{item.label}</Item>
                <p className="text-xs text-fg-muted">
                  {item.due_date
                    ? t(m.itemMetaDue, {
                        kind: item.required ? t(m.required) : t(m.optional),
                        date: item.due_date,
                      })
                    : item.required
                      ? t(m.required)
                      : t(m.optional)}
                </p>
              </div>
              <ItemStatusChip status={item.status} />
            </div>
            {renderItem ? renderItem(item) : null}
          </li>
        ))}
      </ul>
    </section>
  );
}

/** The read-only drop zone of the builder's preview. */
export function PreviewDropZone() {
  const t = useFormatMessage();
  return (
    <div
      aria-hidden="true"
      className="flex min-h-[3.5rem] items-center justify-center rounded-md border border-dashed border-border-strong bg-surface-muted px-3 text-center text-sm text-fg-muted"
    >
      {t(m.dropZone)}
    </div>
  );
}
