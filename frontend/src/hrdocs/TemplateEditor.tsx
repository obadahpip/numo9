"use client";

/**
 * HR letter template editor (M-05-T08, wireframe m05-480), `/o/:org/people/hr-documents`:
 *
 * - the organisation's templates (the five built-ins are seeded on first read) with their
 *   language and a "Built-in" chip;
 * - name, email subject and body (plain text with merge tags); version and save state in words;
 *   Save (Ctrl+S) PATCHes the template — a changed subject or body makes the next version;
 * - the **merge-field picker**: the registry by group with a filter; a field's button inserts its
 *   tag at the body's cursor (replacing the selection) and keeps the focus in the body;
 * - the **live preview**: 300 ms after typing stops, the draft is rendered by the server
 *   (`POST …/templates/preview` — Letter page, 0.75 in margins, branding, sample employee) and
 *   shown in a sandboxed frame; tag problems come back with it and block saving (red "Fix
 *   before saving", the tag named).
 */
import { Button } from "@numo9/ui";
import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";

import { withStyleNonce } from "@/csp/StyleNonce";
import { useFormatMessage } from "@/i18n";

import {
  errorText,
  hrdocsApi,
  insertAt,
  type FieldGroup,
  type LetterTemplate,
  type Preview,
  type TemplateDraft,
} from "./api";
import { tem } from "./messages";

export const PREVIEW_DELAY_MS = 300;

type SaveState = "saved" | "dirty" | "saving" | "error";

function draftOf(template: LetterTemplate): TemplateDraft {
  return { name: template.name, subject: template.subject, body: template.body };
}

