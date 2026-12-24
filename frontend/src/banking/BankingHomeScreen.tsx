"use client";

/**
 * Banking home (F-01-T08, wireframe 38): one card per bank, credit card, loan, cash or clearing
 * account — type icon, name, institution and currency, the **ledger balance** (always the
 * ledger, a liability reads "owed"), the optional statement balance and its date, the
 * "Not reconciled — optional" chip and the last activity. Skeleton cards while balances load; an
 * error with **Try again** that blocks nothing else; an empty state that explains no feed is
 * needed; archived accounts under "Archived" (hidden from pickers, kept in reports) with Restore.
 */
import { Can } from "@/org/Can";
import {
  PageHeader,
  Badge,
  Button,
  EmptyState,
  ErrorState,
  Skeleton,
  formatDate,
  formatMoney,
  type AppLocale,
} from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";

import { useFormatMessage } from "@/i18n";

import { bankingApi, type BankAccount, type BankAccountType } from "./api";
import { cash } from "./cashControlMessages";
import { m, typeLabels } from "./messages";

const TIME_ZONE = "America/Toronto";

export interface BankingHomeProps {
  org: string;
  /** Opens the add-account side-sheet (F-01-T09). */
  onAddAccount?: () => void;
  /** Increment to reload the cards (after an account is added). */
  refreshKey?: number;
  /** Rendered above the cards (the add-account notice, the no-bank prompt). */
  banner?: ReactNode;
  /** Called with how many accounts (archived ones too) the organisation has, once loaded. */
  onLoaded?: (count: number) => void;
  /** More actions in the header, before Add account (Transfer money, F-06-T08). */
  actions?: ReactNode;
}

