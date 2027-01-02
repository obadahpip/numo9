"use client";

/**
 * Organisation home (K-05-T07; wireframes docs/design/wireframes/K-05-dashboard.md): the person's
 * widgets in a responsive grid (1 column on mobile, 2 from 768 px, 12 columns — widgets 6 wide —
 * from 1280 px). Each widget loads **on its own** (`dashboard/widgets/<key>`) with a skeleton in
 * its final size, its own error card with **Try again** (only that widget reloads) and its gated
 * or permission state: one failing widget never breaks the others.
 *
 * Z-03: the cash widgets that lead the person's layout stand in the page's colour band — the total
 * as the largest figure, the months beside it — then the five product notes, the tickets of the
 * next 90 days, and the other widgets as cards. In edit mode every widget is a card.
 *
 * **Customise dashboard** opens edit mode: reorder by dragging the handle (dnd-kit: pointer,
 * touch, keyboard — Space, arrows, Space), remove (✕), **Add widget** (the library drawer),
 * **Reset to my role's default**, **Done** saves the layout (`PUT dashboard`). Moves, additions
 * and removals are announced in a polite live region.
 */
import {
  closestCenter,
  DndContext,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
  type DragEndEvent,
} from "@dnd-kit/core";
import {
  arrayMove,
  rectSortingStrategy,
  SortableContext,
  sortableKeyboardCoordinates,
  useSortable,
} from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import {
  Button,
  CloseIcon,
  Drawer,
  ErrorState,
  ExplainPanel,
  IconButton,
  NAV_TONES,
  NavTile,
  PageHeader,
  Rosette,
  Skeleton,
  formatTime,
  type AppLocale,
  type NavIconName,
} from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useMemo, useState } from "react";

import { useFormatMessage } from "@/i18n";

import {
  orgDashboardApi,
  type DashboardBody,
  type LayoutWidget,
  type WidgetData,
  type WidgetGate,
} from "./api";
import { homeSources } from "./homeSources";
import { dm } from "./messages";
import { NextNinety } from "./NextNinety";
import { ProductNotes } from "./ProductNotes";
import { WidgetBody } from "./widgets";

/** The module each widget belongs to: its icon, as in the sidebar. */
const WIDGET_ICONS: Record<string, NavIconName> = {
  bank_cash: "banking",
  cash_in_out: "banking",
  invoices_owed: "sales",
  bills_to_pay: "purchases",
  deadlines: "tax",
  deadline_calendar: "tax",
  taxes_due: "tax",
  pnl_snapshot: "reports",
  account_watchlist: "accounting",
  approvals: "me",
  exceptions: "accounting",
  loan_payments: "finance",
  finance_kpis: "finance",
  disputes: "banking",
  top_items_by_margin: "inventory",
  management_kpis: "inventory",
};

/** The widgets that can stand in the colour band, while they lead the layout. */
const BAND_WIDGETS = new Set(["bank_cash", "cash_in_out"]);

/** The leading cash widgets of a layout: what the band holds. */
export function leadOf(widgets: LayoutWidget[]): LayoutWidget[] {
  const end = widgets.findIndex((w) => !BAND_WIDGETS.has(w.key) || w.state !== "available");
  return end < 0 ? widgets : widgets.slice(0, end);
}

type Load =
  | { status: "loading" }
  | { status: "ready"; data: WidgetData }
  | { status: "error"; reference?: string }
  | { status: "gated"; gate: WidgetGate }
  | { status: "forbidden"; gate: WidgetGate };

function useWidget(org: string, key: string): [Load, () => void] {
  const [load, setLoad] = useState<Load>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let cancelled = false;
    setLoad({ status: "loading" });
    orgDashboardApi
      .widget(org, key)
      .then((result) => {
        if (cancelled) return;
        if (result.status === 200 && result.body?.widget === key)
          setLoad({ status: "ready", data: result.body });
        else if (result.status === 402) setLoad({ status: "gated", gate: result.body });
        else if (result.status === 403) setLoad({ status: "forbidden", gate: result.body });
        else setLoad({ status: "error", reference: result.requestId });
      })
      .catch(() => !cancelled && setLoad({ status: "error" }));
    return () => {
      cancelled = true;
    };
  }, [org, key, attempt]);
  return [load, () => setAttempt((n) => n + 1)];
}

