"use client";

/**
 * Reconcile a bank account — two panes (F-05-T12, wireframe 61). Left: the statement lines not
 * reconciled yet, oldest first; the focused one has the heavy border. Right: tabs Match
 * (suggestions with their confidence chips, F-05-T04) · Create (spend / receive / transfer / rule,
 * F-05-T08) · Find & match · Split. **OK** (Enter) confirms the chosen suggestion; amounts must be
 * equal to the cent (the server refuses otherwise, 422 with the difference).
 *
 * Find & match and Split open in windows (F-05-T13). Keyboard only: J / K next / previous line,
 * Enter OK, 1–4 the tabs, F Find & match, S Split,
 * Ctrl+Z undo the last match (within the snackbar's 10 s), Esc closes a window. Each match shows
 * an Undo snackbar; Undo unreconciles the match with the reason "Undone" (audited, F-05-T09).
 *
 * Reconciliation is optional (gap-27): the notice says it never blocks anything, and "Mark account
 * as not reconciled" turns it off — the screen is then hidden for the account (F-05-T03).
 */
import {
  Badge,
  Button,
  EmptyState,
  ErrorState,
  Spinner,
  Tabs,
  ToastProvider,
  UNDO_DURATION_MS,
  cn,
  formatDate,
  formatMoney,
  useToast,
  type AppLocale,
  type BadgeTone,
} from "@numo9/ui";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { LineLoanSuggestion } from "@/finance/postings/LoanSuggestionCard";
import { useFormatMessage } from "@/i18n";

import { bankingApi, type BankAccount } from "../api";
import {
  reconcileApi,
  type CreateInput,
  type LineCounts,
  type Match,
  type ReconcileLine,
  type ReconcileRefusal,
  type ReconcileSettings,
  type Remainder,
  type Suggestion,
  type Targets,
} from "./api";
import { CreatePanel } from "./CreatePanel";
import { FindMatchDialog } from "./FindMatchDialog";
import { rc, sp } from "./messages";
import { refusalMessage } from "./refusal";
import { SplitDialog } from "./SplitDialog";

const TIME_ZONE = "America/Toronto";
export const TABS = ["match", "create", "find", "split"] as const;
export type ReconcileTab = (typeof TABS)[number];

/** One option of the Match tab: a suggestion, or posting the coding a rule left on the line. */
export interface Choice {
  key: string;
  suggestion?: Suggestion;
  coded?: boolean;
}

export function choicesOf(line: ReconcileLine, suggestions: readonly Suggestion[]): Choice[] {
  const list: Choice[] = suggestions.map((suggestion, index) => ({
    key: `${suggestion.kind}:${suggestion.ledger_line?.ref ?? suggestion.invoice?.id ?? index}`,
    suggestion,
  }));
  if (line.status === "coded") list.push({ key: "coded", coded: true });
  return list;
}

export function scoreTone(score: number): BadgeTone {
  if (score >= 80) return "success";
  if (score >= 50) return "info";
  return "neutral";
}

/** Keys typed in a field, or on a control that handles them itself, aren't shortcuts. */
function typing(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  if (target.isContentEditable) return true;
  return Boolean(target.closest("input, textarea, select, [role='combobox']"));
}

export function ReconcileScreen({ org, account }: { org: string; account: string }) {
  const fm = useFormatMessage();
  return (
    <ToastProvider labels={{ region: fm(rc.toastRegion, { hotkey: "F8" }), close: fm(rc.close) }}>
      <ReconcileWorkspace org={org} account={account} />
    </ToastProvider>
  );
}

type Loaded =
  | { state: "loading" }
  | { state: "failed" }
  | {
      state: "ready";
      bank: BankAccount;
      settings: ReconcileSettings;
      lines: ReconcileLine[];
      counts: LineCounts;
    };