export function TemplateEditor({ org }: { org: string }) {
  const fm = useFormatMessage();
  const [templates, setTemplates] = useState<LetterTemplate[]>([]);
  const [groups, setGroups] = useState<FieldGroup[]>([]);
  const [loadState, setLoadState] = useState<"loading" | "ready" | "error">("loading");
  const [attempt, setAttempt] = useState(0);
  const [selected, setSelected] = useState<string | null>(null);
  const [draft, setDraft] = useState<TemplateDraft>({ name: "", subject: "", body: "" });
  const [preview, setPreview] = useState<Preview | null>(null);
  const [saveState, setSaveState] = useState<SaveState>("saved");
  const [notice, setNotice] = useState("");
  const [filter, setFilter] = useState("");
  const bodyRef = useRef<HTMLTextAreaElement>(null);
  const caret = useRef<number | null>(null);
  const ids = { name: useId(), subject: useId(), body: useId(), hint: useId(), search: useId() };

  useEffect(() => {
    let live = true;
    void Promise.all([hrdocsApi.templates(org), hrdocsApi.fields(org)]).then(([list, registry]) => {
      if (!live) return;
      if (list.status !== 200 || registry.status !== 200) {
        setLoadState("error");
        return;
      }
      setTemplates(list.body.results);
      setGroups(registry.body.groups);
      const first = list.body.results[0];
      if (first) {
        setSelected(first.id);
        setDraft(draftOf(first));
      }
      setLoadState("ready");
    });
    return () => {
      live = false;
    };
  }, [org, attempt]);

  const current = templates.find((t) => t.id === selected) ?? null;

  // Live preview: debounced, the latest answer wins.
  useEffect(() => {
    if (!current) return;
    const timer = setTimeout(() => {
      void hrdocsApi.preview(org, { ...draft, language: current.language }).then((result) => {
        if (result.status === 200) setPreview(result.body);
      });
    }, PREVIEW_DELAY_MS);
    return () => clearTimeout(timer);
  }, [org, draft, current]);

  // Restore the caret after an insertion (the textarea re-renders with the new value).
  useEffect(() => {
    if (caret.current !== null && bodyRef.current) {
      bodyRef.current.focus();
      bodyRef.current.setSelectionRange(caret.current, caret.current);
      caret.current = null;
    }
  }, [draft.body]);

  const select = (template: LetterTemplate) => {
    setSelected(template.id);
    setDraft(draftOf(template));
    setPreview(null);
    setSaveState("saved");
    setNotice("");
  };

  const change = (field: keyof TemplateDraft) => (value: string) => {
    setDraft((d) => ({ ...d, [field]: value }));
    setSaveState("dirty");
  };

  const insert = (tag: string) => {
    const area = bodyRef.current;
    const start = area?.selectionStart ?? draft.body.length;
    const end = area?.selectionEnd ?? start;
    const next = insertAt(draft.body, tag, start, end);
    caret.current = next.caret;
    change("body")(next.text);
  };

  const problems = preview?.problems ?? [];
  const dirty =
    current !== null &&
    (draft.name !== current.name ||
      draft.subject !== current.subject ||
      draft.body !== current.body);

  const stateWord = !dirty ? "saved" : saveState === "saved" ? "dirty" : saveState;

  const save = useCallback(async () => {
    if (!current || !dirty || problems.length) return;
    setSaveState("saving");
    const result = await hrdocsApi.updateTemplate(org, current.id, draft);
    if (result.status === 200) {
      setTemplates((rows) => rows.map((r) => (r.id === current.id ? result.body : r)));
      setDraft(draftOf(result.body));
      setSaveState("saved");
      setNotice(fm(tem.saved, { version: result.body.version }));
    } else {
      setSaveState("error");
      setNotice(fm(tem.refused, { reason: errorText(result.body) }));
    }
  }, [current, dirty, problems.length, org, draft, fm]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s") {
        event.preventDefault();
        void save();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [save]);

  const shown = useMemo(() => {
    const q = filter.trim().toLowerCase();
    if (!q) return groups;
    return groups
      .map((g) => ({
        ...g,
        fields: g.fields.filter((f) => `${g.label} ${f.label} ${f.key}`.toLowerCase().includes(q)),
      }))
      .filter((g) => g.fields.length);
  }, [groups, filter]);

  if (loadState === "loading") return <p role="status">{fm(tem.loading)}</p>;
  if (loadState === "error")
    return (
      <div role="alert" className="grid gap-2">
        <p>{fm(tem.error)}</p>
        <Button onClick={() => setAttempt((n) => n + 1)}>{fm(tem.retry)}</Button>
      </div>
    );

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="page-title">{fm(tem.title)}</h1>
        {current ? (
          <span className="rounded-full border px-3 py-1 text-xs font-semibold" data-version="">
            {fm(tem.status, { version: current.version, state: stateWord })}
          </span>
        ) : null}
        <div className="ms-auto flex gap-2">
          <Button variant="secondary" disabled={!dirty} onClick={() => current && select(current)}>
            {fm(tem.discard)}
          </Button>
          <Button disabled={!dirty || problems.length > 0} onClick={() => void save()}>
            {fm(tem.save)}
          </Button>
        </div>
      </div>
      {notice ? (
        <p role="status" className="text-sm">
          {notice}
        </p>
      ) : null}
      <div className="grid gap-4 lg:grid-cols-[14rem_minmax(0,1fr)_14rem_minmax(0,1fr)]">
        <nav aria-label={fm(tem.templates)} className="grid content-start gap-1">
          <h2 className="text-sm font-semibold">{fm(tem.templates)}</h2>
          <ul className="grid gap-1">
            {templates.map((t) => (
              <li key={t.id}>
                <button
                  type="button"
                  aria-current={t.id === selected ? "true" : undefined}
                  onClick={() => select(t)}
                  className={`w-full rounded-md border px-3 py-2 text-start text-sm ${t.id === selected ? "border-transparent bg-tone-note font-semibold text-tone-ink" : "border-transparent hover:bg-tone-tint"}`}
                >
                  <span className="block">{t.name}</span>
                  <span className="block text-xs text-fg-muted">
                    {fm(tem.meta, {
                      language: t.language === "fr-ca" ? "fr" : "en",
                      builtin: t.is_builtin ? "yes" : "no",
                    })}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </nav>

        <section className="grid content-start gap-3" aria-label={current?.name ?? ""}>
          {current?.slot && !draft.body.trim() ? (
            <p
              role="note"
              data-slot=""
              className="rounded-md border border-border-warning p-3 text-sm text-fg-warning"
            >
              {fm(tem.slotNote)}
            </p>
          ) : null}
          <div className="grid gap-1">
            <label htmlFor={ids.name} className="text-sm font-medium">
              {fm(tem.name)}
            </label>
            <input
              id={ids.name}
              value={draft.name}
              onChange={(e) => change("name")(e.target.value)}
              className="min-h-11 rounded-md border border-border-strong bg-surface px-3 text-sm"
            />
          </div>
          <div className="grid gap-1">
            <label htmlFor={ids.subject} className="text-sm font-medium">
              {fm(tem.subject)}
            </label>
            <input
              id={ids.subject}
              value={draft.subject}
              onChange={(e) => change("subject")(e.target.value)}
              className="min-h-11 rounded-md border border-border-strong bg-surface px-3 text-sm"
            />
          </div>
          <div className="grid gap-1">
            <label htmlFor={ids.body} className="text-sm font-medium">
              {fm(tem.body)}
            </label>
            <textarea
              id={ids.body}
              ref={bodyRef}
              rows={20}
              value={draft.body}
              aria-describedby={ids.hint}
              aria-invalid={problems.length ? true : undefined}
              onChange={(e) => change("body")(e.target.value)}
              className="rounded-md border border-border-strong bg-surface p-3 font-mono text-sm"
            />
            <p id={ids.hint} className="text-xs text-fg-muted">
              {fm(tem.bodyHint, { example: "{{ worker.first_name }}" })}
            </p>
          </div>
          {problems.length ? (
            <div
              role="alert"
              className="rounded-md border border-border-danger p-3 text-sm text-fg-danger"
            >
              <p className="font-semibold">{fm(tem.fix)}</p>
              <ul className="list-disc ps-5">
                {problems.map((p, index) => (
                  <li key={`${p.tag}-${index}`}>{p.message}</li>
                ))}
              </ul>
            </div>
          ) : null}
        </section>

        <aside aria-labelledby={`${ids.search}-heading`} className="grid content-start gap-2">
          <h2 id={`${ids.search}-heading`} className="text-sm font-semibold">
            {fm(tem.fields)}
          </h2>
          <input
            id={ids.search}
            type="search"
            aria-label={fm(tem.search)}
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            className="min-h-11 rounded-md border border-border-strong bg-surface px-3 text-sm"
          />
          {shown.length === 0 ? <p className="n9-none">{fm(tem.noFields)}</p> : null}
          {shown.map((group) => (
            <div key={group.key} className="grid gap-1">
              <h3 className="text-xs font-semibold text-fg-muted">{group.label}</h3>
              <ul className="grid gap-0.5">
                {group.fields.map((f) => (
                  <li key={f.key}>
                    <button
                      type="button"
                      aria-label={fm(tem.insert, { field: `${group.label} — ${f.label}` })}
                      title={f.tag}
                      onClick={() => insert(f.tag)}
                      className="text-start text-sm text-fg-link underline-offset-2 hover:underline"
                    >
                      {fm(tem.fieldButton, { field: f.label, typed: f.typed ? "yes" : "no" })}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </aside>

        <section className="grid content-start gap-2" aria-labelledby={`${ids.hint}-preview`}>
          <h2 id={`${ids.hint}-preview`} className="text-sm font-semibold">
            {fm(tem.preview)}
          </h2>
          <iframe
            title={fm(tem.previewFrame)}
            sandbox=""
            srcDoc={withStyleNonce(preview?.html ?? "")}
            data-preview=""
            className="h-[42rem] w-full rounded-sm border bg-white"
          />
          <p className="text-xs text-fg-muted">{fm(tem.previewHint)}</p>
        </section>
      </div>
    </div>
  );
}
