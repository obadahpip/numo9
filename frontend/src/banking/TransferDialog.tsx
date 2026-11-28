"use client";

/**
 * Transfer money dialog (F-06-T07, wireframe 48): a compact dialog — preset chips ("Between my
 * accounts", "Fund petty cash", "Pay credit card", F-06-T05), From and To pickers with each
 * account's ledger balance under it and a swap button, date, amount, reference. As it is filled
 * in, the server is asked what saving would meet (`POST bank-transfers/check`): a refused rule
 * (same account, amount ≤ 0, cross-currency, archived, locked period) is shown under the fields,
 * and a transfer that would take the from-account below zero shows the inline negative-balance
 * panel (F-07-T07) with its remedies (F-07-T06) **before** saving — warn: a reason is asked and
 * sent with the transfer; block: saving stays off. Saving posts `POST bank-transfers` (one
 * journal, both accounts).
 */
import { Button, Dialog, formatMoney, Input, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useId, useMemo, useState, type FormEvent } from "react";

import { useDebounced } from "@/directory/useDebounced";
import { useFormatMessage } from "@/i18n";

import {
  bankingApi,
  transfersApi,
  type BankAccount,
  type BankTransfer,
  type Refusal,
  type TransferCheck,
} from "./api";
import { balanceLabel } from "./BankingHomeScreen";
import { m } from "./messages";
import { MIN_OVERRIDE_REASON, NegativeBalanceNotice, negativeState } from "./NegativeBalanceNotice";
import {
  applyTransferPreset,
  availableTransferPresets,
  type TransferPresetKey,
} from "./transferPresets";
import { tm } from "./transferMessages";

export const TRANSFER_CHECK_DEBOUNCE_MS = 400;
const AMOUNT = /^\d{1,15}(\.\d{1,2})?$/;

const today = () => new Date().toISOString().slice(0, 10);

export interface TransferInitial {
  from?: string | null;
  to?: string | null;
  amount?: string;
  date?: string;
  preset?: TransferPresetKey | null;
}

export interface TransferDialogProps {
  org: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  initial?: TransferInitial;
  /** After a transfer is saved (the dialog closes itself). */
  onSaved?: (transfer: BankTransfer) => void;
  /** Where a remedy opens (default: the browser). */
  navigate?: (href: string) => void;
}

type Shortfalls = NonNullable<Refusal["shortfalls"]>;

const PRESET_LABELS = {
  fund_petty_cash: tm.presetFundPettyCash,
  pay_credit_card: tm.presetPayCreditCard,
} as const;