function WidgetCard({
  org,
  widget,
  editing,
  hero = false,
  onRemove,
}: {
  org: string;
  widget: LayoutWidget;
  editing: boolean;
  /** In the colour band: no card around it, its heading only for screen readers. */
  hero?: boolean;
  onRemove: () => void;
}) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [load, retry] = useWidget(org, widget.key);
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({
    id: widget.key,
    disabled: !editing,
  });
  const style = { transform: CSS.Transform.toString(transform), transition };
  const titleId = `widget-${widget.key}-title`;
  const icon = WIDGET_ICONS[widget.key] ?? "home";
  return (
    <section
      ref={setNodeRef}
      style={style}
      aria-labelledby={titleId}
      data-widget={widget.key}
      data-widget-state={load.status}
      data-tone={hero ? undefined : NAV_TONES[icon]}
      className={
        hero
          ? `flex min-h-60 flex-col md:col-span-2 ${widget.key === "bank_cash" ? "min-[1280px]:col-span-5" : "min-[1280px]:col-span-7 min-[1280px]:ps-6"}`
          : `n9-toned relative flex min-h-48 flex-col gap-4 overflow-hidden rounded-[1.125rem] border bg-surface p-5 transition-[border-color,box-shadow] duration-[var(--n9-motion-duration-fast)] md:col-span-1 min-[1280px]:col-span-6 ${
              editing ? "border-dashed border-border-strong" : "border-border"
            } ${isDragging ? "shadow-elevation-3" : ""}`
      }
    >
      {hero ? null : <Rosette className="-end-24 -bottom-28 size-64 opacity-30" />}
      <header className={hero ? "sr-only" : "relative flex items-center gap-3"}>
        {editing ? (
          <button
            type="button"
            className="flex size-touch-target shrink-0 cursor-grab items-center justify-center rounded-md text-fg-muted"
            aria-label={fm(dm.drag, { name: widget.name })}
            {...attributes}
            {...listeners}
          >
            <svg aria-hidden="true" viewBox="0 0 20 20" className="size-5" fill="currentColor">
              <circle cx="7" cy="5" r="1.5" />
              <circle cx="13" cy="5" r="1.5" />
              <circle cx="7" cy="10" r="1.5" />
              <circle cx="13" cy="10" r="1.5" />
              <circle cx="7" cy="15" r="1.5" />
              <circle cx="13" cy="15" r="1.5" />
            </svg>
          </button>
        ) : null}
        {editing || hero ? null : <NavTile icon={icon} />}
        <h2 id={titleId} className="flex-1 text-lg font-bold tracking-tight text-fg">
          {widget.name}
        </h2>
        {editing ? (
          <IconButton
            label={fm(dm.remove, { name: widget.name })}
            onClick={onRemove}
            icon={<CloseIcon />}
          />
        ) : null}
      </header>
      <div className={`relative flex grow flex-col ${editing ? "opacity-60" : ""}`}>
        {load.status === "loading" ? (
          <div role="status" aria-busy="true" className="flex flex-col gap-2">
            <span className="sr-only">{fm(dm.loading, { name: widget.name })}</span>
            <Skeleton className="h-5 w-2/3" />
            <Skeleton className="h-5 w-1/2" />
            <Skeleton className="h-16 w-full" />
          </div>
        ) : load.status === "error" ? (
          <ErrorState
            title={fm(dm.failed, { name: widget.name })}
            body={fm(dm.failedBody)}
            retryLabel={fm(dm.retry)}
            onRetry={retry}
            reference={load.reference}
            referenceLabel={(reference) => fm(dm.reference, { reference })}
            headingLevel={3}
          />
        ) : load.status === "gated" ? (
          <ExplainPanel
            kind="gated"
            title={fm(dm.gated, { name: widget.name, product: load.gate.product_name ?? "" })}
            body={fm(dm.gatedBody, { product: load.gate.product_name ?? "" })}
            actions={[
              <Link
                key="packages"
                href={`/o/${org}/settings/subscription`}
                className="text-sm font-semibold underline"
              >
                {fm(dm.seePackages)}
              </Link>,
            ]}
          />
        ) : load.status === "forbidden" ? (
          <ExplainPanel
            kind="permission"
            title={fm(dm.forbidden, { name: widget.name })}
            body={fm(dm.forbiddenBody)}
          />
        ) : (
          <WidgetBody org={org} data={load.data} locale={locale} fm={fm} hero={hero} />
        )}
      </div>
    </section>
  );
}

