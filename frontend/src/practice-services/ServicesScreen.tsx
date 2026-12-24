"use client";

import { PracticeDenied, refusalDetail } from "@/components/PracticeDenied";
import {
  Badge,
  Button,
  Checkbox,
  DataGrid,
  Dialog,
  EMPTY_VIEW,
  EmptyState,
  ErrorState,
  formatMoney,
  ToastProvider,
  useToast,
  type AppLocale,
  type DataGridColumn,
  type DataGridLabels,
  type GridViewState,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { lm } from "@/contacts/listMessages";
import { useFormatMessage, type FormatMessage } from "@/i18n";
import { anotherDialogOpen, isTypingTarget } from "@/search/shortcuts";

import { refusal, servicesApi, type Service, type ServicePrice } from "./api";
import { m } from "./messages";
import { cardFromValues, ServiceCard } from "./ServiceCard";
import { ServiceEditor } from "./ServiceEditor";

function useLabels(t: FormatMessage): DataGridLabels {
  return useMemo(
    () => ({
      grid: t(m.gridName),
      search: t(m.search),
      columns: t(lm.columns),
      density: t(lm.density),
      comfortable: t(lm.comfortable),
      compact: t(lm.compact),
      filterAll: t(lm.all),
      filterChip: (column, value) => t(lm.chip, { column, value }),
      clearFilters: t(lm.clear),
      selectAll: t(lm.selectAll),
      selectRow: (row) => t(lm.selectRow, { row }),
      selectedCount: (count) => t(lm.selected, { count }),
      clearSelection: t(lm.clearSelection),
      resultCount: (shown, total) => t(m.results, { shown, total }),
      loading: t(m.loading),
    }),
    [t],
  );
}

/** "$350.00", "$12.00 / employee". */
export function priceText(
  t: FormatMessage,
  locale: AppLocale,
  service: Pick<Service, "billing_type" | "unit_label">,
  price: ServicePrice | null,
): string {
  if (!price) return t(m.noPrice);
  const amount = formatMoney(price.amount, { locale, currency: price.currency });
  return service.billing_type === "per_unit" && service.unit_label
    ? t(m.perUnit, { price: amount, unit: service.unit_label })
    : amount;
}

function useColumns(services: Service[]): DataGridColumn<Service>[] {
  const t = useFormatMessage();
  const locale = useLocale() as AppLocale;
  return useMemo<DataGridColumn<Service>[]>(() => {
    const categories = [
      ...new Set(services.map((s) => s.category?.name ?? t(m.noCategory))),
    ].sort();
    return [
      {
        id: "name",
        header: t(m.colService),
        accessor: (row) => `${row.name} ${row.code}`,
        sortable: true,
        hideable: false,
        cell: (row) => (
          <span className="flex flex-col">
            <span className="font-semibold text-fg">
              {row.name} {row.archived ? <Badge tone="neutral">{t(m.archivedChip)}</Badge> : null}
            </span>
            <span className="text-xs text-fg-muted">{row.code}</span>
          </span>
        ),
      },
      {
        id: "category",
        header: t(m.colCategory),
        accessor: (row) => row.category?.name ?? t(m.noCategory),
        sortable: true,
        filterOptions: categories.map((name) => ({ value: name, label: name })),
      },
      {
        id: "billing",
        header: t(m.colBilling),
        accessor: (row) => row.billing_type_label,
        sortable: true,
      },
      {
        id: "price",
        header: t(m.colPrice),
        accessor: (row) => Number(row.price_today?.amount ?? -1),
        cell: (row) => (
          <span className="font-semibold tabular-nums">
            {priceText(t, locale, row, row.price_today)}
          </span>
        ),
        sortable: true,
        align: "end",
        searchable: false,
      },
      {
        id: "next_price",
        header: t(m.colNextPrice),
        accessor: (row) => row.next_price?.effective_from ?? "",
        cell: (row) =>
          row.next_price
            ? t(m.nextPrice, {
                price: formatMoney(row.next_price.amount, {
                  locale,
                  currency: row.next_price.currency,
                }),
                date: row.next_price.effective_from,
              })
            : "—",
        searchable: false,
      },
      {
        id: "tax_code",
        header: t(m.colTaxCode),
        accessor: (row) => row.default_tax_code,
      },
      {
        id: "client_sees",
        header: t(m.colClientSees),
        accessor: (row) => (row.portal_visible ? t(m.portal) : t(m.internal)),
        cell: (row) => (
          <Badge tone={row.portal_visible ? "warning" : "neutral"}>
            {row.portal_visible ? t(m.portal) : t(m.internal)}
          </Badge>
        ),
        filterOptions: [
          { value: t(m.portal), label: t(m.portal) },
          { value: t(m.internal), label: t(m.internal) },
        ],
      },
    ];
  }, [services, t, locale]);
}

/**
 * The practice's service catalogue (O-01-T10), `/p/:practice/services`: every live service with
 * its category, billing, price today, next dated price, tax code and whether clients see it in
 * the portal; search, category and "client sees" filters, archived services behind a toggle.
 * With no service yet, the empty state offers the starter set (five Canadian services). "New
 * service" and opening a row (Enter / click) show the editor drawer (O-01-T11).
 */
export function ServicesScreen({ practice }: { practice: string }) {
  const t = useFormatMessage();
  return (
    <ToastProvider labels={{ region: t(m.toastRegion, { hotkey: "F8" }), close: t(m.close) }}>
      <Services practice={practice} />
    </ToastProvider>
  );
}

type Deleting = { service: Service; refused: string | null } | null;

function Services({ practice }: { practice: string }) {
  const t = useFormatMessage();
  const { toast } = useToast();
  const [deleting, setDeleting] = useState<Deleting>(null);
  const [services, setServices] = useState<Service[]>([]);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [denied, setDenied] = useState<string | null>(null);
  const [showArchived, setShowArchived] = useState(false);
  const [view, setView] = useState<GridViewState>(EMPTY_VIEW);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [editing, setEditing] = useState<{ service: Service | null } | null>(null);

  const root = useRef<HTMLDivElement>(null);

  // Keyboard (O-01-T15, Phase 4 §3.3): N opens a new service, / focuses the search box — never
  // while typing, with a modifier, or with a dialog open.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey) return;
      if (isTypingTarget(event.target) || anotherDialogOpen()) return;
      if (event.key === "n" || event.key === "N") {
        event.preventDefault();
        setEditing({ service: null });
      } else if (event.key === "/") {
        const search = root.current?.querySelector<HTMLInputElement>("input[type=search]");
        if (search) {
          event.preventDefault();
          search.focus();
        }
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const load = useCallback(async () => {
    const result = await servicesApi.list(practice, "all");
    if (result.status === 200 && Array.isArray(result.body.services)) {
      setServices(result.body.services);
      setStatus("ready");
    } else if (result.status === 403) {
      // The role doesn't include the catalogue: the permission panel, not a loading table.
      setDenied(refusalDetail(result.body) ?? "");
    } else {
      setStatus("error");
    }
  }, [practice]);
  useEffect(() => {
    void load();
  }, [load]);

  const addStarter = async () => {
    setError("");
    const result = await servicesApi.starter(practice);
    if (result.status === 200) {
      setMessage(t(m.starterAdded, { count: result.body.count }));
      await load();
    } else {
      setError(refusal(result) ?? t(m.failed));
    }
  };

  const saved = async (service: Service) => {
    setEditing(null);
    const warnings = service.warnings ?? [];
    setMessage(
      [
        t(m.saved, { name: service.name }),
        warnings.includes("practice.service.duplicate_name") ? t(m.duplicateName) : "",
      ]
        .filter(Boolean)
        .join(" "),
    );
    await load();
  };

  const unarchive = async (service: Service) => {
    const result = await servicesApi.unarchive(service.id);
    if (result.status === 200) {
      setMessage(t(m.restored, { name: service.name }));
      await load();
    } else setError(refusal(result) ?? t(m.failed));
  };

  /** Archive with an Undo toast (Phase 4 §3.1 principle 8: undo over confirm — no money moves). */
  const archive = async (service: Service) => {
    if (service.archived) {
      setEditing(null);
      await unarchive(service);
      return;
    }
    const result = await servicesApi.archive(service.id);
    if (result.status !== 200) {
      setError(refusal(result) ?? t(m.failed));
      return;
    }
    setEditing(null);
    toast({
      title: t(m.archived, { name: service.name }),
      undo: { label: t(m.undo), altText: t(m.undoAlt), onUndo: () => void unarchive(service) },
    });
    await load();
  };

  const remove = async (service: Service) => {
    const result = await servicesApi.remove(service.id);
    if (result.status === 204) {
      setDeleting(null);
      setEditing(null);
      setMessage(t(m.deleted, { name: service.name }));
      await load();
    } else {
      setDeleting({ service, refused: refusal(result) ?? t(m.failed) });
    }
  };

  const archivedCount = services.filter((s) => s.archived).length;
  const shown = showArchived ? services : services.filter((s) => !s.archived);
  const columns = useColumns(shown);
  const labels = useLabels(t);

  if (denied !== null) return <PracticeDenied detail={denied || undefined} />;

  return (
    <div ref={root} className="flex flex-col gap-4" data-services-screen="">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-fg">{t(m.title)}</h1>
          <p className="max-w-3xl text-sm text-fg-muted">{t(m.intro)}</p>
          <p className="text-xs text-fg-muted">{t(m.shortcuts)}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {services.length > 0 ? (
            <Button variant="secondary" onClick={() => void addStarter()}>
              {t(m.addStarterShort)}
            </Button>
          ) : null}
          <Button
            variant="primary"
            aria-keyshortcuts="N"
            onClick={() => setEditing({ service: null })}
          >
            {t(m.newService)}
          </Button>
        </div>
      </header>
      {error ? (
        <p role="alert" className="text-sm font-medium text-fg-danger">
          {error}
        </p>
      ) : null}
      <p role="status" className="sr-only">
        {message}
      </p>
      {status === "ready" && services.length === 0 ? (
        <EmptyState
          title={t(m.emptyTitle)}
          body={t(m.emptyBody)}
          illustration="documents"
          headingLevel={2}
          actions={[
            <Button key="new" variant="primary" onClick={() => setEditing({ service: null })}>
              {t(m.newService)}
            </Button>,
            <Button key="starter" variant="secondary" onClick={() => void addStarter()}>
              {t(m.addStarter)}
            </Button>,
          ]}
        />
      ) : (
        <DataGrid
          data={shown}
          columns={columns}
          getRowId={(row) => row.id}
          getRowLabel={(row) => row.name}
          labels={labels}
          view={view}
          onViewChange={setView}
          status={status}
          searchPlaceholder={t(m.search)}
          onRowOpen={(row) => setEditing({ service: row })}
          errorState={
            <ErrorState
              title={t(m.loadFailed)}
              retryLabel={t(m.retry)}
              onRetry={() => void load()}
              headingLevel={2}
            />
          }
          noResultsState={<p className="p-4 text-sm text-fg-muted">{t(m.noResults)}</p>}
          toolbar={
            <span className="inline-flex min-h-touch-target items-center text-sm">
              <Checkbox
                label={t(m.showArchived, { count: archivedCount })}
                checked={showArchived}
                onCheckedChange={(checked) => setShowArchived(checked === true)}
                data-show-archived=""
              />
            </span>
          }
        />
      )}
      <ServiceEditor
        practice={practice}
        service={editing?.service ?? null}
        open={editing !== null}
        onOpenChange={(open) => (open ? undefined : setEditing(null))}
        onSaved={(service) => void saved(service)}
        onArchive={(service) => void archive(service)}
        onDelete={(service) => setDeleting({ service, refused: null })}
        preview={(values, taxCodes) => (
          <div className="flex flex-col gap-2" data-client-sees="">
            <h3 className="text-sm font-bold text-fg-muted">{t(m.cardClientSees)}</h3>
            <ServiceCard
              data={cardFromValues(values, taxCodes, editing?.service ?? null)}
              headingLevel={4}
            />
            <p className="text-xs text-fg-muted">{t(m.cardSameAsPortal)}</p>
          </div>
        )}
      />
      {deleting ? (
        <Dialog
          open
          onOpenChange={(open) => (open ? undefined : setDeleting(null))}
          title={
            deleting.refused
              ? t(m.deleteRefusedTitle, { name: deleting.service.name })
              : t(m.deleteTitle, { name: deleting.service.name })
          }
          closeLabel={t(m.close)}
          size="sm"
          footer={
            <>
              <Button variant="secondary" onClick={() => setDeleting(null)}>
                {t(m.cancel)}
              </Button>
              {deleting.refused ? (
                <Button
                  variant="primary"
                  onClick={() => {
                    const service = deleting.service;
                    setDeleting(null);
                    void archive(service);
                  }}
                >
                  {t(m.archiveInstead)}
                </Button>
              ) : (
                <Button variant="danger" onClick={() => void remove(deleting.service)}>
                  {t(m.deleteConfirm)}
                </Button>
              )}
            </>
          }
        >
          <p className={deleting.refused ? "text-sm text-fg" : "text-sm text-fg-muted"}>
            {deleting.refused ?? t(m.deleteBody)}
          </p>
        </Dialog>
      ) : null}
    </div>
  );
}