export function TransferDialog({
  org,
  open,
  onOpenChange,
  initial,
  onSaved,
  navigate,
}: Readonly<TransferDialogProps>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const fromId = useId();
  const toId = useId();
  const [accounts, setAccounts] = useState<BankAccount[] | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [from, setFrom] = useState(initial?.from ?? "");
  const [to, setTo] = useState(initial?.to ?? "");
  const [preset, setPreset] = useState<TransferPresetKey | null>(initial?.preset ?? null);
  const [date, setDate] = useState(initial?.date || today());
  const [amount, setAmount] = useState(initial?.amount ?? "");
  const [reference, setReference] = useState("");
  const [reason, setReason] = useState("");
  const [check, setCheck] = useState<TransferCheck | null>(null);
  const [refusal, setRefusal] = useState<Refusal | null>(null);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!open || accounts !== null) return;
    bankingApi
      .accounts(org, "active")
      .then((result) => {
        if (result.status !== 200) return setLoadFailed(true);
        const found = result.body.results;
        setAccounts(found);
        if (initial?.preset && !initial.from && !initial.to) {
          const filled = applyTransferPreset(initial.preset, found);
          setFrom(filled.from_account ?? "");
          setTo(filled.to_account ?? "");
        }
      })
      .catch(() => setLoadFailed(true));
  }, [open, org, accounts, initial?.preset, initial?.from, initial?.to]);

  const byId = useMemo(() => new Map((accounts ?? []).map((a) => [a.id, a])), [accounts]);
  const source = byId.get(from);
  const target = byId.get(to);
  // Only accounts in the from-account's currency are offered as the destination (Phase 1).
  const destinations = (accounts ?? []).filter(
    (account) => !source || account.currency === source.currency,
  );
  const presets = availableTransferPresets(accounts ?? []);

  const ready = Boolean(from && to && date && AMOUNT.test(amount) && Number(amount) > 0);
  const query = useMemo(
    () => (ready ? JSON.stringify({ from_account: from, to_account: to, date, amount }) : ""),
    [ready, from, to, date, amount],
  );
  const settled = useDebounced(query, TRANSFER_CHECK_DEBOUNCE_MS);
  useEffect(() => {
    if (!open || !settled) {
      setCheck(null);
      return;
    }
    let stale = false;
    transfersApi
      .check(org, JSON.parse(settled) as { date: string })
      .then((result) => {
        if (!stale && result.status === 200) setCheck(result.body);
      })
      .catch(() => undefined);
    return () => {
      stale = true;
    };
  }, [open, org, settled]);

  // The refusal of a save wins over the last check (it is what the server said on saving).
  const refused = negativeState(refusal?.code);
  const shortfalls: Shortfalls = refused
    ? (refusal?.shortfalls ?? [])
    : settled === query
      ? (check?.shortfalls ?? [])
      : [];
  const blocked = refused
    ? refused === "block"
    : shortfalls.some((s) => s.action === "block") ||
      (shortfalls.length > 0 && check?.may_override === false);
  const panel: "warn" | "block" | null = shortfalls.length ? (blocked ? "block" : "warn") : null;
  const errors = refusal && !refused ? [] : settled === query ? (check?.errors ?? []) : [];
  const shortReason = panel === "warn" && reason.trim().length < MIN_OVERRIDE_REASON;
  const canSave = ready && !busy && !errors.length && panel !== "block" && !shortReason;

  const swap = () => {
    setFrom(to);
    setTo(from);
    setPreset(null);
    setRefusal(null);
  };

  const choosePreset = (key: TransferPresetKey | null) => {
    setPreset(key);
    setRefusal(null);
    if (key === null || !accounts) return;
    const filled = applyTransferPreset(key, accounts);
    setFrom(filled.from_account ?? "");
    setTo(filled.to_account ?? "");
  };

  const reset = () => {
    setAmount("");
    setReference("");
    setReason("");
    setRefusal(null);
    setCheck(null);
    setFailed(false);
  };

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!canSave) return;
    setBusy(true);
    setFailed(false);
    try {
      const result = await transfersApi.create(org, {
        from_account: from,
        to_account: to,
        date,
        amount,
        reference: reference.trim(),
        ...(panel === "warn" ? { override_reason: reason.trim() } : {}),
      });
      if (result.status === 201) {
        reset();
        setAccounts(null); // balances moved: read them again next time
        onOpenChange(false);
        onSaved?.(result.body);
      } else if (result.status >= 400 && result.status < 500) {
        setRefusal(result.body);
      } else {
        setFailed(true);
      }
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  const owed = (value: string) => fm(m.owed, { amount: value });
  const balanceOf = (account: BankAccount | undefined) =>
    account ? fm(tm.balance, { amount: balanceLabel(account, locale, owed) }) : "";
  const picker = (
    id: string,
    label: string,
    value: string,
    onChange: (value: string) => void,
    options: BankAccount[],
    account: BankAccount | undefined,
  ) => (
    <div className="flex flex-1 flex-col gap-1">
      <label htmlFor={id} className="text-sm font-medium text-fg">
        {label}
      </label>
      <select
        id={id}
        value={value}
        onChange={(e) => {
          onChange(e.target.value);
          setPreset(null);
          setRefusal(null);
        }}
        aria-describedby={account ? `${id}-balance` : undefined}
        className="min-h-touch-target rounded-md border border-border bg-surface px-2 text-sm text-fg"
      >
        <option value="">{fm(tm.choose)}</option>
        {options.map((item) => (
          <option key={item.id} value={item.id}>
            {item.display_name}
          </option>
        ))}
      </select>
      <p id={`${id}-balance`} className="min-h-5 text-xs text-fg-muted" data-balance="">
        {balanceOf(account)}
      </p>
    </div>
  );

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!next) reset();
        onOpenChange(next);
      }}
      title={fm(tm.title)}
      description={fm(tm.description)}
      closeLabel={fm(tm.close)}
      size="md"
    >
      {loadFailed ? (
        <p role="alert" className="text-sm text-fg-danger">
          {fm(tm.loadFailed)}
        </p>
      ) : accounts !== null && accounts.length < 2 ? (
        <p className="text-sm text-fg" data-need-two="">
          {fm(tm.needTwo)}
        </p>
      ) : (
        <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4" data-transfer-form="">
          <div role="group" aria-label={fm(tm.presets)} className="flex flex-wrap gap-2">
            <Button
              type="button"
              size="sm"
              variant={preset === null ? "primary" : "secondary"}
              aria-pressed={preset === null}
              onClick={() => choosePreset(null)}
            >
              {fm(tm.presetBetween)}
            </Button>
            {presets.map((item) => (
              <Button
                key={item.key}
                type="button"
                size="sm"
                variant={preset === item.key ? "primary" : "secondary"}
                aria-pressed={preset === item.key}
                onClick={() => choosePreset(item.key)}
                data-preset={item.key}
              >
                {fm(PRESET_LABELS[item.key])}
              </Button>
            ))}
          </div>

          <div className="flex flex-col items-stretch gap-2 sm:flex-row sm:items-start">
            {picker(fromId, fm(tm.from), from, setFrom, accounts ?? [], source)}
            <Button
              type="button"
              variant="secondary"
              size="sm"
              className="self-center sm:mt-6"
              onClick={swap}
              disabled={!from && !to}
              aria-label={fm(tm.swap)}
              title={fm(tm.swap)}
              data-swap=""
            >
              <SwapIcon />
            </Button>
            {picker(toId, fm(tm.to), to, setTo, destinations, target)}
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <label className="flex flex-col gap-1 text-sm font-medium text-fg">
              {fm(tm.date)}
              <Input
                type="date"
                value={date}
                onChange={(e) => {
                  setDate(e.target.value);
                  setRefusal(null);
                }}
                required
              />
            </label>
            <label className="flex flex-col gap-1 text-sm font-medium text-fg">
              {fm(tm.amount)}
              <Input
                inputMode="decimal"
                value={amount}
                onChange={(e) => {
                  setAmount(e.target.value.trim());
                  setRefusal(null);
                }}
                required
              />
            </label>
            <label className="flex flex-col gap-1 text-sm font-medium text-fg">
              {fm(tm.reference)}
              <Input value={reference} onChange={(e) => setReference(e.target.value)} />
            </label>
          </div>

          {errors.length ? (
            <ul role="alert" className="list-disc ps-5 text-sm text-fg-danger" data-errors="">
              {errors.map((error) => (
                <li key={error.code} data-code={error.code}>
                  {error.message}
                </li>
              ))}
            </ul>
          ) : null}
          {refusal && !refused ? (
            <p role="alert" className="text-sm text-fg-danger" data-refusal={refusal.code ?? ""}>
              {refusal.detail ?? fm(tm.failed)}
            </p>
          ) : null}
          {panel ? (
            <NegativeBalanceNotice
              state={panel}
              shortfalls={shortfalls}
              org={org}
              navigate={navigate}
              reason={reason}
              onReasonChange={panel === "warn" ? setReason : undefined}
            />
          ) : null}
          {failed ? (
            <p role="alert" className="text-sm text-fg-danger">
              {fm(tm.failed)}
            </p>
          ) : null}

          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => onOpenChange(false)}>
              {fm(tm.cancel)}
            </Button>
            <Button type="submit" disabled={!canSave}>
              {busy ? fm(tm.saving) : fm(tm.save)}
            </Button>
          </div>
        </form>
      )}
    </Dialog>
  );
}

function SwapIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 20 20" width="18" height="18" fill="none">
      <path
        d="M4 7h11m0 0-3-3m3 3-3 3M16 13H5m0 0 3-3m-3 3 3 3"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

/** "$1,000.00 transferred from TD Chequing to Petty Cash." */
export function useTransferSaved(): (transfer: BankTransfer, locale: AppLocale) => string {
  const fm = useFormatMessage();
  return (transfer, locale) =>
    fm(tm.saved, {
      amount: formatMoney(transfer.amount, { locale, currency: transfer.currency }),
      from: transfer.from_account?.name ?? "",
      to: transfer.to_account?.name ?? "",
    });
}
