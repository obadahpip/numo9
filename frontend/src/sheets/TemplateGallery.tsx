"use client";

/**
 * Template gallery (L-03-T08, wireframe l03-240), `/o/:org/accounting/sheets/templates`: the
 * templates this organisation may use — built-in, its practices', its own — with scope chips and
 * counts, name search, cards with a thumbnail of the first tab, and a panel to create a sheet from
 * the chosen template for a period and book (`{{period_start}}`, `{{period_end}}`, `{{book}}`).
 */
import { Button, ErrorState, Input, RadioGroup, type FeatureDecision } from "@numo9/ui";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { GatedPanel, decisionFromError } from "@/catalogue/Gated";
import { useFormatMessage } from "@/i18n";

import { refusalMessage, sheetsApi, type TemplateSummary } from "./api";
import { presetRange, type LedgerBook } from "./ledger";
import { lm } from "./ledgerMessages";
import { sm } from "./messages";
import { tm } from "./templateMessages";

type Scope = "all" | TemplateSummary["scope"];
const SCOPES: Scope[] = ["all", "builtin", "practice", "organisation"];
const FIELD = "flex flex-col gap-1 text-sm font-medium";
const CONTROL = "min-h-9 rounded-sm border border-border bg-surface px-2";

function monthRange(month: string): { from: string; to: string } | null {
  const match = /^(\d{4})-(\d{2})$/.exec(month);
  if (!match) return null;
  const y = Number(match[1]);
  const m = Number(match[2]);
  return presetRange("this_month", new Date(y, m - 1, 15));
}

function Thumbnail({ rows }: { rows: string[][] }) {
  return (
    <div
      aria-hidden="true"
      className="grid grid-cols-4 overflow-hidden rounded-sm border border-border bg-surface-subtle text-[10px] leading-5 text-fg-muted"
    >
      {Array.from({ length: 4 }, (_, r) =>
        Array.from({ length: 4 }, (_, c) => (
          <span key={`${r}-${c}`} className="truncate border-r border-b border-border px-1">
            {rows[r]?.[c] ?? ""}
          </span>
        )),
      )}
    </div>
  );
}

