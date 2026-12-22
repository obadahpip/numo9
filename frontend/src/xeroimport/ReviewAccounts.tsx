"use client";

/**
 * Review mappings — Accounts tab (T-01-T27, wireframe 703). One row per Xero account with the
 * suggestion chips of its decision — retype, renumber, pair with its asset, split (820), GIFI with
 * its confidence — each chip described by its reason (shown on focus or hover, read by screen
 * readers). Accept / Change / Skip per row; "Accept all GIFI suggestions" and "Accept all safe
 * account mappings" per group (retypes, renumbers and the 820 split are left for one-by-one
 * review, phase plan §3.1-5).
 *
 * Keyboard: ↑ / ↓ move between rows, Enter accepts, E changes (code and sub-type), S skips,
 * `/` searches, Shift+A accepts the group.
 */
import { Badge, Button, Input, Spinner } from "@numo9/ui";
import { useCallback, useEffect, useId, useRef, useState, type KeyboardEvent } from "react";

import { useFormatMessage } from "@/i18n";

import { xeroImportApi, type Decision, type DecisionChange, type DecisionState } from "./api";
import { xm } from "./messages";

interface Proposal {
  kind: "retype" | "renumber" | "pair";
  from: unknown;
  to: unknown;
  reason: string;
}

const STATE_LABELS = {
  pending: xm.statePending,
  accepted: xm.stateAccepted,
  changed: xm.stateChanged,
  skipped: xm.stateSkipped,
} as const;

export interface ReviewAccountsProps {
  org: string;
  batchId: string;
  onChanged?: () => void;
}

