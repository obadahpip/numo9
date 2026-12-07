"use client";

import {
  DndContext,
  PointerSensor,
  useDraggable,
  useDroppable,
  useSensor,
  useSensors,
  type DragEndEvent,
} from "@dnd-kit/core";
import { useRef, useState, type KeyboardEvent } from "react";

import { useFormatMessage, type FormatMessage } from "@/i18n";

import { BOARD_STATUSES, forwardMove, type Engagement, type EngagementStatus } from "./api";
import { m } from "./messages";

export const STATUS_LABELS = {
  proposed: m.status_proposed,
  awaiting_signature: m.status_awaiting_signature,
  engaged: m.status_engaged,
  in_progress: m.status_in_progress,
  in_review: m.status_in_review,
  completed: m.status_completed,
  billed: m.status_billed,
  cancelled: m.status_cancelled,
} as const;

export function statusText(t: FormatMessage, status: EngagementStatus): string {
  return t(STATUS_LABELS[status]);
}

/** Where a dragged card may land: one of its allowed manual moves, never anything else. */
export function dropTarget(card: Engagement, status: string): EngagementStatus | null {
  return card.next.includes(status as EngagementStatus) ? (status as EngagementStatus) : null;
}

function Card({
  engagement,
  onKey,
  onOpen,
}: {
  engagement: Engagement;
  onKey: (event: KeyboardEvent<HTMLElement>, engagement: Engagement) => void;
  onOpen: (engagement: Engagement) => void;
}) {
  const t = useFormatMessage();
  const { attributes, listeners, setNodeRef, isDragging } = useDraggable({ id: engagement.id });
  return (
    <li>
      <div
        ref={setNodeRef}
        {...listeners}
        {...attributes}
        role="button"
        tabIndex={0}
        aria-roledescription={undefined}
        aria-label={t(m.card, {
          number: engagement.number,
          organisation: engagement.organisation.name,
          status: statusText(t, engagement.status),
        })}
        data-card={engagement.id}
        onKeyDown={(event) => onKey(event, engagement)}
        onDoubleClick={() => onOpen(engagement)}
        className={
          "flex cursor-grab flex-col gap-1 rounded-md border border-border bg-surface p-3 text-sm shadow-elevation-1 focus-visible:outline-2 focus-visible:outline-border-focus " +
          (isDragging ? "opacity-50" : "")
        }
      >
        <span className="font-semibold text-fg">{engagement.organisation.name}</span>
        <span className="text-fg-muted">{engagement.title}</span>
        <span className="flex items-center justify-between text-xs text-fg-muted">
          <span>
            {engagement.due_date ? t(m.due, { date: engagement.due_date }) : engagement.number}
          </span>
          {engagement.owner ? (
            <span className="rounded-full bg-surface-muted px-2 py-0.5 font-semibold text-fg">
              {engagement.owner.name
                .split(" ")
                .map((part) => part[0])
                .join("")
                .slice(0, 2)}
            </span>
          ) : null}
        </span>
      </div>
    </li>
  );
}

function Column({
  status,
  cards,
  dragging,
  children,
}: {
  status: EngagementStatus;
  cards: number;
  dragging: Engagement | null;
  children: React.ReactNode;
}) {
  const t = useFormatMessage();
  const allowed = dragging ? dropTarget(dragging, status) !== null : true;
  const { setNodeRef, isOver } = useDroppable({ id: status, disabled: !allowed });
  const heading = statusText(t, status);
  return (
    <section
      ref={setNodeRef}
      aria-label={t(m.column, { status: heading, count: cards })}
      data-column={status}
      data-allowed={allowed ? "true" : "false"}
      className={
        "flex min-h-64 w-56 shrink-0 flex-col gap-2 rounded-lg border border-border bg-surface-subtle p-2 " +
        (!allowed ? "opacity-50" : isOver ? "border-border-accent" : "")
      }
    >
      <h2 className="flex items-center justify-between px-1 text-sm font-bold text-fg">
        {heading}
        <span className="rounded-full bg-surface-muted px-2 text-xs">{cards}</span>
      </h2>
      {!allowed && dragging ? (
        <p className="px-1 text-xs text-fg-muted">
          {t(m.notAllowed, { status: statusText(t, dragging.status) })}
        </p>
      ) : null}
      <ol className="flex flex-col gap-2">{children}</ol>
    </section>
  );
}

export interface EngagementsBoardProps {
  engagements: Engagement[];
  onMove: (engagement: Engagement, to: EngagementStatus) => void;
  onOpen: (engagement: Engagement) => void;
}

/**
 * Engagements board (O-02-T12, wireframe o02-610): one column per status with its WIP count; a
 * card goes only where the state machine allows — dragging (dnd-kit) dims the other columns with
 * the reason and they don't accept the drop; with the keyboard `j` / `k` move between cards, `→`
 * advances the focused card to its next allowed status, Enter opens it.
 */
export function EngagementsBoard({ engagements, onMove, onOpen }: EngagementsBoardProps) {
  const t = useFormatMessage();
  const [dragging, setDragging] = useState<Engagement | null>(null);
  const root = useRef<HTMLDivElement>(null);
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 6 } }));
  const ordered = BOARD_STATUSES.flatMap((status) =>
    engagements.filter((e) => e.status === status),
  );

  const focusCard = (index: number) => {
    const id = ordered[index]?.id;
    if (id) root.current?.querySelector<HTMLElement>(`[data-card="${id}"]`)?.focus();
  };

  const onKey = (event: KeyboardEvent<HTMLElement>, engagement: Engagement) => {
    const index = ordered.findIndex((e) => e.id === engagement.id);
    if (event.key === "j") {
      event.preventDefault();
      focusCard(Math.min(index + 1, ordered.length - 1));
    } else if (event.key === "k") {
      event.preventDefault();
      focusCard(Math.max(index - 1, 0));
    } else if (event.key === "ArrowRight") {
      const to = forwardMove(engagement);
      if (to) {
        event.preventDefault();
        onMove(engagement, to);
      }
    } else if (event.key === "Enter") {
      event.preventDefault();
      onOpen(engagement);
    }
  };

  const onDragEnd = (event: DragEndEvent) => {
    const card = engagements.find((e) => e.id === event.active.id);
    setDragging(null);
    const to = card && event.over ? dropTarget(card, String(event.over.id)) : null;
    if (card && to) onMove(card, to);
  };

  return (
    <div ref={root} className="flex flex-col gap-2" data-engagements-board="">
      <DndContext
        sensors={sensors}
        onDragStart={(event) =>
          setDragging(engagements.find((e) => e.id === event.active.id) ?? null)
        }
        onDragCancel={() => setDragging(null)}
        onDragEnd={onDragEnd}
      >
        <div className="flex gap-2 overflow-x-auto pb-2">
          {BOARD_STATUSES.map((status) => {
            const cards = engagements.filter((e) => e.status === status);
            return (
              <Column key={status} status={status} cards={cards.length} dragging={dragging}>
                {cards.map((engagement) => (
                  <Card key={engagement.id} engagement={engagement} onKey={onKey} onOpen={onOpen} />
                ))}
              </Column>
            );
          })}
        </div>
      </DndContext>
      <p className="text-xs text-fg-muted">{t(m.keyboard)}</p>
    </div>
  );
}