export function TemplateGallery({ org, today }: { org: string; today?: Date }) {
  const fm = useFormatMessage();
  const router = useRouter();
  const [templates, setTemplates] = useState<TemplateSummary[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [gated, setGated] = useState<FeatureDecision | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [scope, setScope] = useState<Scope>("all");
  const [query, setQuery] = useState("");
  const [chosen, setChosen] = useState<TemplateSummary | null>(null);
  const initial = presetRange("last_month", today ?? new Date())!;
  const [from, setFrom] = useState(initial.from);
  const [to, setTo] = useState(initial.to);
  const [book, setBook] = useState<LedgerBook>("accounting");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    setFailed(false);
    void sheetsApi.templates(org).then((result) => {
      if (cancelled) return;
      const decision = result.status === 402 ? decisionFromError(result.body) : null;
      if (decision) setGated(decision);
      else if (result.status === 200) setTemplates(result.body.results);
      else setFailed(true);
    });
    return () => {
      cancelled = true;
    };
  }, [org, attempt]);

  const counts = useMemo(() => {
    const found: Record<Scope, number> = { all: 0, builtin: 0, practice: 0, organisation: 0 };
    for (const t of templates ?? []) {
      found.all += 1;
      found[t.scope] += 1;
    }
    return found;
  }, [templates]);

  if (gated) return <GatedPanel decision={gated} />;
  if (failed) {
    return (
      <ErrorState
        title={fm(tm.galleryFailed)}
        retryLabel={fm(sm.retry)}
        onRetry={() => setAttempt((n) => n + 1)}
      />
    );
  }
  if (!templates) return null;

  const wanted = query.trim().toLowerCase();
  const shown = templates.filter(
    (t) => (scope === "all" || t.scope === scope) && t.name.toLowerCase().includes(wanted),
  );
  const valid = /^\d{4}-\d{2}-\d{2}$/.test(from) && /^\d{4}-\d{2}-\d{2}$/.test(to) && from <= to;

  const create = async () => {
    if (!chosen || !valid) return;
    setBusy(true);
    setError("");
    const result = await sheetsApi.instantiate(org, chosen.version.id, {
      period_start: from,
      period_end: to,
      book,
      name: name.trim() || undefined,
    });
    setBusy(false);
    if (result.status !== 201) {
      setError(refusalMessage(result.body) ?? fm(tm.createFailed));
      return;
    }
    router.push(result.body.url);
  };

  return (
    <section className="flex flex-col gap-4" aria-labelledby="templates-title">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 id="templates-title" className="page-title">
          {fm(tm.galleryTitle)}
        </h1>
        <Link className="text-sm text-fg-link underline" href={`/o/${org}/accounting/sheets`}>
          {fm(sm.backToList)}
        </Link>
      </div>
      <div className="flex flex-wrap items-end gap-3" role="search">
        <label className={FIELD}>
          {fm(tm.search)}
          <Input type="search" value={query} onChange={(event) => setQuery(event.target.value)} />
        </label>
        <div role="group" aria-label={fm(tm.scopeGroup)} className="flex flex-wrap gap-2">
          {SCOPES.map((value) => (
            <button
              key={value}
              type="button"
              aria-pressed={scope === value}
              onClick={() => setScope(value)}
              className={`min-h-9 rounded-full border px-3 text-sm font-semibold ${
                scope === value
                  ? "border-tone-line bg-tone-note text-tone-ink"
                  : "border-border bg-surface"
              }`}
            >
              {fm(tm.scope, { scope: value, count: counts[value] })}
            </button>
          ))}
        </div>
      </div>
      <div className="flex flex-col gap-4 lg:flex-row">
        <ul className="grid flex-1 grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3" role="list">
          {shown.map((template) => (
            <li key={template.id}>
              <button
                type="button"
                aria-pressed={chosen?.id === template.id}
                onClick={() => {
                  setChosen(template);
                  setError("");
                }}
                className={`flex w-full flex-col gap-2 rounded-md border p-3 text-start transition-colors ${
                  chosen?.id === template.id
                    ? "border-tone-line bg-tone-tint"
                    : "border-border bg-surface hover:bg-tone-wash"
                }`}
                data-template={template.id}
              >
                <Thumbnail rows={template.preview} />
                <span className="font-bold">{template.name}</span>
                <span className="text-xs text-fg-muted">
                  {fm(tm.scopeOf, {
                    scope: template.scope,
                    owner: template.owner,
                    version: template.version.number,
                  })}
                </span>
                {template.description ? (
                  <span className="text-sm">{template.description}</span>
                ) : null}
              </button>
            </li>
          ))}
          {shown.length === 0 ? <li className="text-sm text-fg-muted">{fm(tm.none)}</li> : null}
        </ul>
        {chosen ? (
          <aside
            aria-labelledby="template-chosen"
            className="flex w-full flex-col gap-3 rounded-md border border-tone-line bg-tone-wash p-4 lg:w-80"
          >
            <h2 id="template-chosen" className="text-lg font-bold">
              {chosen.name}
            </h2>
            <p className="text-xs text-fg-muted">
              {fm(tm.versionOf, { version: chosen.version.number })}
            </p>
            <label className={FIELD}>
              {fm(tm.month)}
              <Input
                type="month"
                value={from.slice(0, 7) === to.slice(0, 7) ? from.slice(0, 7) : ""}
                onChange={(event) => {
                  const range = monthRange(event.target.value);
                  if (range) {
                    setFrom(range.from);
                    setTo(range.to);
                  }
                }}
              />
            </label>
            <div className="flex gap-2">
              <label className={FIELD}>
                {fm(lm.from)}
                <input
                  type="date"
                  className={CONTROL}
                  value={from}
                  onChange={(event) => setFrom(event.target.value)}
                />
              </label>
              <label className={FIELD}>
                {fm(lm.to)}
                <input
                  type="date"
                  className={CONTROL}
                  value={to}
                  onChange={(event) => setTo(event.target.value)}
                />
              </label>
            </div>
            <div>
              <p id="template-book" className="text-sm font-medium">
                {fm(lm.book)}
              </p>
              <RadioGroup
                aria-labelledby="template-book"
                value={book}
                onValueChange={(value) => setBook(value as LedgerBook)}
                options={(["accounting", "tax", "both"] as const).map((value) => ({
                  value,
                  label: fm(lm.bookOption, { book: value }),
                }))}
              />
            </div>
            <label className={FIELD}>
              {fm(tm.sheetName)}
              <Input
                value={name}
                maxLength={200}
                placeholder={fm(tm.defaultName, { template: chosen.name, end: to })}
                onChange={(event) => setName(event.target.value)}
              />
            </label>
            {!valid ? <p className="text-sm text-fg-danger">{fm(tm.badPeriod)}</p> : null}
            {error ? (
              <p role="alert" className="text-sm text-fg-danger">
                {error}
              </p>
            ) : null}
            <Button onClick={() => void create()} disabled={!valid || busy}>
              {fm(tm.create)}
            </Button>
          </aside>
        ) : null}
      </div>
    </section>
  );
}