function ReconcileWorkspace({ org, account }: { org: string; account: string }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const router = useRouter();
  const { toast } = useToast();
  const [loaded, setLoaded] = useState<Loaded>({ state: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [index, setIndex] = useState(0);
  const [tab, setTab] = useState<ReconcileTab>("match");
  const [suggestions, setSuggestions] = useState<Record<string, Suggestion[] | "failed">>({});
  const [chosen, setChosen] = useState(0);
  const [busy, setBusy] = useState(false);
  const [refusal, setRefusal] = useState<string | null>(null);
  const [findOpen, setFindOpen] = useState(false);
  const [splitOpen, setSplitOpen] = useState(false);
  const last = useRef<{ match: Match; at: number } | null>(null);

  const load = useCallback(
    async (focusLine?: string) => {
      const [bank, settings, lines] = await Promise.all([
        bankingApi.account(org, account),
        reconcileApi.settings(org, account),
        reconcileApi.lines(org, account, { state: "unreconciled", limit: 500 }),
      ]);
      if (bank.status !== 200 || settings.status !== 200 || lines.status !== 200) {
        setLoaded({ state: "failed" });
        return;
      }
      const results = lines.body.results ?? [];
      setLoaded({
        state: "ready",
        bank: bank.body,
        settings: settings.body,
        lines: results,
        counts: lines.body.counts,
      });
      if (focusLine) {
        const at = results.findIndex((line) => line.id === focusLine);
        if (at >= 0) setIndex(at);
      }
    },
    [org, account],
  );

  useEffect(() => {
    setLoaded({ state: "loading" });
    void load();
  }, [load, attempt]);

  const ready = loaded.state === "ready" ? loaded : null;
  const lines = useMemo(() => ready?.lines ?? [], [ready]);
  const focusIndex = Math.min(index, Math.max(lines.length - 1, 0));
  const line: ReconcileLine | undefined = lines[focusIndex];
  const currency = ready?.bank.currency ?? "CAD";
  const money = useCallback(
    (value: string) => formatMoney(value, { locale, currency }),
    [locale, currency],
  );

  // Suggestions of the focused line, fetched once per line.
  const lineId = line?.id;
  const lineSuggestions = lineId ? suggestions[lineId] : undefined;
  useEffect(() => {
    if (!lineId || lineSuggestions !== undefined || !ready?.settings.enabled) return undefined;
    let cancelled = false;
    void reconcileApi.suggestions(org, account, lineId).then((result) => {
      if (cancelled) return;
      setSuggestions((all) => ({
        ...all,
        [lineId]: result.status === 200 ? (result.body.suggestions ?? []) : "failed",
      }));
    });
    return () => {
      cancelled = true;
    };
  }, [org, account, lineId, lineSuggestions, ready?.settings.enabled]);

  useEffect(() => {
    setChosen(0);
    setRefusal(null);
  }, [lineId]);

  const choices = useMemo(
    () => (line && Array.isArray(lineSuggestions) ? choicesOf(line, lineSuggestions) : []),
    [line, lineSuggestions],
  );
  const choice = choices[Math.min(chosen, choices.length - 1)];

  const undo = useCallback(
    async (match: Match) => {
      last.current = null;
      const result = await reconcileApi.unreconcile(org, account, {
        match: match.id,
        reason: fm(rc.undoneReason),
      });
      if (result.status === 200) {
        toast({ title: fm(rc.undone) });
        await load(match.statement_lines[0]?.id);
      } else {
        toast({
          title: fm(rc.undoFailed, {
            detail: refusalMessage(result.body, fm, { locale, currency }),
          }),
          tone: "danger",
        });
      }
    },
    [org, account, fm, toast, load, locale, currency],
  );

  /** A match was made: the lines leave the list, the progress moves, the snackbar offers Undo. */
  const reconciled = useCallback(
    (match: Match, title: string) => {
      const done = new Set(match.statement_lines.map((l) => l.id));
      setLoaded((current) => {
        if (current.state !== "ready") return current;
        const left = current.lines.filter((l) => !done.has(l.id));
        const moved = current.lines.length - left.length;
        return {
          ...current,
          lines: left,
          counts: {
            ...current.counts,
            reconciled: current.counts.reconciled + moved,
            unreconciled: Math.max(current.counts.unreconciled - moved, 0),
          },
        };
      });
      setTab("match");
      last.current = { match, at: Date.now() };
      toast({
        title,
        tone: "success",
        duration: UNDO_DURATION_MS,
        undo: { label: fm(rc.undo), altText: fm(rc.undoAlt), onUndo: () => void undo(match) },
      });
    },
    [fm, toast, undo],
  );

  const run = useCallback(
    async (
      action: () => Promise<{ status: number; body: ReconcileRefusal & { match?: Match } }>,
      title: (made: Match) => string,
    ) => {
      if (busy) return false;
      setBusy(true);
      setRefusal(null);
      try {
        const result = await action();
        if (result.status === 201) {
          const made = (result.body.match ?? result.body) as Match;
          reconciled(made, title(made));
          return true;
        }
        setRefusal(refusalMessage(result.body, fm, { locale, currency }));
        return false;
      } finally {
        setBusy(false);
      }
    },
    [busy, reconciled, fm, locale, currency],
  );

  // FN-03-T15: a statement line confirmed as a loan payment is matched to the loan's journal.
  const loanConfirmed = useCallback(
    (lineId: string, title: string) => {
      setLoaded((current) => {
        if (current.state !== "ready") return current;
        const left = current.lines.filter((l) => l.id !== lineId);
        const moved = current.lines.length - left.length;
        return {
          ...current,
          lines: left,
          counts: {
            ...current.counts,
            reconciled: current.counts.reconciled + moved,
            unreconciled: Math.max(current.counts.unreconciled - moved, 0),
          },
        };
      });
      toast({ title, tone: "success" });
    },
    [toast],
  );

  const matchTargets = useCallback(
    (targets: Targets, title: string) =>
      run(
        () => reconcileApi.match(org, account, { statement_lines: [line?.id ?? ""], ...targets }),
        () => title,
      ),
    [run, org, account, line?.id],
  );

  const confirm = useCallback(() => {
    if (!line || !choice || busy) return;
    if (choice.coded) {
      void run(
        () => reconcileApi.createFromLine(org, account, { statement_line: line.id }),
        () => fm(rc.created),
      );
      return;
    }
    const s = choice.suggestion;
    if (s?.ledger_line) {
      void matchTargets(
        { ledger_lines: [s.ledger_line.ref] },
        fm(rc.matched, { target: s.ledger_line.journal.number }),
      );
    } else if (s?.invoice) {
      void matchTargets(
        { invoices: [{ invoice: s.invoice.id, amount: s.invoice.open_balance }] },
        fm(rc.matched, { target: s.invoice.number }),
      );
    }
  }, [line, choice, busy, run, org, account, fm, matchTargets]);

  const split = useCallback(
    (body: Targets & { remainder: Remainder }) =>
      run(
        () => reconcileApi.split(org, account, { statement_line: line?.id ?? "", ...body }),
        () => fm(sp.done),
      ),
    [run, org, account, line?.id, fm],
  );

  const create = useCallback(
    (body: CreateInput) =>
      void run(
        () => reconcileApi.createFromLine(org, account, body),
        () => fm(rc.created),
      ),
    [run, org, account, fm],
  );

  const turnOff = async () => {
    const result = await reconcileApi.updateSettings(org, account, { enabled: false });
    if (result.status === 200) router.push(`/o/${org}/banking/${account}`);
    else setRefusal(refusalMessage(result.body, fm, { locale, currency }));
  };

  const openFind = useCallback(() => {
    setTab("find");
    setRefusal(null);
    setFindOpen(true);
  }, []);
  const openSplit = useCallback(() => {
    setTab("split");
    setRefusal(null);
    setSplitOpen(true);
  }, []);

  // The keyboard map (wireframe 61).
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.defaultPrevented || loaded.state !== "ready") return;
      if (document.querySelector("[role='dialog']")) return; // a window has the keyboard
      const key = event.key.toLowerCase();
      if ((event.ctrlKey || event.metaKey) && key === "z" && !event.shiftKey) {
        const recent = last.current;
        if (recent && Date.now() - recent.at <= UNDO_DURATION_MS && !typing(event.target)) {
          event.preventDefault();
          void undo(recent.match);
        }
        return;
      }
      if (event.ctrlKey || event.metaKey || event.altKey || typing(event.target)) return;
      const count = lines.length;
      if (key === "j") {
        event.preventDefault();
        setIndex((i) => Math.min(Math.min(i, count - 1) + 1, count - 1));
      } else if (key === "k") {
        event.preventDefault();
        setIndex((i) => Math.max(Math.min(i, count - 1) - 1, 0));
      } else if (key === "enter") {
        const target = event.target as HTMLElement | null;
        // A focused button or link does its own thing with Enter.
        if (target?.closest("button:not([role='radio']), a")) return;
        if (tab !== "match") return;
        event.preventDefault();
        confirm();
      } else if (key >= "1" && key <= "4") {
        event.preventDefault();
        setTab(TABS[Number(key) - 1]!);
      } else if (key === "f") {
        event.preventDefault();
        openFind();
      } else if (key === "s") {
        event.preventDefault();
        openSplit();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [loaded.state, lines.length, tab, confirm, undo, openFind, openSplit]);

  if (loaded.state === "failed") {
    return (
      <ErrorState
        title={fm(rc.loadFailed)}
        body={fm(rc.loadFailedBody)}
        retryLabel={fm(rc.retry)}
        onRetry={() => setAttempt((n) => n + 1)}
        headingLevel={2}
      />
    );
  }
  if (!ready) {
    return (
      <p className="flex items-center gap-2 text-sm text-fg-muted" role="status">
        <Spinner /> {fm(rc.loading)}
      </p>
    );
  }

  const back = (
    <nav aria-label={fm(rc.back)} className="text-sm">
      <Link href={`/o/${org}/banking/${account}`} className="underline">
        {fm(rc.back)}
      </Link>
    </nav>
  );

  if (!ready.settings.enabled) {
    return (
      <div className="flex flex-col gap-6" data-reconcile-disabled="">
        {back}
        <EmptyState
          title={fm(rc.disabledTitle)}
          body={fm(rc.disabledBody)}
          headingLevel={2}
          actions={[
            <Link
              key="account"
              href={`/o/${org}/banking/${account}`}
              className="n9-press rounded-[0.8125rem] border border-border px-4 py-2 text-sm font-semibold text-fg bg-surface hover:border-tone-line hover:bg-surface-muted"
            >
              {fm(rc.back)}
            </Link>,
          ]}
        />
      </div>
    );
  }

  const { counts } = ready;
  const percent = counts.total ? Math.round((counts.reconciled / counts.total) * 100) : 0;

  return (
    <div className="flex flex-col gap-5" data-reconcile="">
      {back}
      <header className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="page-title">{fm(rc.title, { name: ready.bank.display_name })}</h1>
        <Link
          href={`/o/${org}/banking/${account}/reconcile/report`}
          className="n9-press rounded-[0.8125rem] border border-border px-4 py-2 text-sm font-semibold text-fg bg-surface hover:border-tone-line hover:bg-surface-muted"
        >
          {fm(rc.report)}
        </Link>
      </header>
      <section
        aria-label={fm(rc.optionalRegion)}
        className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-border bg-surface-muted px-4 py-3 text-sm"
        data-reconcile-optional=""
      >
        <p>{fm(rc.optional)}</p>
        <Button variant="secondary" size="sm" onClick={() => void turnOff()}>
          {fm(rc.markNotReconciled)}
        </Button>
      </section>
      <div className="flex flex-col gap-1">
        <div
          role="progressbar"
          aria-label={fm(rc.progressLabel)}
          aria-valuemin={0}
          aria-valuemax={counts.total}
          aria-valuenow={counts.reconciled}
          aria-valuetext={fm(rc.progress, { done: counts.reconciled, total: counts.total })}
          className="h-2 w-full overflow-hidden rounded-full bg-surface-muted"
        >
          <div className="h-full bg-tone-deep" style={{ width: `${percent}%` }} />
        </div>
        <p className="text-sm font-medium tabular-nums" data-reconcile-progress="">
          {fm(rc.progress, { done: counts.reconciled, total: counts.total })}
        </p>
        <p className="text-xs text-fg-muted">{fm(rc.keyboardHelp)}</p>
      </div>
      {line === undefined ? (
        <EmptyState
          title={fm(rc.doneTitle)}
          body={fm(rc.doneBody)}
          headingLevel={2}
          actions={[
            <Link
              key="report"
              href={`/o/${org}/banking/${account}/reconcile/report`}
              className="n9-press rounded-[0.8125rem] border border-border px-4 py-2 text-sm font-semibold text-fg bg-surface hover:border-tone-line hover:bg-surface-muted"
            >
              {fm(rc.report)}
            </Link>,
          ]}
        />
      ) : (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
          <ul
            role="listbox"
            aria-label={fm(rc.lines)}
            aria-activedescendant={`reconcile-line-${line.id}`}
            tabIndex={0}
            className="flex max-h-[640px] flex-col gap-2 overflow-y-auto"
            data-reconcile-lines=""
          >
            {lines.map((item, i) => {
              const focused = i === focusIndex;
              const date = formatDate(item.date, { locale, timeZone: TIME_ZONE });
              return (
                <li
                  key={item.id}
                  id={`reconcile-line-${item.id}`}
                  role="option"
                  aria-selected={focused}
                  aria-label={fm(rc.lineLabel, {
                    date,
                    description: item.description,
                    amount: money(item.amount),
                  })}
                  onClick={() => setIndex(i)}
                  className={cn(
                    "flex cursor-pointer items-start justify-between gap-3 rounded-md border px-4 py-3 transition-colors",
                    focused ? "border-tone-line bg-tone-tint" : "border-border bg-surface",
                  )}
                  data-line={item.id}
                >
                  <div className="flex min-w-0 flex-col">
                    <span className="text-xs text-fg-muted">{date}</span>
                    <span className="truncate font-semibold">{item.description}</span>
                    {item.reference ? (
                      <span className="text-xs text-fg-muted">
                        {fm(rc.reference, { reference: item.reference })}
                      </span>
                    ) : null}
                  </div>
                  <span
                    className={cn(
                      "font-semibold tabular-nums",
                      item.amount.startsWith("-") ? "text-fg-danger" : undefined,
                    )}
                  >
                    {money(item.amount)}
                  </span>
                </li>
              );
            })}
          </ul>
          <section
            className="rounded-md border border-border bg-surface p-4"
            data-reconcile-pane=""
          >
            <Tabs
              label={fm(rc.tabs)}
              value={tab}
              onValueChange={(value) => setTab(value as ReconcileTab)}
              items={[
                {
                  value: "match",
                  label: fm(rc.tabMatch),
                  content: (
                    <div className="flex flex-col gap-3">
                      <LineLoanSuggestion
                        key={line.id}
                        org={org}
                        statementLine={line.id}
                        onConfirmed={(_done, message) => loanConfirmed(line.id, message)}
                      />
                      <MatchPanel
                        choices={choices}
                        chosen={Math.min(chosen, Math.max(choices.length - 1, 0))}
                        onChoose={setChosen}
                        loading={lineSuggestions === undefined}
                        money={money}
                        locale={locale}
                        busy={busy}
                        onConfirm={confirm}
                      />
                    </div>
                  ),
                },
                {
                  value: "create",
                  label: fm(rc.tabCreate),
                  content: (
                    <CreatePanel
                      key={line.id}
                      org={org}
                      account={account}
                      line={line}
                      busy={busy}
                      onCreate={create}
                    />
                  ),
                },
                {
                  value: "find",
                  label: fm(rc.tabFind),
                  content: (
                    <div className="flex flex-col items-start gap-3">
                      <p className="text-sm text-fg-muted">{fm(rc.findIntro)}</p>
                      <Button variant="secondary" onClick={openFind}>
                        {fm(rc.openFind)}
                      </Button>
                    </div>
                  ),
                },
                {
                  value: "split",
                  label: fm(rc.tabSplit),
                  content: (
                    <div className="flex flex-col items-start gap-3">
                      <p className="text-sm text-fg-muted">{fm(rc.splitIntro)}</p>
                      <Button variant="secondary" onClick={openSplit}>
                        {fm(rc.openSplit)}
                      </Button>
                    </div>
                  ),
                },
              ]}
            />
            {refusal && !findOpen && !splitOpen ? (
              <p role="alert" className="mt-4 text-sm text-fg-danger" data-reconcile-refusal="">
                {refusal}
              </p>
            ) : null}
          </section>
          <FindMatchDialog
            org={org}
            account={account}
            line={line}
            currency={currency}
            window={ready.settings.date_window}
            open={findOpen}
            onOpenChange={(open) => {
              setFindOpen(open);
              if (!open) setRefusal(null);
            }}
            onMatch={matchTargets}
            busy={busy}
            refusal={findOpen ? refusal : null}
          />
          <SplitDialog
            org={org}
            account={account}
            line={line}
            currency={currency}
            window={ready.settings.date_window}
            open={splitOpen}
            onOpenChange={(open) => {
              setSplitOpen(open);
              if (!open) setRefusal(null);
            }}
            onSplit={split}
            busy={busy}
            refusal={splitOpen ? refusal : null}
          />
        </div>
      )}
    </div>
  );
}

function MatchPanel({
  choices,
  chosen,
  onChoose,
  loading,
  money,
  locale,
  busy,
  onConfirm,
}: {
  choices: Choice[];
  chosen: number;
  onChoose: (index: number) => void;
  loading: boolean;
  money: (value: string) => string;
  locale: AppLocale;
  busy: boolean;
  onConfirm: () => void;
}) {
  const fm = useFormatMessage();
  if (loading) {
    return (
      <p className="flex items-center gap-2 text-sm text-fg-muted" role="status">
        <Spinner /> {fm(rc.loadingSuggestions)}
      </p>
    );
  }
  if (choices.length === 0) {
    return (
      <p data-no-suggestions="" className="n9-none">
        {fm(rc.noSuggestions)}
      </p>
    );
  }
  return (
    <div className="flex flex-col gap-3">
      <div role="radiogroup" aria-label={fm(rc.suggestions)} className="flex flex-col gap-2">
        {choices.map((item, i) => (
          <button
            key={item.key}
            type="button"
            role="radio"
            aria-checked={i === chosen}
            onClick={() => onChoose(i)}
            className={cn(
              "flex items-start justify-between gap-3 rounded-md border px-4 py-3 text-start",
              i === chosen ? "border-tone-line bg-tone-tint" : "border-border hover:bg-tone-wash",
            )}
            data-suggestion={item.key}
          >
            <ChoiceText choice={item} money={money} locale={locale} />
            <span className="flex shrink-0 flex-wrap gap-1">
              {item.coded ? <Badge tone="accent">{fm(rc.chipRule)}</Badge> : null}
              {item.suggestion ? (
                <Badge tone={scoreTone(item.suggestion.score)} data-score="">
                  {fm(rc.score, { score: item.suggestion.score })}
                </Badge>
              ) : null}
              {item.suggestion?.reasons.transfer ? (
                <Badge tone="info">{fm(rc.chipTransfer)}</Badge>
              ) : null}
            </span>
          </button>
        ))}
      </div>
      <div>
        <Button onClick={onConfirm} loading={busy} data-reconcile-ok="">
          {fm(rc.ok)}
        </Button>
      </div>
    </div>
  );
}

function ChoiceText({
  choice,
  money,
  locale,
}: {
  choice: Choice;
  money: (value: string) => string;
  locale: AppLocale;
}) {
  const fm = useFormatMessage();
  if (choice.coded) {
    return (
      <span className="flex flex-col">
        <span className="font-semibold">{fm(rc.codedOption)}</span>
        <span className="text-xs text-fg-muted">{fm(rc.codedOptionHelp)}</span>
      </span>
    );
  }
  const s = choice.suggestion!;
  const title = s.ledger_line
    ? fm(rc.suggestionLedger, {
        journal: s.ledger_line.journal.number,
        description: [s.ledger_line.contact, s.ledger_line.description].filter(Boolean).join(" · "),
      })
    : fm(rc.suggestionInvoice, {
        number: s.invoice?.number ?? "",
        contact: s.invoice?.contact ?? "",
      });
  return (
    <span className="flex flex-col">
      <span className="font-semibold">{title}</span>
      <span className="text-xs text-fg-muted">
        {fm(rc.suggestionMeta, {
          date: formatDate(s.date, { locale, timeZone: TIME_ZONE }),
          amount: money(s.amount),
        })}
      </span>
    </span>
  );
}