export function ReviewAccounts({ org, batchId, onChanged }: ReviewAccountsProps) {
  const fm = useFormatMessage();
  const ids = useId();
  const search = useRef<HTMLInputElement>(null);
  const body = useRef<HTMLTableSectionElement>(null);
  const [accounts, setAccounts] = useState<Decision[] | null>(null);
  const [gifi, setGifi] = useState<Record<string, Decision>>({});
  const [query, setQuery] = useState("");
  const [editing, setEditing] = useState<string | null>(null);
  const [draft, setDraft] = useState({ code: "", subtype: "" });
  const [notice, setNotice] = useState("");

  const load = useCallback(async () => {
    const [list, codes] = await Promise.all([
      xeroImportApi.decisions(org, batchId, { kind: "account", q: query, limit: 200 }),
      xeroImportApi.decisions(org, batchId, { kind: "gifi", limit: 200 }),
    ]).catch(() => [null, null]);
    if (list?.status === 200) setAccounts(list.body.results);
    if (codes?.status === 200) {
      setGifi(Object.fromEntries(codes.body.results.map((d) => [d.source_key, d])));
    }
  }, [org, batchId, query]);

  useEffect(() => {
    void load();
  }, [load]);

  const send = async (change: DecisionChange) => {
    const answer = await xeroImportApi.decide(org, batchId, change).catch(() => null);
    if (answer?.status !== 200) {
      setNotice(fm(xm.loadFailedBody));
      return;
    }
    const left = answer.body.left.length;
    setNotice(
      left
        ? fm(xm.bulkLeft, { done: answer.body.updated, left })
        : fm(xm.bulkDone, { done: answer.body.updated }),
    );
    await load();
    onChanged?.();
  };

  const decide = (decision: Decision, action: DecisionState) => {
    if (action === "changed") {
      setEditing(decision.id);
      setDraft({
        code: String(decision.suggestion.code ?? ""),
        subtype: String(decision.suggestion.subtype ?? ""),
      });
      return;
    }
    void send({ action: action as "accepted" | "skipped", ids: [decision.id] });
  };

  const onRowKey = (event: KeyboardEvent<HTMLTableRowElement>, decision: Decision) => {
    const rows = Array.from(
      body.current?.querySelectorAll<HTMLTableRowElement>("tr[data-row]") ?? [],
    );
    const index = rows.indexOf(event.currentTarget);
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      rows[index + (event.key === "ArrowDown" ? 1 : -1)]?.focus();
    } else if (event.key === "Enter") {
      event.preventDefault();
      decide(decision, "accepted");
    } else if (event.key.toLowerCase() === "e") {
      event.preventDefault();
      decide(decision, "changed");
    } else if (event.key.toLowerCase() === "s") {
      event.preventDefault();
      decide(decision, "skipped");
    }
  };

  const onPanelKey = (event: KeyboardEvent<HTMLElement>) => {
    if (event.target instanceof HTMLInputElement) return;
    if (event.key === "/") {
      event.preventDefault();
      search.current?.focus();
    } else if (event.key === "A" && event.shiftKey) {
      event.preventDefault();
      void send({ action: "accepted", kind: "gifi", all_pending: true });
    }
  };

  if (!accounts) {
    return (
      <p role="status">
        <Spinner /> {fm(xm.loading)}
      </p>
    );
  }

  return (
    <section aria-labelledby={`${ids}-title`} className="grid gap-3" onKeyDown={onPanelKey}>
      <h2 id={`${ids}-title`} className="text-lg font-semibold">
        {fm(xm.tabAccounts)}
      </h2>
      <div className="flex flex-wrap items-center gap-3 rounded border border-border p-2">
        <Button onClick={() => void send({ action: "accepted", kind: "gifi", all_pending: true })}>
          {fm(xm.acceptGifi)}
        </Button>
        <Button
          variant="secondary"
          onClick={() => void send({ action: "accepted", kind: "account", all_pending: true })}
        >
          {fm(xm.acceptSafe)}
        </Button>
        <span className="text-sm text-muted">{fm(xm.oneByOne)}</span>
      </div>
      <div className="grid gap-1">
        <label htmlFor={`${ids}-search`}>{fm(xm.search)}</label>
        <Input
          id={`${ids}-search`}
          ref={search}
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
      </div>
      <p aria-live="polite">{notice}</p>
      <p className="text-sm text-muted">{fm(xm.keyboard)}</p>
      <div className="relative overflow-x-auto" data-table-scroll="">
        <table className="text-sm">
          <caption className="text-left">{fm(xm.accountsCaption)}</caption>
          <thead>
            <tr>
              <th scope="col">{fm(xm.colAccount)}</th>
              <th scope="col">{fm(xm.colSuggestions)}</th>
              <th scope="col">{fm(xm.colDecision)}</th>
            </tr>
          </thead>
          <tbody ref={body}>
            {accounts.map((decision) => {
              const suggestion = decision.suggestion;
              const proposals = (suggestion.proposals as Proposal[] | undefined) ?? [];
              const code = gifi[decision.source_key];
              return (
                <tr
                  key={decision.id}
                  data-row
                  tabIndex={0}
                  aria-label={fm(xm.accountRow, {
                    code: decision.source_key,
                    name: String(suggestion.name ?? fm(xm.split820)),
                  })}
                  onKeyDown={(event) => onRowKey(event, decision)}
                >
                  <th scope="row">
                    {decision.source_key} {String(suggestion.name ?? "")}
                  </th>
                  <td className="flex flex-wrap gap-1">
                    {proposals.map((p, index) => (
                      <Chip
                        key={`${p.kind}-${index}`}
                        id={`${ids}-${decision.id}-${index}`}
                        label={fm(
                          p.kind === "retype"
                            ? xm.chipRetype
                            : p.kind === "renumber"
                              ? xm.chipRenumber
                              : xm.chipPair,
                          { to: String(p.to) },
                        )}
                        reason={p.reason}
                      />
                    ))}
                    {suggestion.split ? (
                      <Chip
                        id={`${ids}-${decision.id}-split`}
                        label={fm(xm.chipSplit)}
                        reason={decision.reason}
                      />
                    ) : null}
                    {code ? (
                      <Chip
                        id={`${ids}-${decision.id}-gifi`}
                        label={fm(xm.chipGifi, {
                          code: String(code.suggestion.gifi),
                          confidence: Math.round(Number(code.suggestion.confidence) * 100),
                        })}
                        reason={code.reason}
                      />
                    ) : null}
                    {!proposals.length && !suggestion.split ? <span>{decision.reason}</span> : null}
                  </td>
                  <td>
                    {editing === decision.id ? (
                      <div className="flex flex-wrap items-end gap-2">
                        <label className="grid">
                          {fm(xm.editCode)}
                          <Input
                            value={draft.code}
                            onChange={(event) => setDraft({ ...draft, code: event.target.value })}
                          />
                        </label>
                        <label className="grid">
                          {fm(xm.editSubtype)}
                          <Input
                            value={draft.subtype}
                            onChange={(event) =>
                              setDraft({ ...draft, subtype: event.target.value })
                            }
                          />
                        </label>
                        <Button
                          onClick={() => {
                            setEditing(null);
                            void send({ action: "changed", ids: [decision.id], final: draft });
                          }}
                        >
                          {fm(xm.save)}
                        </Button>
                      </div>
                    ) : decision.decision !== "pending" ? (
                      <Badge tone="success">{fm(STATE_LABELS[decision.decision])}</Badge>
                    ) : (
                      <div className="flex gap-1">
                        <Button size="sm" onClick={() => decide(decision, "accepted")}>
                          {fm(xm.accept)}
                        </Button>
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => decide(decision, "changed")}
                        >
                          {fm(xm.change)}
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => decide(decision, "skipped")}
                        >
                          {fm(xm.skip)}
                        </Button>
                      </div>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function Chip({ id, label, reason }: { id: string; label: string; reason: string }) {
  return (
    <span className="group relative">
      <button type="button" className="rounded-full border px-2" aria-describedby={id}>
        {label}
      </button>
      <span
        id={id}
        role="tooltip"
        className="invisible absolute z-10 w-64 rounded bg-surface-inverse p-2 text-fg-inverse shadow-elevation-2 group-hover:visible group-focus-within:visible"
      >
        {reason}
      </span>
    </span>
  );
}
