"use client";

/**
 * Engagement template editor (K-06-T10, wireframe K-06.2), `/o/:org/reports/engagement-templates`:
 * the versions (Numo9's wording with its review status, the practice's drafts and published
 * versions, the one this organisation's packs use); the placeholder chips with this
 * organisation's values — Insert puts a chip at the caret —; the text with chips in place of the
 * stored `{{ name }}` syntax (an unknown placeholder is a red chip and a banner with its line);
 * Save draft, Preview (rendered for this organisation) and Publish. Numo9's and published
 * versions are read-only: "Edit as a practice version" copies one into the acting practice.
 */
import { Badge, Button, ErrorState, Input, Skeleton } from "@numo9/ui";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { segments, serialise } from "./chips";
import { templatesApi, type EngagementTemplate, type Placeholder, type Preview } from "./api";
import { tm } from "./messages";

function reason(body: unknown, fallback: string): string {
  if (body && typeof body === "object") {
    const record = body as Record<string, unknown>;
    if (typeof record.detail === "string") return record.detail;
    const first = Object.values(record).flat()[0];
    if (typeof first === "string") return first;
  }
  return fallback;
}

function chip(name: string, label: string | undefined): HTMLSpanElement {
  const span = document.createElement("span");
  span.contentEditable = "false";
  span.dataset.placeholder = name;
  span.dataset.known = label ? "true" : "false";
  span.className = label
    ? "mx-0.5 inline-flex rounded-full border border-border-info bg-surface-info-subtle px-2 text-xs font-semibold"
    : "mx-0.5 inline-flex rounded-full border border-border-danger bg-surface-danger-subtle px-2 text-xs font-semibold";
  span.textContent = label ?? name;
  return span;
}

