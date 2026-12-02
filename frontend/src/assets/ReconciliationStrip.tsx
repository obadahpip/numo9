"use client";

/**
 * Reconciliation strip (I-01-T16, wireframe i01-120) at the top of the register: "Register
 * 48,200.00 · GL 48,200.00 · Difference 0.00 ✓" — the register checked against the general
 * ledger every time it opens (`GET assets/reconciliation`, I-01-T13). Out of balance it turns red
 * with a drill-down: each asset type's cost and accumulated-amortization differences and the
 * journal lines the register doesn't explain. States: checking, balanced, out of balance, failed,
 * no access to balances (403). The status is always text, never colour alone.
 */
import { Button, formatDate, formatMoney, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { assetsApi, type Reconciliation } from "./api";
import { alm } from "./listMessages";

/** Decorative marks beside the status text (the text carries the meaning). */
const CHECK = "\u2713 ";
const ALERT = "! ";

type Loaded =
  | { kind: "checking" }
  | { kind: "ready"; data: Reconciliation }
  | { kind: "failed" }
  | { kind: "no_access" };

export function ReconciliationStrip({
  org,
  refresh = 0,
}: Readonly<{ org: string; refresh?: number }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const id = useId();
  const [loaded, setLoaded] = useState<Loaded>({ kind: "checking" });
  const [open, setOpen] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setLoaded({ kind: "checking" });
    void assetsApi
      .reconciliation(org)
      .then((result) => {
        if (cancelled) return;
        if (result.status === 200 && Array.isArray(result.body?.rows))
          setLoaded({ kind: "ready", data: result.body });
        else if (result.status === 403) setLoaded({ kind: "no_access" });
        else setLoaded({ kind: "failed" });
      })
      .catch(() => !cancelled && setLoaded({ kind: "failed" }));
    return () => {
      cancelled = true;
    };
  }, [org, refresh]);

  const money = (value: string) => formatMoney(value, { locale });
  const box = "rounded-md border p-3 text-sm";

  if (loaded.kind === "checking")
    return (
      <section aria-label={fm(alm.stripLabel)} className={`${box} border-border`} aria-busy>
        <p className="text-fg-muted">{fm(alm.stripChecking)}</p>
      </section>
    );
  if (loaded.kind === "failed" || loaded.kind === "no_access")
    return (
      <section aria-label={fm(alm.stripLabel)} className={`${box} border-border`}>
        <p className="text-fg-muted">
          {fm(loaded.kind === "failed" ? alm.stripFailed : alm.stripNoAccess)}
        </p>
      </section>
    );

  const data = loaded.data;
  const balanced = data.balanced;
  const register = Number(data.register_cost) - Number(data.register_accum);
  const gl = Number(data.gl_cost) - Number(data.gl_accum);
  const off = data.rows.filter((row) => !row.balanced);
  return (
    <section
      aria-label={fm(alm.stripLabel)}
      className={`${box} ${balanced ? "border-border bg-surface-subtle" : "border-border-danger"}`}
      data-reconciliation={balanced ? "balanced" : "out"}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="tabular-nums text-fg" data-strip-line="">
          {fm(alm.stripLine, {
            register: money(register.toFixed(2)),
            gl: money(gl.toFixed(2)),
            difference: money(data.difference),
          })}
        </p>
        <p className={`font-semibold ${balanced ? "text-fg-success" : "text-fg-danger"}`}>
          <span aria-hidden="true">{balanced ? CHECK : ALERT}</span>
          {fm(balanced ? alm.stripBalanced : alm.stripOut)}
        </p>
      </div>
      {!balanced ? (
        <div className="mt-2 flex flex-col gap-2">
          <Button
            size="sm"
            variant="secondary"
            aria-expanded={open}
            aria-controls={`${id}-details`}
            onClick={() => setOpen((value) => !value)}
          >
            {fm(open ? alm.stripHide : alm.stripDetails)}
          </Button>
          {open ? (
            <ul id={`${id}-details`} className="flex flex-col gap-2" data-strip-details="">
              {off.map((row) => (
                <li key={row.asset_type_id} className="flex flex-col gap-1">
                  <span className="font-semibold text-fg">
                    {fm(alm.stripType, {
                      type: row.asset_type,
                      costDifference: money(row.cost_difference),
                      accumDifference: money(row.accum_difference),
                      account: row.cost_account,
                    })}
                  </span>
                  <ul className="ms-4 list-disc text-fg-muted">
                    {row.offending.map((line) => (
                      <li key={`${line.entry}-${line.line_id}`} data-offending-line="">
                        {fm(alm.stripLineRow, {
                          number: line.entry_number ?? "—",
                          date: line.date ? formatDate(line.date, { locale }) : "—",
                          account: line.account,
                          amount: money(Number(line.debit) > 0 ? line.debit : `-${line.credit}`),
                          description: line.description,
                        })}
                      </li>
                    ))}
                  </ul>
                  {row.more ? (
                    <span className="text-xs text-fg-muted">{fm(alm.stripMore)}</span>
                  ) : null}
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
