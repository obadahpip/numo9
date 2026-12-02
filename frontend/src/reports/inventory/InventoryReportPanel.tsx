"use client";

/**
 * Stock reports in the shared runner (H-07-T15): the parameters of the inventory category —
 * group by (item / category / location), location (the organisation's locations), measure
 * (value / quantity, stock aging) and item (movement detail) — and the valuation's **GL tie-out
 * card**: green "Ties to the GL" when the stock value equals the GL inventory balance, red with
 * the difference otherwise (the figures are the report's tie-out footer rows, so the exports carry
 * them too). There is no book switch: inventory isn't book-specific.
 */
import { formatMoney, Input, Select, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";
import { stockApi, type LocationRow } from "@/inventory/api";

import type { ReportBody, ReportSummary } from "../api";
import { ivm } from "./messages";

export const INVENTORY_CATEGORY = "inventory";

export function InventoryParams({
  org,
  report,
  params,
  set,
}: Readonly<{
  org: string;
  report: ReportSummary;
  params: Record<string, string>;
  set: (name: string, value: string) => void;
}>) {
  const fm = useFormatMessage();
  const [locations, setLocations] = useState<LocationRow[]>([]);
  const spec = (name: string) => report.params.find((p) => p.name === name);
  useEffect(() => {
    if (!report.params.some((p) => p.name === "location")) return;
    void stockApi.locations(org, "all").then((r) => {
      if (r.status === 200) setLocations(r.body.results);
    });
  }, [org, report]);
  const label = "flex flex-col gap-1 text-xs font-semibold text-fg";
  const groupBy = spec("group_by");
  const measure = spec("measure");
  return (
    <>
      {groupBy ? (
        <label className={label}>
          {fm(ivm.groupBy)}
          <Select
            aria-label={fm(ivm.groupBy)}
            value={params.group_by ?? String(groupBy.default ?? "item")}
            onValueChange={(value) => set("group_by", value)}
            options={groupBy.choices.map((group) => ({
              value: group,
              label: fm(ivm.groupOption, { group }),
            }))}
          />
        </label>
      ) : null}
      {spec("location") ? (
        <label className={label}>
          {fm(ivm.location)}
          <Select
            aria-label={fm(ivm.location)}
            value={params.location || "all"}
            onValueChange={(value) => set("location", value === "all" ? "" : value)}
            options={[
              { value: "all", label: fm(ivm.allLocations) },
              ...locations.map((l) => ({
                value: l.id,
                label: fm(ivm.locationOption, { code: l.code, name: l.name }),
              })),
            ]}
          />
        </label>
      ) : null}
      {measure ? (
        <label className={label}>
          {fm(ivm.measure)}
          <Select
            aria-label={fm(ivm.measure)}
            value={params.measure ?? String(measure.default ?? "value")}
            onValueChange={(value) => set("measure", value)}
            options={measure.choices.map((m) => ({
              value: m,
              label: fm(ivm.measureOption, { measure: m }),
            }))}
          />
        </label>
      ) : null}
      {spec("item") ? (
        <label className={label}>
          {fm(ivm.item)}
          <Input value={params.item ?? ""} onChange={(e) => set("item", e.target.value)} />
        </label>
      ) : null}
    </>
  );
}

export function StockTieOutCard({ body }: Readonly<{ body: ReportBody }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const total = (key: string) => {
    const row = body.totals.find((r) => r.key === key);
    return row ? row.values[row.values.length - 1] : undefined;
  };
  const difference = total("difference");
  if (difference === undefined || difference === null) return null;
  const ties = Number(difference) === 0;
  const money = (value: string | null | undefined) => formatMoney(value ?? "0", { locale });
  return (
    <section
      aria-label={
        ties ? fm(ivm.tiesTitle) : fm(ivm.differsTitle, { difference: money(difference) })
      }
      data-tie-out={ties ? "ties" : "differs"}
      className={
        ties
          ? "rounded-lg border-2 border-border-success bg-surface-success-subtle p-3"
          : "rounded-lg border-2 border-border-danger bg-surface-danger-subtle p-3"
      }
    >
      <p className={`font-semibold ${ties ? "text-fg-success" : "text-fg-danger"}`}>
        {ties ? fm(ivm.tiesTitle) : fm(ivm.differsTitle, { difference: money(difference) })}
      </p>
      <p className="text-sm text-fg">
        {fm(ivm.tieLine, { value: money(total("total")), gl: money(total("gl")) })}
      </p>
    </section>
  );
}