export function TemplateEditor({ org }: { org: string }) {
  const fm = useFormatMessage();
  const [items, setItems] = useState<EngagementTemplate[] | null | "failed">(null);
  const [placeholders, setPlaceholders] = useState<Placeholder[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [name, setName] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const editor = useRef<HTMLDivElement>(null);

  const load = useCallback(
    async (choose?: string) => {
      const result = await templatesApi.list(org);
      if (result.status !== 200) {
        setItems("failed");
        return;
      }
      setItems(result.body.results);
      const pick =
        choose ??
        result.body.results.find((t) => t.in_use && t.language === "en-ca")?.id ??
        result.body.results[0]?.id ??
        null;
      setSelected(pick);
    },
    [org],
  );

  useEffect(() => {
    void load();
    void templatesApi.placeholders(org).then((result) => {
      if (result.status === 200) setPlaceholders(result.body.placeholders);
    });
  }, [org, load]);

  const current = items && items !== "failed" ? items.find((t) => t.id === selected) : undefined;
  const labels = useMemo(() => new Map(placeholders.map((p) => [p.name, p.label])), [placeholders]);
  const editable = current?.scope === "practice" && current.status === "draft";

  // Build the editor's lines (text and chips) when another version is opened.
  useEffect(() => {
    const root = editor.current;
    if (!root || !current) return;
    setText(current.body);
    setName(current.name);
    setPreview(null);
    root.replaceChildren(
      ...current.body.split("\n").map((line) => {
        const div = document.createElement("div");
        for (const part of segments(line)) {
          div.append(
            "text" in part
              ? document.createTextNode(part.text)
              : chip(part.placeholder, labels.get(part.placeholder)),
          );
        }
        if (!line) div.append(document.createElement("br"));
        return div;
      }),
    );
  }, [current, labels]);

  const unknown = useMemo(
    () =>
      text.split("\n").flatMap((line, index) =>
        segments(line)
          .filter((part) => "placeholder" in part && !labels.has(part.placeholder))
          .map((part) => ({
            name: (part as { placeholder: string }).placeholder,
            line: index + 1,
          })),
      ),
    [text, labels],
  );

  function insert(placeholder: Placeholder) {
    const root = editor.current;
    if (!root || !editable) return;
    const node = chip(placeholder.name, placeholder.label);
    const selection = window.getSelection();
    const range = selection && selection.rangeCount ? selection.getRangeAt(0) : null;
    if (range && root.contains(range.startContainer)) {
      range.deleteContents();
      range.insertNode(node);
      range.setStartAfter(node);
      range.collapse(true);
    } else {
      const last = root.lastElementChild ?? root.appendChild(document.createElement("div"));
      last.querySelector("br")?.remove();
      last.append(" ", node);
    }
    setText(serialise(root));
  }

  async function save() {
    if (!current) return;
    const result = await templatesApi.update(org, current.id, { name, body: text });
    setMessage(
      result.status === 200
        ? fm(tm.saved)
        : fm(tm.actionFailed, { reason: reason(result.body, fm(tm.unknownError)) }),
    );
    if (result.status === 200) await load(current.id);
  }

  async function publish() {
    if (!current) return;
    await save();
    const result = await templatesApi.publish(org, current.id);
    setMessage(
      result.status === 200
        ? fm(tm.published)
        : fm(tm.actionFailed, { reason: reason(result.body, fm(tm.unknownError)) }),
    );
    if (result.status === 200) await load(current.id);
  }

  async function copy() {
    if (!current) return;
    const result = await templatesApi.newDraft(org, current.id);
    if (result.status === 201) await load(result.body.id);
    else setMessage(fm(tm.actionFailed, { reason: reason(result.body, fm(tm.unknownError)) }));
  }

  async function showPreview() {
    if (!current) return;
    const result = await templatesApi.preview(org, current.id, editable ? text : undefined);
    if (result.status === 200) setPreview(result.body);
  }

  const statusLabel = (t: EngagementTemplate) =>
    fm(
      t.status === "draft"
        ? tm.statusDraft
        : t.status === "published"
          ? tm.statusPublished
          : tm.statusSuperseded,
    );

  if (items === "failed")
    return (
      <ErrorState title={fm(tm.failed)} retryLabel={fm(tm.retry)} onRetry={() => void load()} />
    );

  return (
    <div className="flex flex-col gap-6 p-6" data-template-editor="">
      <header className="flex flex-col gap-1">
        <Link className="text-sm underline" href={`/o/${org}/reports/packs`}>
          {fm(tm.back)}
        </Link>
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(tm.title)}</h1>
        <p className="max-w-3xl text-sm text-fg-muted">{fm(tm.intro)}</p>
        <p className="text-xs text-fg-muted">{fm(tm.frenchLater)}</p>
      </header>
      {message ? (
        <p role="status" className="text-sm">
          {message}
        </p>
      ) : null}
      {items === null ? (
        <Skeleton className="h-96" />
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-[16rem_1fr_18rem]">
          <section
            aria-labelledby="placeholders-title"
            className="flex flex-col gap-2 rounded-lg border border-border p-4"
          >
            <h2 id="placeholders-title" className="font-semibold">
              {fm(tm.placeholders)}
            </h2>
            {placeholders.map((p) => (
              <div
                key={p.name}
                className="flex flex-col gap-0.5 rounded-md border border-border p-2"
              >
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={!editable}
                  aria-label={fm(tm.insert, { label: p.label })}
                  onClick={() => insert(p)}
                >
                  {p.label}
                </Button>
                <span className="text-xs text-fg-muted">{p.value || fm(tm.noValue)}</span>
              </div>
            ))}
          </section>

          <section className="flex flex-col gap-3 rounded-lg border border-border p-4">
            {current ? (
              <>
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-lg font-semibold">{current.type_label}</h2>
                  {current.review_status ? (
                    <Badge tone="warning" data-review={current.review_status}>
                      {fm(current.review_status === "approved" ? tm.approved : tm.pending)}
                    </Badge>
                  ) : null}
                  {current.in_use ? <Badge tone="success">{fm(tm.inUse)}</Badge> : null}
                </div>
                {editable ? (
                  <label className="flex flex-col gap-1 text-sm">
                    {fm(tm.name)}
                    <Input value={name} maxLength={200} onChange={(e) => setName(e.target.value)} />
                  </label>
                ) : (
                  <p role="note" className="rounded-md bg-surface-muted px-3 py-2 text-sm">
                    {fm(tm.readOnly)}
                  </p>
                )}
                <span id="template-text" className="text-sm font-medium">
                  {fm(tm.text)}
                </span>
                <div
                  ref={editor}
                  role="textbox"
                  aria-multiline="true"
                  aria-labelledby="template-text"
                  aria-readonly={!editable}
                  contentEditable={editable}
                  suppressContentEditableWarning
                  data-template-text=""
                  onInput={() => editor.current && setText(serialise(editor.current))}
                  className="min-h-80 whitespace-pre-wrap rounded-md border border-border-strong p-3 text-sm leading-6"
                />
                {unknown.map((item) => (
                  <p
                    key={`${item.name}-${item.line}`}
                    role="alert"
                    className="rounded-md border-2 border-border-danger bg-surface-danger-subtle px-3 py-2 text-sm"
                  >
                    {fm(tm.unknownBanner, { name: item.name, line: item.line })}
                  </p>
                ))}
                <div className="flex flex-wrap gap-2">
                  {editable ? (
                    <>
                      <Button variant="secondary" onClick={() => void save()}>
                        {fm(tm.save)}
                      </Button>
                      <Button variant="secondary" onClick={() => void showPreview()}>
                        {fm(tm.preview)}
                      </Button>
                      <Button disabled={unknown.length > 0} onClick={() => void publish()}>
                        {fm(tm.publish)}
                      </Button>
                    </>
                  ) : (
                    <>
                      <Button variant="secondary" onClick={() => void showPreview()}>
                        {fm(tm.preview)}
                      </Button>
                      <Button onClick={() => void copy()}>{fm(tm.copy)}</Button>
                    </>
                  )}
                </div>
                {preview ? (
                  <section
                    aria-labelledby="preview-title"
                    className="rounded-md border border-border p-4"
                    data-preview=""
                  >
                    <h3 id="preview-title" className="mb-2 font-semibold">
                      {fm(tm.previewTitle)}
                    </h3>
                    {preview.blocks.map((block, index) =>
                      block.type === "heading" ? (
                        <h4 key={index} className="mt-3 font-semibold">
                          {block.text}
                        </h4>
                      ) : (
                        <p
                          key={index}
                          className={
                            block.type === "signature" ? "mt-4 whitespace-pre-line" : "mt-1"
                          }
                        >
                          {block.text}
                        </p>
                      ),
                    )}
                    {preview.missing.length ? (
                      <p className="mt-2 text-sm text-fg-muted">
                        {fm(tm.missing, {
                          names: preview.missing.map((n) => labels.get(n) ?? n).join(", "),
                        })}
                      </p>
                    ) : null}
                  </section>
                ) : null}
              </>
            ) : null}
          </section>

          <section
            aria-labelledby="versions-title"
            className="flex flex-col gap-2 rounded-lg border border-border p-4"
          >
            <h2 id="versions-title" className="font-semibold">
              {fm(tm.versions)}
            </h2>
            <ul className="flex flex-col gap-1">
              {items.map((t) => (
                <li key={t.id}>
                  <button
                    type="button"
                    aria-current={t.id === selected ? "true" : undefined}
                    onClick={() => setSelected(t.id)}
                    className={
                      t.id === selected
                        ? "w-full rounded-md border-2 border-border-accent px-3 py-2 text-start text-sm"
                        : "w-full rounded-md border border-border px-3 py-2 text-start text-sm"
                    }
                  >
                    <span className="block font-semibold">{t.type_label}</span>
                    <span className="block text-xs text-fg-muted">
                      {fm(tm.version, {
                        owner: t.practice?.name ?? "Numo9",
                        version: t.version,
                        status: statusLabel(t),
                      })}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
        </div>
      )}
    </div>
  );
}