export function BankingHomeScreen({
  org,
  onAddAccount,
  refreshKey = 0,
  banner,
  onLoaded,
  actions,
}: BankingHomeProps) {
  const fm = useFormatMessage();
  const [accounts, setAccounts] = useState<BankAccount[] | null>(null);
  const [archived, setArchived] = useState<BankAccount[]>([]);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [showArchived, setShowArchived] = useState(false);
  const [status, setStatus] = useState("");
  // A notification: a new function identity must not reload the cards.
  const loaded = useRef(onLoaded);
  loaded.current = onLoaded;

  useEffect(() => {
    let cancelled = false;
    setFailed(false);
    void bankingApi.accounts(org, "all").then((result) => {
      if (cancelled) return;
      if (result.status === 200 && Array.isArray(result.body?.results)) {
        setAccounts(result.body.results.filter((a) => !a.archived_at));
        setArchived(result.body.results.filter((a) => a.archived_at));
        loaded.current?.(result.body.results.length);
      } else setFailed(true);
    });
    return () => {
      cancelled = true;
    };
  }, [org, attempt, refreshKey]);

  const restore = useCallback(
    async (account: BankAccount) => {
      const result = await bankingApi.restore(org, account.id);
      if (result.status === 200) {
        setStatus(fm(m.restored, { name: account.display_name }));
        setAttempt((n) => n + 1);
      }
    },
    [org, fm],
  );

  const header = (
    <PageHeader
      className="mb-0"
      title={fm(m.title)}
      description={fm(m.intro)}
      actions={
        <>
          <Link
            href={`/o/${org}/banking/settings`}
            className="inline-flex min-h-touch-target items-center rounded-md px-2 text-sm font-medium text-fg-muted hover:bg-surface-muted hover:text-fg lg:pointer-fine:min-h-control-md"
          >
            {fm(cash.settingsLink)}
          </Link>
          {actions}
        </>
      }
      primaryAction={
        <Can org={org} permission="accounting.banking.manage">
          <Button variant="primary" onClick={onAddAccount}>
            {fm(m.addAccount)}
          </Button>
        </Can>
      }
    />
  );

  if (failed) {
    return (
      <div className="flex flex-col gap-6">
        {header}
        {banner}
        <ErrorState
          title={fm(m.loadFailed)}
          body={fm(m.loadFailedBody)}
          retryLabel={fm(m.retry)}
          onRetry={() => setAttempt((n) => n + 1)}
          headingLevel={2}
        />
      </div>
    );
  }
  if (accounts === null) {
    return (
      <div className="flex flex-col gap-6" aria-busy="true">
        {header}
        <p className="sr-only">{fm(m.loading)}</p>
        <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3" aria-hidden="true">
          {[0, 1, 2].map((n) => (
            <li key={n} className="rounded-lg border border-border p-4" data-skeleton-card="">
              <Skeleton width="60%" />
              <div className="mt-4">
                <Skeleton width="40%" height={28} />
              </div>
              <div className="mt-3">
                <Skeleton width="80%" />
              </div>
            </li>
          ))}
        </ul>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6" data-banking-home="">
      {header}
      {banner}
      <p role="status" className="sr-only">
        {status}
      </p>
      {accounts.length === 0 ? (
        <EmptyState
          title={fm(m.emptyTitle)}
          body={fm(m.emptyBody)}
          headingLevel={2}
          actions={[
            <Can key="add" org={org} permission="accounting.banking.manage">
              <Button variant="primary" onClick={onAddAccount}>
                {fm(m.addAccount)}
              </Button>
            </Can>,
          ]}
        />
      ) : (
        <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {accounts.map((account) => (
            <li key={account.id}>
              <AccountCard org={org} account={account} />
            </li>
          ))}
        </ul>
      )}
      {archived.length > 0 ? (
        <section aria-labelledby="banking-archived" className="flex flex-col gap-3">
          <div className="flex items-center justify-between gap-3">
            <h2 id="banking-archived" className="text-lg font-semibold text-fg">
              {fm(m.archivedHeading, { count: archived.length })}
            </h2>
            <Button
              variant="ghost"
              onClick={() => setShowArchived((v) => !v)}
              aria-expanded={showArchived}
            >
              {fm(m.showArchived)}
            </Button>
          </div>
          <p className="text-sm text-fg-muted">{fm(m.archivedNote)}</p>
          {showArchived ? (
            <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3" data-archived="">
              {archived.map((account) => (
                <li key={account.id} className="opacity-70">
                  <AccountCard org={org} account={account} />
                  <div className="mt-2">
                    <Button variant="secondary" onClick={() => void restore(account)}>
                      {fm(m.restore)}
                    </Button>
                  </div>
                </li>
              ))}
            </ul>
          ) : null}
        </section>
      ) : null}
    </div>
  );
}

/** Ledger balance as shown: a liability's credit balance reads "$1,200.00 owed". A
 * foreign-currency account (R-02-T06) shows its balance in its own currency. */
export function balanceLabel(
  account: Pick<BankAccount, "ledger_balance" | "is_liability" | "currency" | "currency_balance">,
  locale: AppLocale,
  owed: (amount: string) => string,
): string {
  const value = account.currency_balance ?? account.ledger_balance;
  if (account.is_liability) {
    const flipped = value.startsWith("-") ? value.slice(1) : value === "0.00" ? value : `-${value}`;
    return owed(formatMoney(flipped, { locale, currency: account.currency }));
  }
  return formatMoney(value, { locale, currency: account.currency });
}

/** The muted base-currency line under a foreign-currency account's balance (R-02-T06). */
export function LedgerEquivalent({ account }: { account: BankAccount }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const text = ledgerEquivalent(account, locale, (amount, currency) =>
    fm(m.ledgerEquivalent, { amount, currency }),
  );
  return text ? (
    <p className="text-xs text-fg-muted tabular-nums" data-ledger-equivalent="">
      {text}
    </p>
  ) : null;
}

/** R-02-T06: the ledger (base currency) equivalent of a foreign-currency account's balance,
 * e.g. "$1,368.40 CAD in the ledger"; null for a base-currency account. */
export function ledgerEquivalent(
  account: Pick<BankAccount, "ledger_balance" | "currency_balance" | "ledger_currency">,
  locale: AppLocale,
  label: (amount: string, currency: string) => string,
): string | null {
  if (account.currency_balance === undefined || account.currency_balance === null) return null;
  const currency = account.ledger_currency ?? "CAD";
  return label(formatMoney(account.ledger_balance, { locale, currency }), currency);
}

function AccountCard({ org, account }: { org: string; account: BankAccount }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const negative = !account.is_liability && account.ledger_balance.startsWith("-");
  const subtitle = [
    fm(typeLabels[account.type]),
    account.institution,
    account.currency,
    account.masked_number,
  ]
    .filter(Boolean)
    .join(" · ");
  return (
    <article
      aria-labelledby={`bank-${account.id}`}
      className="flex h-full flex-col gap-3 rounded-lg border border-border bg-surface p-4"
      data-bank-card={account.type}
    >
      <div className="flex items-start gap-3">
        <TypeIcon type={account.type} />
        <div className="min-w-0 flex-1">
          <h2 id={`bank-${account.id}`} className="truncate text-base font-semibold text-fg">
            <Link href={`/o/${org}/banking/${account.id}`} className="hover:underline">
              {account.display_name}
            </Link>
          </h2>
          <p className="truncate text-xs text-fg-muted">{subtitle}</p>
        </div>
      </div>
      <div>
        <p className="text-xs text-fg-muted">{fm(m.ledgerBalance)}</p>
        <p
          className={`text-2xl font-semibold tracking-tight tabular-nums ${negative ? "text-fg-danger" : "text-fg"}`}
          data-ledger-balance=""
        >
          {balanceLabel(account, locale, (amount) => fm(m.owed, { amount }))}
        </p>
        <LedgerEquivalent account={account} />
        <p className="text-xs text-fg-muted">
          {account.statement_balance !== null && account.statement_balance_date
            ? fm(m.statementBalance, {
                amount: formatMoney(account.statement_balance, {
                  locale,
                  currency: account.currency,
                }),
                date: formatDate(account.statement_balance_date, { locale, timeZone: TIME_ZONE }),
              })
            : fm(m.noStatement)}
        </p>
      </div>
      <div className="mt-auto flex flex-wrap items-center justify-between gap-2">
        <Badge tone={account.is_reconciled_tracking ? "info" : "neutral"}>
          {fm(account.is_reconciled_tracking ? m.reconcileTracked : m.reconcileOptional)}
        </Badge>
        <span className="text-xs text-fg-muted">
          {account.last_activity
            ? fm(m.lastActivity, {
                date: formatDate(account.last_activity, { locale, timeZone: TIME_ZONE }),
              })
            : fm(m.noActivity)}
        </span>
      </div>
    </article>
  );
}

const ICON_PATHS: Record<"bank" | "card" | "cash", string> = {
  bank: "M3 10h18M5 10v7m4-7v7m6-7v7m4-7v7M3 20h18M12 3l9 5H3z",
  card: "M3 6h18v12H3zM3 10h18M7 15h4",
  cash: "M3 7h18v10H3zM12 9.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5",
};

function iconFor(type: BankAccountType): keyof typeof ICON_PATHS {
  if (type === "credit_card" || type === "line_of_credit") return "card";
  if (type === "cash") return "cash";
  return "bank";
}

function TypeIcon({ type }: { type: BankAccountType }) {
  return (
    <span
      aria-hidden="true"
      className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-surface-muted"
      data-type-icon={iconFor(type)}
    >
      <svg
        viewBox="0 0 24 24"
        width="20"
        height="20"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.6"
      >
        <path d={ICON_PATHS[iconFor(type)]} strokeLinejoin="round" strokeLinecap="round" />
      </svg>
    </span>
  );
}
