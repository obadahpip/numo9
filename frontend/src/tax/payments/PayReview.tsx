"use client";

/**
 * Payment review (G-09-T29, wireframe G-09.2 markers 1–4 and 6), a drawer beside the Tax
 * payments list:
 *
 * - the **pre-flight checklist** (re-run when the amount, account or date changes);
 * - the **review**: payee, program account, period, due date; the amount (forgiving input, ≤ the
 *   balance, part payments allowed), the bank account it leaves from, pay today or schedule for
 *   the due date; "How this payment is sent" (route, provider, fees) behind a disclosure; the
 *   **posting preview** (Dr the liability / Cr the bank);
 * - the single confirm button naming the amount and the agency ("Pay $1,234.56 to CRA"). It
 *   **disables on the first click** (a ref guards the same tick), so a double click sends one
 *   request; the server answers a repeat with the payment already started (idempotency key);
 * - a **live status region** (`role="status"`) announcing Initiated → Submitted → Confirmed with
 *   the confirmation number, polling the payment's status while it moves; the provider-down
 *   sentence offers the assisted route (`renderAssisted`, G-09-T30);
 * - a step-up code field when the server asks for one (403 `step_up_required`).
 */
import { Button, cn, Drawer, INPUT_BASE, parseMoney, RadioGroup, SkeletonText } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useRef, useState, type ReactNode } from "react";

import { useFormatMessage } from "@/i18n";

import {
  firstError,
  MOVING,
  taxPaymentsApi,
  type ObligationDetail,
  type ObligationKind,
  type PaymentState,
  type PayResult,
  type Preflight,
  type PreflightRefusal,
} from "./api";
import { agencyShort, formatDay, formatMoney } from "./format";
import { sm } from "./messages";
import { PreflightChecklist } from "./PreflightChecklist";
import { pm } from "./reviewMessages";

/** How often the live region asks for the status while the payment moves (ms). */
export const POLL_MS = 2000;
const DASH = " – ";

const LIABILITY: Record<ObligationKind, typeof pm.liabilityGst> = {
  gst_hst: pm.liabilityGst,
  qst: pm.liabilityQst,
  payroll_remittance: pm.liabilityPayroll,
  corp_instalment: pm.liabilityCorp,
  corp_balance: pm.liabilityCorp,
  prov_payroll: pm.liabilityEht,
};

export interface PayReviewProps {
  org: string;
  obligationId: string;
  onClose: () => void;
  /** Something changed (a payment started): the list reloads. */
  onChanged: () => void;
  /** The assisted route panel (G-09-T30). */
  renderAssisted?: (detail: ObligationDetail, onRecorded: () => void) => ReactNode;
}

function isRefusal(body: unknown): body is PreflightRefusal {
  return Boolean(body && typeof body === "object" && "checks" in body && "can_pay" in body);
}