export function DashboardScreen({ org }: { org: string }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [body, setBody] = useState<DashboardBody | null>(null);
  const [failed, setFailed] = useState(false);
  const [loadedAt, setLoadedAt] = useState<Date | null>(null);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<LayoutWidget[]>([]);
  const [drawer, setDrawer] = useState(false);
  const [announcement, setAnnouncement] = useState("");
  const [error, setError] = useState("");
  const sources = useMemo(() => homeSources(org), [org]);

  const load = useCallback(() => {
    setFailed(false);
    void orgDashboardApi
      .layout(org)
      .then((result) => {
        if (result.status === 200 && Array.isArray(result.body?.widgets)) {
          setBody(result.body);
          setLoadedAt(new Date());
        } else setFailed(true);
      })
      .catch(() => setFailed(true));
  }, [org]);
  useEffect(load, [load]);

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 4 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  );

  // The page heading is there from the first paint: loading and failure sit under it.
  if (failed || !body) {
    return (
      <div className="flex flex-col" data-org-dashboard="" aria-busy={!failed}>
        <PageHeader title={fm(dm.title)} />
        {failed ? (
          <ErrorState
            title={fm(dm.layoutFailed)}
            body={fm(dm.failedBody)}
            retryLabel={fm(dm.retry)}
            onRetry={load}
            headingLevel={2}
          />
        ) : (
          // The skeleton keeps the final grid, so nothing jumps when the widgets arrive.
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 min-[1280px]:grid-cols-12">
            {[0, 1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-48 w-full rounded-lg min-[1280px]:col-span-6" />
            ))}
          </div>
        )}
      </div>
    );
  }

  const widgets = editing ? draft : body.widgets;
  const start = () => {
    setDraft(body.widgets);
    setEditing(true);
    setError("");
  };
  const onDragEnd = (event: DragEndEvent) => {
    const { active, over } = event;
    if (!over || active.id === over.id) return;
    const from = draft.findIndex((w) => w.key === active.id);
    const to = draft.findIndex((w) => w.key === over.id);
    if (from < 0 || to < 0) return;
    const moved = arrayMove(draft, from, to);
    setDraft(moved);
    setAnnouncement(fm(dm.moved, { name: moved[to]!.name, position: to + 1, count: moved.length }));
  };
  const remove = (key: string) => {
    const gone = draft.find((w) => w.key === key);
    setDraft(draft.filter((w) => w.key !== key));
    if (gone) setAnnouncement(fm(dm.removed, { name: gone.name }));
  };
  const add = (key: string) => {
    const found = body.library.find((w) => w.key === key);
    if (!found || draft.some((w) => w.key === key)) return;
    const settings = Object.fromEntries(
      Object.entries(found.settings_schema)
        .filter(([, spec]) => spec.default !== null && spec.default !== undefined)
        .map(([name, spec]) => [name, spec.default]),
    );
    setDraft([...draft, { ...found, settings }]);
    setAnnouncement(fm(dm.added, { name: found.name }));
  };
  const save = async () => {
    const result = await orgDashboardApi.save(
      org,
      draft.map((w) => ({ key: w.key, settings: w.settings })),
    );
    if (result.status === 200 && Array.isArray(result.body?.widgets)) {
      setBody(result.body);
      setEditing(false);
      setDrawer(false);
    } else {
      setError(fm(dm.saveFailed, { reason: result.body?.detail ?? "" }));
    }
  };
  const reset = async () => {
    const result = await orgDashboardApi.reset(org);
    if (result.status === 200 && Array.isArray(result.body?.widgets)) {
      setBody(result.body);
      setDraft(result.body.widgets);
    }
  };

  const lead = editing ? [] : leadOf(widgets);
  const rest = widgets.slice(lead.length);
  const asOf = loadedAt ? (
    <span data-as-of="">{fm(dm.asOf, { time: formatTime(loadedAt, { locale }) })}</span>
  ) : undefined;
  const customise = (
    <Button variant="secondary" size={lead.length ? "sm" : undefined} onClick={start}>
      {fm(dm.customise)}
    </Button>
  );
  const card = (widget: LayoutWidget, hero = false) => (
    <WidgetCard
      key={widget.key}
      org={org}
      widget={widget}
      editing={editing}
      hero={hero}
      onRemove={() => remove(widget.key)}
    />
  );

  return (
    <div className="relative flex flex-col gap-4" data-org-dashboard="">
      {lead.length ? (
        // The total is the headline; the page's name stays for screen readers and the tab.
        <header className="flex flex-wrap items-center justify-end gap-x-4 gap-y-1 min-[1280px]:absolute min-[1280px]:end-0 min-[1280px]:-top-[3.875rem]">
          <h1 className="sr-only">{fm(dm.title)}</h1>
          <span className="text-sm text-fg-muted">{asOf}</span>
          {customise}
        </header>
      ) : (
        <PageHeader
          className="mb-2"
          title={editing ? fm(dm.customising) : fm(dm.title)}
          meta={asOf}
          actions={
            editing ? (
              <>
                <Button variant="secondary" onClick={() => setDrawer(true)}>
                  {fm(dm.addWidget)}
                </Button>
                <Button variant="secondary" onClick={() => void reset()}>
                  {fm(dm.reset)}
                </Button>
              </>
            ) : undefined
          }
          primaryAction={
            editing ? (
              <Button variant="primary" onClick={() => void save()}>
                {fm(dm.done)}
              </Button>
            ) : (
              customise
            )
          }
        />
      )}
      {error ? (
        <p role="alert" className="text-sm text-fg-danger">
          {error}
        </p>
      ) : null}
      <p aria-live="polite" className="sr-only" data-dashboard-announcer="">
        {announcement}
      </p>
      <DndContext
        sensors={sensors}
        collisionDetection={closestCenter}
        onDragEnd={onDragEnd}
        accessibility={{ screenReaderInstructions: { draggable: fm(dm.dragInstructions) } }}
      >
        <SortableContext items={widgets.map((w) => w.key)} strategy={rectSortingStrategy}>
          <div
            className="grid grid-cols-1 gap-4 md:grid-cols-2 min-[1280px]:grid-cols-12"
            data-widget-grid=""
          >
            {lead.map((widget) => card(widget, true))}
            {editing ? null : (
              <div key="products" className="md:col-span-2 min-[1280px]:col-span-12">
                {/* The colour band ends behind the top of the notes. */}
                {lead.length ? <div data-page-band="" data-band-overlap="-76" /> : null}
                <ProductNotes org={org} sources={sources} />
                <NextNinety org={org} sources={sources} />
              </div>
            )}
            {rest.map((widget) => card(widget))}
          </div>
        </SortableContext>
      </DndContext>
      <Drawer
        open={drawer}
        onOpenChange={setDrawer}
        title={fm(dm.library)}
        description={fm(dm.libraryBody)}
        closeLabel={fm(dm.close)}
      >
        <ul className="flex flex-col gap-3" data-widget-library="">
          {body.library.map((widget) => {
            const shown = draft.some((w) => w.key === widget.key);
            return (
              <li
                key={widget.key}
                data-library-widget={widget.key}
                className="flex items-start justify-between gap-3 rounded-md border border-border p-3"
              >
                <div className="flex flex-col gap-0.5">
                  <span className="font-semibold text-fg">{widget.name}</span>
                  <span className="text-xs text-fg-muted">{widget.description}</span>
                </div>
                {shown ? (
                  <span className="text-xs text-fg-muted">{fm(dm.already)}</span>
                ) : (
                  <Button
                    size="sm"
                    variant="secondary"
                    aria-label={fm(dm.addNamed, { name: widget.name })}
                    onClick={() => add(widget.key)}
                  >
                    {fm(dm.add)}
                  </Button>
                )}
              </li>
            );
          })}
        </ul>
      </Drawer>
    </div>
  );
}
