"use client";

/**
 * The input dialogs of the corporate tax screen (G-08-T15) — wireframe G-08.2 (g08-281): the
 * **tax profile** (CCPC, business-limit share and reduction, associated group note, provinces of
 * permanent establishment with allocation % — the running total must be 100 %, checked here and
 * by the server) and the **instalments paid** (manual entries until tax payments, G-09). Saving
 * either recomputes the year (the caller's `onSaved`).
 */
import { Button, CloseIcon, Dialog, Input, Switch, parseMoney, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { paymentsApi, profileApi, refusalMessage, type Payment, type Profile } from "./api";
import { corporateMessages as m } from "./messages";
import { useDay, useMoney } from "./Waterfall";

export const PROVINCES = [
  "AB",
  "BC",
  "MB",
  "NB",
  "NL",
  "NS",
  "NT",
  "NU",
  "ON",
  "PE",
  "QC",
  "SK",
  "YT",
] as const;

/** The allocations' total in hundredths (exact), e.g. "95.00". */
export function allocationTotal(rows: { percent: string }[]): string {
  const cents = rows.reduce((sum, row) => sum + Math.round(Number(row.percent || "0") * 100), 0);
  return (cents / 100).toFixed(2);
}

export function ProfileDialog({
  org,
  onClose,
  onSaved,
}: {
  org: string;
  onClose: () => void;
  onSaved: () => void;
}) {
  const fm = useFormatMessage();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    void profileApi.get(org).then((result) => {
      if (result.status === 200) setProfile(result.body);
      else setError(refusalMessage(result.body) ?? fm(m.failed));
    });
  }, [org, fm]);

  const total = profile ? allocationTotal(profile.allocations) : "100.00";
  const off = total !== "100.00";

  async function save() {
    if (!profile) return;
    setBusy(true);
    setError(null);
    const result = await profileApi.save(org, {
      ccpc: profile.ccpc,
      business_limit_share: profile.business_limit_share,
      business_limit_reduction: profile.business_limit_reduction,
      associated_group_note: profile.associated_group_note,
      allocations: profile.allocations,
    });
    setBusy(false);
    if (result.status === 200) {
      onSaved();
      return;
    }
    setError(refusalMessage(result.body) ?? fm(m.failed));
  }

  const update = (values: Partial<Profile>) =>
    setProfile((current) => (current ? { ...current, ...values } : current));
  return (
    <Dialog
      open
      onOpenChange={(open) => (open ? undefined : onClose())}
      title={fm(m.profileTitle)}
      closeLabel={fm(m.close)}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            {fm(m.cancel)}
          </Button>
          <Button variant="primary" onClick={() => void save()} disabled={!profile || off || busy}>
            {fm(m.saveProfile)}
          </Button>
        </>
      }
    >
      {profile ? (
        <div className="flex flex-col gap-4">
          <Switch
            checked={profile.ccpc}
            onCheckedChange={(ccpc) => update({ ccpc })}
            label={fm(m.ccpcLabel)}
          />
          <label className="flex flex-col gap-1 text-sm font-semibold">
            {fm(m.shareLabel)}
            <Input
              inputMode="decimal"
              value={profile.business_limit_share}
              onChange={(event) => update({ business_limit_share: event.target.value })}
            />
          </label>
          <label className="flex flex-col gap-1 text-sm font-semibold">
            {fm(m.reductionLabel)}
            <Input
              inputMode="decimal"
              value={profile.business_limit_reduction}
              onChange={(event) => update({ business_limit_reduction: event.target.value })}
            />
          </label>
          <label className="flex flex-col gap-1 text-sm font-semibold">
            {fm(m.noteLabel)}
            <Input
              value={profile.associated_group_note}
              onChange={(event) => update({ associated_group_note: event.target.value })}
            />
          </label>
          <fieldset className="flex flex-col gap-2">
            <legend className="text-sm font-semibold">{fm(m.allocationsLabel)}</legend>
            {profile.allocations.map((row, index) => (
              <div key={index} className="flex items-center gap-2">
                <select
                  aria-label={fm(m.provinceLabel, { index: index + 1 })}
                  className="rounded-md border border-border p-2"
                  value={row.province}
                  onChange={(event) =>
                    update({
                      allocations: profile.allocations.map((r, i) =>
                        i === index ? { ...r, province: event.target.value } : r,
                      ),
                    })
                  }
                >
                  {PROVINCES.map((code) => (
                    <option key={code} value={code}>
                      {code}
                    </option>
                  ))}
                </select>
                <Input
                  className="w-28 text-end"
                  inputMode="decimal"
                  aria-label={fm(m.percentLabel, { index: index + 1 })}
                  value={row.percent}
                  onChange={(event) =>
                    update({
                      allocations: profile.allocations.map((r, i) =>
                        i === index ? { ...r, percent: event.target.value } : r,
                      ),
                    })
                  }
                />
                {profile.allocations.length > 1 ? (
                  <Button
                    size="sm"
                    variant="secondary"
                    aria-label={fm(m.removeProvince, { index: index + 1 })}
                    onClick={() =>
                      update({ allocations: profile.allocations.filter((_r, i) => i !== index) })
                    }
                  >
                    <CloseIcon />
                  </Button>
                ) : null}
              </div>
            ))}
            <div className="flex items-center justify-between">
              <Button
                size="sm"
                variant="secondary"
                onClick={() =>
                  update({
                    allocations: [...profile.allocations, { province: "QC", percent: "0" }],
                  })
                }
              >
                {fm(m.addProvince)}
              </Button>
              <span
                className={`text-sm font-semibold ${off ? "text-fg-danger" : "text-fg-success"}`}
                aria-live="polite"
                data-testid="corporate-allocation-total"
              >
                {off ? fm(m.allocationMustTotal, { total }) : fm(m.allocationTotal, { total })}
              </span>
            </div>
          </fieldset>
        </div>
      ) : null}
      {error ? (
        <p role="alert" className="mt-3 text-fg-danger">
          {error}
        </p>
      ) : null}
    </Dialog>
  );
}