export function PayReview({
  org,
  obligationId,
  onClose,
  onChanged,
  renderAssisted,
}: Readonly<PayReviewProps>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const ids = useId();
  const [detail, setDetail] = useState<ObligationDetail | null>(null);
  const [failed, setFailed] = useState(false);
  const [preflight, setPreflight] = useState<Preflight | null>(null);
  const [amountText, setAmountText] = useState("");
  const [account, setAccount] = useState("");
  const [when, setWhen] = useState<"now" | "due">("now");
  const [totp, setTotp] = useState("");
  const [needsCode, setNeedsCode] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [live, setLive] = useState("");
  const [paymentId, setPaymentId] = useState<string | null>(null);
  const guard = useRef(false);
  const money = useCallback((value: string) => formatMoney(locale, value), [locale]);

  const load = useCallback(async () => {
    setFailed(false);
    const answer = await taxPaymentsApi.obligation(org, obligationId);
    if (answer.status === 200 && answer.body) {
      const body = answer.body;
      setDetail(body);
      setPreflight(body.preflight);
      setAmountText(body.balance);
      setAccount(body.route.default_source_account?.id ?? body.bank_accounts[0]?.id ?? "");
      if (body.in_flight) setPaymentId(body.in_flight.id);
    } else setFailed(true);
  }, [org, obligationId]);
  useEffect(() => {
    void load();
  }, [load]);

  const amount = parseMoney(amountText, { locale: locale.startsWith("fr") ? "fr-CA" : "en-CA" });
  const amountOk =
    amount !== null &&
    detail !== null &&
    Number(amount) > 0 &&
    Number(amount) <= Number(detail.balance);

  // Re-run the pre-flight when what is paid changes (not on the first load: it came with it).
  const first = useRef(true);
  useEffect(() => {
    if (!detail) return;
    if (first.current) {
      first.current = false;
      return;
    }
    if (!amountOk) return;
    const timer = setTimeout(() => {
      void taxPaymentsApi
        .obligation(org, obligationId, {
          amount: amount ?? undefined,
          source_account: account || undefined,
          payment_date: when === "due" ? detail.due_date : undefined,
        })
        .then((answer) => {
          if (answer.status === 200 && answer.body) setPreflight(answer.body.preflight);
        });
    }, 300);
    return () => clearTimeout(timer);
  }, [org, obligationId, detail, amount, amountOk, account, when]);

  const describe = useCallback(
    (state: Pick<PaymentState, "status" | "confirmation_no" | "failure_reason">, date?: string) => {
      if (state.status === "confirmed")
        return fm(pm.statusConfirmed, { number: state.confirmation_no });
      if (state.status === "awaiting_approval") return fm(pm.statusAwaiting);
      if (state.status === "scheduled") return fm(pm.statusScheduled, { date: date ?? "" });
      if (state.status === "failed") return fm(pm.statusFailed, { reason: state.failure_reason });
      return fm(pm.statusNow, { status: fm(sm[state.status]).toLowerCase() });
    },
    [fm],
  );

  // Poll the status while the payment moves (initiated / submitted).
  const [moving, setMoving] = useState(false);
  useEffect(() => {
    if (!paymentId || !moving) return;
    const timer = setInterval(() => {
      void taxPaymentsApi.status(org, paymentId).then((answer) => {
        if (answer.status !== 200 || !answer.body) return;
        setLive(describe(answer.body));
        if (!MOVING.has(answer.body.status)) {
          setMoving(false);
          onChanged();
        }
      });
    }, POLL_MS);
    return () => clearInterval(timer);
  }, [org, paymentId, moving, describe, onChanged]);

  async function pay() {
    if (guard.current || !detail || !amountOk) return;
    guard.current = true;
    setSending(true);
    setError("");
    const answer = await taxPaymentsApi.pay(org, {
      obligation: detail.id,
      amount: amount ?? undefined,
      source_account: account || null,
      scheduled_for: when === "due" ? detail.due_date : null,
      totp_code: totp || undefined,
    });
    const body = answer.body as unknown;
    if (answer.status === 201 || answer.status === 200) {
      const result = body as PayResult;
      const payment = result.payment;
      setPaymentId(payment.id);
      if (!result.created && result.message) setLive(result.message);
      else
        setLive(
          describe(payment, payment.scheduled_for ? formatDay(locale, payment.scheduled_for) : ""),
        );
      if (result.send_error) setError(result.send_error.message);
      setMoving(MOVING.has(payment.status) && !result.send_error);
      onChanged();
      return; // the button stays disabled: the payment exists
    }
    guard.current = false;
    setSending(false);
    if (answer.status === 403 && (body as { code?: string } | null)?.code === "step_up_required") {
      setNeedsCode(true);
      setError(firstError(body) ?? "");
      return;
    }
    if (answer.status === 400 && isRefusal(body)) {
      setPreflight({ can_pay: body.can_pay, checks: body.checks });
      setError(body.detail);
      return;
    }
    setError(firstError(body) ?? fm(pm.loadFailed));
  }

  const title = detail ? fm(pm.reviewTitle, { label: detail.label }) : fm(pm.loading);
  const agency = detail ? agencyShort(detail.agency, locale) : "";
  const shownAmount = amountOk && amount ? money(amount) : detail ? money(detail.balance) : "";
  const assistedOnly =
    detail?.route.route === "assisted_only" || detail?.route.route === "unavailable";

  return (
    <Drawer
      open
      onOpenChange={(open) => (open ? undefined : onClose())}
      title={title}
      closeLabel={fm(pm.close)}
      size="lg"
      footer={
        detail && !assistedOnly && detail.can.initiate ? (
          <Button
            onClick={() => void pay()}
            disabled={sending || !amountOk || !(preflight?.can_pay ?? false) || Boolean(paymentId)}
            aria-describedby={`${ids}-live`}
            data-pay-button=""
          >
            {sending
              ? fm(pm.sending)
              : when === "due"
                ? fm(pm.scheduleButton, {
                    amount: shownAmount,
                    date: formatDay(locale, detail.due_date),
                  })
                : fm(pm.payButton, { amount: shownAmount, agency })}
          </Button>
        ) : null
      }
    >
      {failed ? (
        <p role="alert" className="text-fg-danger">
          {fm(pm.loadFailed)}
        </p>
      ) : !detail || !preflight ? (
        <div role="status" aria-label={fm(pm.loading)}>
          <SkeletonText lines={6} />
        </div>
      ) : (
        <div className="flex flex-col gap-6 pt-2">
          <PreflightChecklist preflight={preflight} />
          <section aria-labelledby={`${ids}-review`} className="flex flex-col gap-3">
            <h3 id={`${ids}-review`} className="font-semibold text-fg">
              {fm(pm.reviewHeading)}
            </h3>
            <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-1">
              <dt className="text-fg-muted">{fm(pm.payee)}</dt>
              <dd>{detail.agency_label}</dd>
              <dt className="text-fg-muted">{fm(pm.programAccount)}</dt>
              <dd className="tabular-nums">{detail.program_account}</dd>
              {detail.period_start && detail.period_end ? (
                <>
                  <dt className="text-fg-muted">{fm(pm.period)}</dt>
                  <dd>
                    {[
                      formatDay(locale, detail.period_start),
                      formatDay(locale, detail.period_end),
                    ].join(DASH)}
                  </dd>
                </>
              ) : null}
              <dt className="text-fg-muted">{fm(pm.dueDate)}</dt>
              <dd>{formatDay(locale, detail.due_date)}</dd>
            </dl>
            {!assistedOnly ? (
              <>
                <div className="flex flex-col gap-1 font-medium">
                  <label htmlFor={`${ids}-amount`}>{fm(pm.amount)}</label>
                  <input
                    id={`${ids}-amount`}
                    inputMode="decimal"
                    value={amountText}
                    disabled={Boolean(paymentId)}
                    aria-invalid={!amountOk || undefined}
                    aria-describedby={`${ids}-amount-help`}
                    onChange={(event) => setAmountText(event.target.value)}
                    className={cn(INPUT_BASE, "max-w-xs tabular-nums")}
                  />
                  <span
                    id={`${ids}-amount-help`}
                    className={cn(
                      "text-xs font-normal",
                      amountOk ? "text-fg-muted" : "text-fg-danger",
                    )}
                  >
                    {fm(amountOk ? pm.amountHelp : pm.amountInvalid, {
                      balance: money(detail.balance),
                    })}
                  </span>
                </div>
                <label className="flex flex-col gap-1 font-medium" htmlFor={`${ids}-account`}>
                  {fm(pm.sourceAccount)}
                  <select
                    id={`${ids}-account`}
                    value={account}
                    disabled={Boolean(paymentId)}
                    onChange={(event) => setAccount(event.target.value)}
                    className={cn(INPUT_BASE, "max-w-md")}
                  >
                    <option value="" disabled>
                      {fm(pm.chooseAccount)}
                    </option>
                    {detail.bank_accounts.map((bank) => (
                      <option key={bank.id} value={bank.id}>
                        {bank.name}
                      </option>
                    ))}
                  </select>
                </label>
                <p id={`${ids}-when`} className="font-medium">
                  {fm(pm.when)}
                </p>
                <RadioGroup
                  aria-labelledby={`${ids}-when`}
                  value={when}
                  onValueChange={(value) => setWhen(value as "now" | "due")}
                  disabled={Boolean(paymentId)}
                  options={[
                    { value: "now", label: fm(pm.payNow) },
                    {
                      value: "due",
                      label: fm(pm.payOnDue, { date: formatDay(locale, detail.due_date) }),
                    },
                  ]}
                />
                <details className="rounded-md border border-border p-3">
                  <summary className="cursor-pointer font-medium">{fm(pm.howSent)}</summary>
                  <p className="mt-2 text-fg-muted">
                    {detail.route.route === "bank_file"
                      ? fm(pm.howBankFile, { agency: detail.agency_label })
                      : fm(pm.howProvider, {
                          provider: detail.route.label || detail.route.provider_key,
                          agency: detail.agency_label,
                        })}
                  </p>
                </details>
                <section
                  aria-labelledby={`${ids}-posting`}
                  className="rounded-md bg-surface-muted p-3"
                >
                  <h4 id={`${ids}-posting`} className="mb-1 font-medium">
                    {fm(pm.postingTitle)}
                  </h4>
                  <p className="tabular-nums">
                    {fm(pm.postingDebit, {
                      account: fm(LIABILITY[detail.kind]),
                      amount: shownAmount,
                    })}
                  </p>
                  <p className="tabular-nums">
                    {fm(pm.postingCredit, {
                      account:
                        detail.bank_accounts.find((bank) => bank.id === account)?.name ?? "—",
                      amount: shownAmount,
                    })}
                  </p>
                </section>
                {needsCode ? (
                  <label className="flex flex-col gap-1 font-medium" htmlFor={`${ids}-totp`}>
                    {fm(pm.totpLabel)}
                    <input
                      id={`${ids}-totp`}
                      inputMode="numeric"
                      autoComplete="one-time-code"
                      value={totp}
                      onChange={(event) => setTotp(event.target.value)}
                      className={cn(INPUT_BASE, "max-w-40 tabular-nums")}
                    />
                  </label>
                ) : null}
              </>
            ) : null}
          </section>
          {error ? (
            <p role="alert" className="text-fg-danger">
              {error}
            </p>
          ) : null}
          <p
            id={`${ids}-live`}
            role="status"
            aria-live="polite"
            className="font-medium text-fg"
            data-live=""
          >
            {live}
          </p>
          {paymentId ? (
            <Link className="font-semibold underline" href={`/o/${org}/tax/payments/${paymentId}`}>
              {fm(pm.openPayment)}
            </Link>
          ) : null}
          {/* The assisted route is always available (G-09 rules); first when the provider failed. */}
          {renderAssisted
            ? renderAssisted(detail, () => {
                onChanged();
                void load();
              })
            : null}
        </div>
      )}
    </Drawer>
  );
}
