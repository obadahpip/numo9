"use client";

/**
 * "Create asset" on the bill (I-01-T19): a panel of the bill editor listing the lines coded to a
 * fixed-asset account — **only those lines** (`GET assets/bill-links`: a line is an asset line
 * when an asset type keeps its cost in the line's account) — each with its "Create asset" button,
 * how many assets to split it into, what is left to put in the register (net of the tax claimed
 * back) and the assets already made from it (links: the bill and its assets show each other).
 * On a bill not yet approved the button is disabled with the reason; `POST
 * assets/from-bill-line` creates draft assets (I-01-T11). Nothing shows on a bill without asset
 * lines, or without access to the register.
 */
import { Button, Input, formatMoney, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";
import type { Bill } from "@/purchases/api";

import { assetUrl, assetsApi, fieldError, type BillLinks } from "./api";
import { abm } from "./billMessages";
import { assetLabels } from "./messages";

export function BillAssetPanel({
  org,
  bill,
  refresh = 0,
}: Readonly<{ org: string; bill: Bill; refresh?: number }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const id = useId();
  const [links, setLinks] = useState<BillLinks | null>(null);
  const [counts, setCounts] = useState<Record<string, string>>({});
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let cancelled = false;
    void assetsApi.billLinks(org, bill.id).then((result) => {
      if (cancelled) return;
      setLinks(result.status === 200 && Array.isArray(result.body?.lines) ? result.body : null);
    });
    return () => {
      cancelled = true;
    };
  }, [org, bill.id, refresh, reload]);

  const create = useCallback(
    async (line: string) => {
      setBusy(line);
      setStatus("");
      const count = Math.max(1, Math.min(500, Number(counts[line] || "1") || 1));
      const result = await assetsApi.fromBillLine(org, { bill_line: line, count });
      setBusy(null);
      if (result.status === 201 && Array.isArray(result.body?.results)) {
        setStatus(fm(abm.created, { count: result.body.results.length }));
        setReload((n) => n + 1);
      } else setStatus(fm(abm.failed, { reason: fieldError(result.body) ?? "" }));
    },
    [org, counts, fm],
  );

  const assetLines = links?.lines.filter((line) => line.asset_account) ?? [];
  if (!links || assetLines.length === 0) return null;
  const byId = new Map(bill.lines.map((line) => [line.id, line]));

  return (
    <section
      aria-labelledby={`${id}-title`}
      className="flex flex-col gap-3 rounded-md border border-border p-3 text-sm"
      data-bill-assets=""
    >
      <h2 id={`${id}-title`} className="font-semibold text-fg">
        {fm(abm.title)}
      </h2>
      <ul className="flex flex-col gap-3">
        {assetLines.map((line) => {
          const billLine = byId.get(line.line);
          const position = line.position + 1;
          const left = line.remaining === null ? null : Number(line.remaining);
          const canCreate = links.posted && left !== null && left > 0;
          return (
            <li key={line.line} className="flex flex-col gap-2" data-asset-line={line.line}>
              <span className="text-fg">
                {fm(abm.line, {
                  position,
                  description: billLine?.description || fm(abm.noDescription),
                  amount: formatMoney(billLine?.net ?? "0", { locale }),
                  type: line.asset_type?.name ?? "",
                })}
              </span>
              {line.assets.length ? (
                <ul className="ms-4 list-disc">
                  {line.assets.map((asset) => (
                    <li key={asset.id}>
                      <Link href={assetUrl(org, asset.id)} className="text-fg-link underline">
                        {fm(abm.asset, {
                          number: asset.number,
                          name: asset.name,
                          status: fm(assetLabels.status, { status: asset.status }),
                        })}
                      </Link>
                    </li>
                  ))}
                </ul>
              ) : null}
              <div className="flex flex-wrap items-end gap-2">
                <label className="flex flex-col gap-1 text-xs text-fg">
                  {fm(abm.count)}
                  <Input
                    inputMode="numeric"
                    className="w-20"
                    value={counts[line.line] ?? "1"}
                    disabled={!canCreate}
                    aria-label={fm(abm.countFor, { position })}
                    onChange={(e) => setCounts((all) => ({ ...all, [line.line]: e.target.value }))}
                  />
                </label>
                <Button
                  size="sm"
                  disabled={!canCreate || busy !== null}
                  aria-label={fm(abm.createFor, { position })}
                  onClick={() => void create(line.line)}
                  data-create-asset={line.line}
                >
                  {fm(abm.create)}
                </Button>
                <span className="text-xs text-fg-muted">
                  {!links.posted
                    ? fm(abm.approveFirst)
                    : left !== null && left > 0
                      ? fm(abm.remaining, {
                          amount: formatMoney(line.remaining ?? "0", { locale }),
                        })
                      : fm(abm.allocated)}
                </span>
              </div>
            </li>
          );
        })}
      </ul>
      <p role="status" className="text-sm text-fg">
        {status}
      </p>
    </section>
  );
}