export function PaymentsDialog({
  org,
  year,
  onClose,
  onSaved,
}: {
  org: string;
  year: number;
  onClose: () => void;
  onSaved: () => void;
}) {
  const fm = useFormatMessage();
  const money = useMoney();
  const day = useDay();
  const locale = useLocale() as AppLocale;
  const [rows, setRows] = useState<Payment[]>([]);
  const [paidOn, setPaidOn] = useState("");
  const [amount, setAmount] = useState("");
  const [reference, setReference] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [changed, setChanged] = useState(false);

  async function load() {
    const result = await paymentsApi.list(org, year);
    if (result.status === 200) setRows(result.body.payments);
    else setError(refusalMessage(result.body) ?? fm(m.failed));
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- load once per org / year
  }, [org, year]);

  async function add() {
    setError(null);
    const parsed = parseMoney(amount, { locale }) ?? amount;
    const result = await paymentsApi.add(org, year, { paid_on: paidOn, amount: parsed, reference });
    if (result.status === 201) {
      setAmount("");
      setReference("");
      setChanged(true);
      await load();
      return;
    }
    setError(refusalMessage(result.body) ?? fm(m.failed));
  }

  async function remove(id: string) {
    const result = await paymentsApi.remove(org, year, id);
    if (result.status === 204) {
      setChanged(true);
      await load();
      return;
    }
    setError(refusalMessage(result.body) ?? fm(m.failed));
  }

  const close = () => (changed ? onSaved() : onClose());
  return (
    <Dialog
      open
      onOpenChange={(open) => (open ? undefined : close())}
      title={fm(m.paymentsTitle)}
      closeLabel={fm(m.close)}
      footer={
        <Button variant="primary" onClick={close}>
          {fm(m.close)}
        </Button>
      }
    >
      <p className="text-sm text-fg-muted">{fm(m.paymentsNote)}</p>
      {rows.length === 0 ? <p className="mt-2 text-sm">{fm(m.noPayments)}</p> : null}
      <ul className="mt-2 flex flex-col gap-1" data-testid="corporate-payments">
        {rows.map((row) => (
          <li key={row.id} className="flex items-center justify-between gap-2 text-sm">
            <span>{fm(m.paymentLine, { date: day(row.paid_on), reference: row.reference })}</span>
            <span className="flex items-center gap-2">
              <span className="font-semibold tabular-nums">{money(row.amount)}</span>
              {row.source === "manual" ? (
                <Button
                  size="sm"
                  variant="secondary"
                  aria-label={fm(m.removePayment, {
                    amount: money(row.amount),
                    date: day(row.paid_on),
                  })}
                  onClick={() => void remove(row.id)}
                >
                  <CloseIcon />
                </Button>
              ) : null}
            </span>
          </li>
        ))}
      </ul>
      <div className="mt-4 grid grid-cols-3 gap-2">
        <label className="flex flex-col gap-1 text-sm font-semibold">
          {fm(m.paidOn)}
          <Input type="date" value={paidOn} onChange={(event) => setPaidOn(event.target.value)} />
        </label>
        <label className="flex flex-col gap-1 text-sm font-semibold">
          {fm(m.reference)}
          <Input value={reference} onChange={(event) => setReference(event.target.value)} />
        </label>
        <label className="flex flex-col gap-1 text-sm font-semibold">
          {fm(m.amount)}
          <Input
            inputMode="decimal"
            value={amount}
            onChange={(event) => setAmount(event.target.value)}
          />
        </label>
      </div>
      <div className="mt-2">
        <Button variant="secondary" onClick={() => void add()} disabled={!paidOn || !amount}>
          {fm(m.addPayment)}
        </Button>
      </div>
      {error ? (
        <p role="alert" className="mt-3 text-fg-danger">
          {error}
        </p>
      ) : null}
    </Dialog>
  );
}
