"use client";

/**
 * Console › Translations (X-01-T23): the translator workbench. Lists the messages of a catalogue
 * by status (missing / needs review / translated / approved) with their English source and French
 * text; the editor shows the English (lang en-CA), the French (lang fr-CA, browser spell-check),
 * the screenshot where the message appears (X-01-T24) and the glossary hints. Saving checks the
 * French on the server and writes it through the translation server's API (never the repository).
 * Keyboard: J / K move through the list, Ctrl+Enter saves.
 */
import { Badge, Button, Checkbox, EmptyState, ErrorState, Input, Select } from "@numo9/ui";
import { useCallback, useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import {
  listTranslations,
  saveTranslation,
  type Surface,
  type TranslationPage,
  type TranslationRow,
  type TranslationStatus,
} from "./api";
import { m } from "./messages";

const STATUS_LABEL = {
  missing: m.statusMissing,
  needs_review: m.statusNeedsReview,
  translated: m.statusTranslated,
  approved: m.statusApproved,
} as const;

const STATUS_TONE = {
  missing: "danger",
  needs_review: "warning",
  translated: "neutral",
  approved: "success",
} as const;

export function TranslationsScreen() {
  const fm = useFormatMessage();
  const headingId = useId();
  const [surface, setSurface] = useState<Surface>("frontend");
  const [status, setStatus] = useState<TranslationStatus | "">("missing");
  const [query, setQuery] = useState("");
  const [data, setData] = useState<TranslationPage | null>(null);
  const [rows, setRows] = useState<TranslationRow[]>([]);
  const [page, setPage] = useState(1);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [selected, setSelected] = useState(0);

  useEffect(() => {
    let cancelled = false;
    void listTranslations({ surface, status, q: query, page }).then((result) => {
      if (cancelled) return;
      if (result.status !== 200) {
        setFailed(true);
        return;
      }
      setFailed(false);
      setData(result.body);
      setRows((current) =>
        page === 1 ? result.body.results : [...current, ...result.body.results],
      );
      if (page === 1) setSelected(0);
    });
    return () => {
      cancelled = true;
    };
  }, [surface, status, query, page, attempt]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (target && ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) return;
      if (event.key === "j") setSelected((n) => Math.min(n + 1, Math.max(rows.length - 1, 0)));
      if (event.key === "k") setSelected((n) => Math.max(n - 1, 0));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [rows.length]);

  const filter = (next: TranslationStatus | "") => {
    setStatus(next);
    setPage(1);
  };

  const replace = useCallback((row: TranslationRow) => {
    setRows((current) => current.map((r) => (r.key === row.key ? row : r)));
  }, []);

  if (failed) {
    return (
      <ErrorState
        title={fm(m.loadFailed)}
        retryLabel={fm(m.retry)}
        onRetry={() => setAttempt((n) => n + 1)}
        headingLevel={2}
      />
    );
  }

  const counts = data?.counts;
  const filters: { value: TranslationStatus | ""; label: string }[] = [
    { value: "", label: fm(m.all) },
    { value: "missing", label: fm(m.missing, { count: counts?.missing ?? 0 }) },
    { value: "needs_review", label: fm(m.needsReview, { count: counts?.needs_review ?? 0 }) },
    { value: "translated", label: fm(m.translated, { count: counts?.translated ?? 0 }) },
    { value: "approved", label: fm(m.approved, { count: counts?.approved ?? 0 }) },
  ];
  const current = rows[selected] ?? null;

  return (
    <section aria-labelledby={headingId} className="grid gap-4">
      <header className="grid gap-1">
        <h2 id={headingId} className="text-xl font-semibold">
          {fm(m.title)}
        </h2>
        <p className="text-fg-muted">{fm(m.intro)}</p>
        <p className="text-sm text-fg-muted">{fm(m.shortcuts)}</p>
      </header>

      <div className="flex flex-wrap items-end gap-3">
        <label className="grid gap-1 text-sm">
          {fm(m.surface)}
          <Select
            aria-label={fm(m.surface)}
            value={surface}
            onValueChange={(value) => {
              setSurface(value as Surface);
              setPage(1);
            }}
            options={[
              { value: "frontend", label: fm(m.surfaceFrontend) },
              { value: "backend", label: fm(m.surfaceBackend) },
            ]}
          />
        </label>
        <label className="grid gap-1 text-sm">
          {fm(m.search)}
          <Input
            type="search"
            defaultValue={query}
            onKeyDown={(event) => {
              if (event.key === "Enter") {
                setQuery(event.currentTarget.value.trim());
                setPage(1);
              }
            }}
          />
        </label>
        <div role="group" aria-label={fm(m.statusFilter)} className="flex flex-wrap gap-1">
          {filters.map((item) => (
            <Button
              key={item.value || "all"}
              variant={item.value === status ? "primary" : "secondary"}
              aria-pressed={item.value === status}
              onClick={() => filter(item.value)}
            >
              {item.label}
            </Button>
          ))}
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="grid content-start gap-2">
          {rows.length === 0 && data ? (
            <EmptyState title={fm(m.empty)} headingLevel={3} />
          ) : (
            <div className="relative overflow-x-auto" data-table-scroll="">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-start text-fg-muted">
                    <th scope="col" className="p-2 text-start">
                      {fm(m.colKey)}
                    </th>
                    <th scope="col" className="p-2 text-start">
                      {fm(m.colEnglish)}
                    </th>
                    <th scope="col" className="p-2 text-start">
                      {fm(m.colFrench)}
                    </th>
                    <th scope="col" className="p-2 text-start">
                      {fm(m.colStatus)}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row, index) => (
                    <tr
                      key={row.key}
                      aria-current={index === selected ? "true" : undefined}
                      className={
                        index === selected ? "bg-surface-accent-subtle" : "hover:bg-surface-subtle"
                      }
                    >
                      <td className="p-2 font-mono text-xs break-all">
                        <button
                          type="button"
                          className="text-start underline-offset-2 hover:underline"
                          onClick={() => setSelected(index)}
                        >
                          {row.key}
                        </button>
                      </td>
                      <td className="p-2" lang="en-CA">
                        {row.source}
                      </td>
                      <td className="p-2" lang="fr-CA">
                        {row.target}
                      </td>
                      <td className="p-2">
                        <Badge tone={STATUS_TONE[row.status]}>{fm(STATUS_LABEL[row.status])}</Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {data ? (
            <div className="flex items-center gap-3 text-sm text-fg-muted">
              <span>{fm(m.shown, { shown: rows.length, count: data.count })}</span>
              {rows.length < data.count ? (
                <Button variant="secondary" onClick={() => setPage((n) => n + 1)}>
                  {fm(m.more)}
                </Button>
              ) : null}
            </div>
          ) : null}
        </div>

        {current ? (
          <Editor key={`${current.surface}:${current.key}`} row={current} onSaved={replace} />
        ) : (
          <p className="text-fg-muted">{fm(m.pick)}</p>
        )}
      </div>
    </section>
  );
}

function Editor({ row, onSaved }: { row: TranslationRow; onSaved: (row: TranslationRow) => void }) {
  const fm = useFormatMessage();
  const id = useId();
  const [text, setText] = useState(row.target);
  const [approved, setApproved] = useState(row.status === "approved");
  const [state, setState] = useState<"idle" | "saving" | "saved">("idle");
  const [error, setError] = useState<string | null>(null);

  const save = async () => {
    setState("saving");
    setError(null);
    const result = await saveTranslation(row, {
      fr: text,
      status: approved ? "approved" : "translated",
    });
    if (result.status === 200) {
      setState("saved");
      onSaved(result.body);
      return;
    }
    setState("idle");
    setError(result.body.detail ?? fm(m.saveFailed));
  };

  return (
    <section
      aria-labelledby={`${id}-heading`}
      className="grid content-start gap-3 rounded-lg border border-border p-4"
    >
      <h3 id={`${id}-heading`} className="font-semibold">
        {fm(m.editor)}
      </h3>
      <p className="font-mono text-xs break-all text-fg-muted">{row.key}</p>
      <div className="grid gap-1">
        <span className="text-sm font-medium">{fm(m.englishSource)}</span>
        <p lang="en-CA" className="rounded bg-surface-subtle p-2 text-sm whitespace-pre-wrap">
          {row.source}
        </p>
      </div>
      <label className="grid gap-1 text-sm font-medium" htmlFor={`${id}-fr`}>
        {fm(m.frenchText)}
      </label>
      <textarea
        id={`${id}-fr`}
        lang="fr-CA"
        spellCheck
        rows={4}
        value={text}
        onChange={(event) => {
          setText(event.target.value);
          setState("idle");
        }}
        onKeyDown={(event) => {
          if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
            event.preventDefault();
            void save();
          }
        }}
        className="rounded-md border border-border-strong p-2 text-sm"
      />
      <Checkbox
        label={fm(m.approve)}
        checked={approved}
        onCheckedChange={(value) => setApproved(value === true)}
      />
      {row.screenshot ? (
        <a
          href={row.screenshot}
          target="_blank"
          rel="noreferrer"
          className="text-sm text-fg-link underline"
        >
          {fm(m.screenshot)}
        </a>
      ) : (
        <p className="text-sm text-fg-muted">{fm(m.noScreenshot)}</p>
      )}
      {row.hints.length > 0 ? (
        <div className="grid gap-1">
          <h4 className="text-sm font-medium">{fm(m.hints)}</h4>
          <ul className="list-disc ps-5 text-sm" lang="fr-CA">
            {row.hints.map((hint) => (
              <li key={hint}>{hint}</li>
            ))}
          </ul>
        </div>
      ) : null}
      <div className="flex items-center gap-3">
        <Button onClick={() => void save()} disabled={state === "saving" || !text.trim()}>
          {state === "saving" ? fm(m.saving) : fm(m.save)}
        </Button>
      </div>
      <p role="status" className="text-sm">
        {state === "saved" ? fm(m.saved) : null}
      </p>
      {error ? (
        <p role="alert" className="text-sm font-medium text-fg-danger">
          {error}
        </p>
      ) : null}
    </section>
  );
}
