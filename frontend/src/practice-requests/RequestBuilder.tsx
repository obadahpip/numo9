"use client";

import { Button, ErrorState, INPUT_BASE } from "@numo9/ui";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useMemo, useState } from "react";

import { useFormatMessage } from "@/i18n";

import {
  addDays,
  refusal,
  requestPages,
  requestsApi,
  type ClientOrganisation,
  type ItemDraft,
  type Refusal,
  type RequestInput,
  type Template,
} from "./api";
import { Checklist, PreviewDropZone } from "./Checklist";
import { m } from "./messages";

/** Symbols (not words): drag handle, up, down, remove — each button has a translated name. */
const GRIP = "⋮⋮";
const UP = "↑";
const DOWN = "↓";
const REMOVE = "✕";

let counter = 0;
const newKey = () => `item-${++counter}`;

function blankItem(): ItemDraft {
  return { key: newKey(), label: "", label_fr: "", description: "", required: true, due_date: "" };
}

/** Move `from` to `to` in a copy of `list`. */
export function moved<T>(list: T[], from: number, to: number): T[] {
  if (to < 0 || to >= list.length || from === to) return list;
  const next = [...list];
  const [item] = next.splice(from, 1);
  next.splice(to, 0, item as T);
  return next;
}

/**
 * The request builder (O-03-T09, wireframe o03-620): client, template picker (the practice's
 * templates — the four originals are seeded on first use), tax year, period, title, due date and
 * a message; the items with label, required / optional and an own due date, reordered by dragging
 * the handle or with the ↑ / ↓ buttons (keyboard; the new position is announced); "Preview as
 * the client" renders the client's checklist read-only at phone or desktop width. Save draft
 * keeps it; Send to client sends it — a client without an owner shows "Invite the owner" first.
 */
export function RequestBuilder({ practice }: { practice: string }) {
  const t = useFormatMessage();
  const router = useRouter();
  const french = String(useLocale()).toLowerCase().startsWith("fr");
  const id = useId();
  const [templates, setTemplates] = useState<Template[]>([]);
  const [organisations, setOrganisations] = useState<ClientOrganisation[]>([]);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [organisation, setOrganisation] = useState("");
  const [template, setTemplate] = useState("");
  const [taxYear, setTaxYear] = useState("");
  const [period, setPeriod] = useState("");
  const [title, setTitle] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [message, setMessage] = useState("");
  const [items, setItems] = useState<ItemDraft[]>([]);
  const [requestId, setRequestId] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [invite, setInvite] = useState<string | null>(null);
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  const [dragging, setDragging] = useState<string | null>(null);
  const [width, setWidth] = useState<"mobile" | "desktop">("mobile");

  const load = useCallback(async () => {
    const result = await requestsApi.templates(practice);
    if (result.status === 200) {
      setTemplates(result.body.templates);
      setOrganisations(result.body.organisations);
      setState("ready");
    } else setState("error");
  }, [practice]);
  useEffect(() => {
    void load();
  }, [load]);

  const client = organisations.find((o) => o.id === organisation) ?? null;
  const shownLabel = (item: ItemDraft) =>
    (french && item.label_fr ? item.label_fr : item.label) || t(m.untitled);

  const pickTemplate = (value: string) => {
    setTemplate(value);
    const found = templates.find((tpl) => tpl.id === value);
    if (!found) return;
    setItems(
      found.items.map((item) => ({
        key: newKey(),
        label: item.label,
        label_fr: item.label_fr,
        description: item.description,
        required: item.required,
        due_date: item.due_offset_days === null ? "" : addDays(item.due_offset_days),
      })),
    );
    if (!title.trim()) setTitle(`${found.name}${taxYear ? ` ${taxYear}` : ""}`);
  };

  const update = (key: string, change: Partial<ItemDraft>) =>
    setItems((list) => list.map((item) => (item.key === key ? { ...item, ...change } : item)));

  const move = (from: number, to: number) => {
    const item = items[from];
    if (!item || to < 0 || to >= items.length) return;
    setItems((list) => moved(list, from, to));
    setStatus(t(m.moved, { label: shownLabel(item), position: to + 1 }));
  };

  const body = (send: boolean): RequestInput => ({
    practice,
    organisation,
    template: template || null,
    title,
    message,
    tax_year: taxYear ? Number(taxYear) : null,
    period,
    due_date: dueDate || null,
    items: items.map((item) => ({
      label: item.label,
      label_fr: item.label_fr,
      description: item.description,
      required: item.required,
      due_date: item.due_date,
    })),
    send,
  });

  const save = async (send: boolean) => {
    setError("");
    setInvite(null);
    setStatus("");
    setBusy(true);
    let result;
    if (requestId) {
      const all = body(false);
      result = await requestsApi.update(requestId, {
        template: all.template,
        title: all.title,
        message: all.message,
        tax_year: all.tax_year,
        period: all.period,
        due_date: all.due_date,
        items: all.items,
      });
      if (result.status === 200 && send) result = await requestsApi.send(requestId);
    } else {
      result = await requestsApi.create(body(send));
    }
    setBusy(false);
    const answer = result.body as Refusal & { id?: string; status?: string };
    if ((result.status === 200 || result.status === 201) && answer.id) {
      setRequestId(answer.id);
      if (answer.status === "draft") {
        setStatus(t(m.saved));
        return;
      }
      router.push(requestPages.detail(practice, answer.id));
      return;
    }
    if (result.status === 409 && answer.code === "practice.request.no_owner") {
      setInvite(answer.invite ?? `/o/${organisation}/settings/users`);
    }
    setError(refusal(result) ?? t(m.failed));
  };

  const preview = useMemo(
    () =>
      items.map((item) => ({
        id: item.key,
        label: shownLabel(item),
        required: item.required,
        due_date: item.due_date || dueDate || null,
        status: "pending" as const,
      })),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [items, dueDate, french],
  );

  if (state === "error")
    return (
      <ErrorState
        title={t(m.loadFailed)}
        retryLabel={t(m.retry)}
        onRetry={() => void load()}
        headingLevel={2}
      />
    );
  if (state === "loading") return <p className="text-sm text-fg-muted">{t(m.loading)}</p>;

  const field = `${INPUT_BASE} border-border`;
  const ready = organisation !== "" && items.some((item) => item.label.trim());
  return (
    <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
      <div className="flex flex-col gap-5" data-request-builder="">
        <div className="flex max-w-3xl flex-col gap-1">
          <h1 className="text-2xl font-semibold tracking-tight text-fg">{t(m.newTitle)}</h1>
          <p className="max-w-3xl text-sm text-fg-muted">{t(m.newIntro)}</p>
        </div>
        <p role="status" className="sr-only">
          {status}
        </p>
        <fieldset className="grid grid-cols-1 gap-3 rounded-lg border border-border p-4 sm:grid-cols-2">
          <div className="flex flex-col gap-1">
            <label htmlFor={`${id}-client`} className="text-sm font-semibold text-fg">
              {t(m.client)}
            </label>
            <select
              id={`${id}-client`}
              className={field}
              value={organisation}
              onChange={(event) => setOrganisation(event.target.value)}
            >
              <option value="">{t(m.chooseClient)}</option>
              {organisations.map((org) => (
                <option key={org.id} value={org.id}>
                  {org.name}
                </option>
              ))}
            </select>
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor={`${id}-template`} className="text-sm font-semibold text-fg">
              {t(m.template)}
            </label>
            <select
              id={`${id}-template`}
              className={field}
              value={template}
              onChange={(event) => pickTemplate(event.target.value)}
            >
              <option value="">{t(m.blankTemplate)}</option>
              {templates.map((tpl) => (
                <option key={tpl.id} value={tpl.id}>
                  {tpl.name}
                </option>
              ))}
            </select>
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor={`${id}-year`} className="text-sm font-semibold text-fg">
              {t(m.taxYear)}
            </label>
            <input
              id={`${id}-year`}
              className={field}
              inputMode="numeric"
              value={taxYear}
              onChange={(event) => setTaxYear(event.target.value.replace(/\D/g, "").slice(0, 4))}
            />
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor={`${id}-period`} className="text-sm font-semibold text-fg">
              {t(m.period)}
            </label>
            <input
              id={`${id}-period`}
              type="month"
              className={field}
              value={period}
              onChange={(event) => setPeriod(event.target.value)}
            />
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor={`${id}-title`} className="text-sm font-semibold text-fg">
              {t(m.requestTitle)}
            </label>
            <input
              id={`${id}-title`}
              className={field}
              value={title}
              maxLength={200}
              onChange={(event) => setTitle(event.target.value)}
            />
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor={`${id}-due`} className="text-sm font-semibold text-fg">
              {t(m.dueDate)}
            </label>
            <input
              id={`${id}-due`}
              type="date"
              className={field}
              value={dueDate}
              onChange={(event) => setDueDate(event.target.value)}
            />
          </div>
          <div className="flex flex-col gap-1 sm:col-span-2">
            <label htmlFor={`${id}-message`} className="text-sm font-semibold text-fg">
              {t(m.message)}
            </label>
            <textarea
              id={`${id}-message`}
              rows={2}
              maxLength={2000}
              className={`${field} py-2`}
              value={message}
              onChange={(event) => setMessage(event.target.value)}
            />
          </div>
        </fieldset>

        <section aria-labelledby={`${id}-items`} className="flex flex-col gap-3">
          <div>
            <h2 id={`${id}-items`} className="text-lg font-semibold text-fg">
              {t(m.items)}
            </h2>
            <p className="text-sm text-fg-muted">{t(m.itemsHint)}</p>
          </div>
          {items.length === 0 ? <p className="text-sm text-fg-muted">{t(m.noItems)}</p> : null}
          <ol className="flex flex-col gap-2" data-items="">
            {items.map((item, index) => {
              const label = shownLabel(item);
              return (
                <li
                  key={item.key}
                  data-item={item.key}
                  data-dragging={dragging === item.key ? "" : undefined}
                  onDragOver={(event) => {
                    if (dragging) event.preventDefault();
                  }}
                  onDrop={(event) => {
                    event.preventDefault();
                    const from = items.findIndex((row) => row.key === dragging);
                    if (from >= 0) move(from, index);
                    setDragging(null);
                  }}
                  className="flex flex-wrap items-center gap-2 rounded-lg border border-border p-2"
                >
                  <span
                    role="button"
                    tabIndex={-1}
                    draggable
                    aria-label={t(m.dragHandle, { label })}
                    onDragStart={(event) => {
                      setDragging(item.key);
                      event.dataTransfer?.setData("text/plain", item.key);
                    }}
                    onDragEnd={() => setDragging(null)}
                    className="cursor-grab select-none px-1 text-lg font-bold text-fg-muted"
                  >
                    {GRIP}
                  </span>
                  <input
                    aria-label={t(m.itemLabel, { number: index + 1 })}
                    className={`${field} min-w-[12rem] flex-1`}
                    value={item.label}
                    maxLength={200}
                    onChange={(event) => update(item.key, { label: event.target.value })}
                  />
                  <label className="flex min-h-touch-target items-center gap-2 text-sm text-fg">
                    <input
                      type="checkbox"
                      checked={item.required}
                      onChange={(event) => update(item.key, { required: event.target.checked })}
                    />
                    {t(m.itemRequired)}
                  </label>
                  <input
                    type="date"
                    aria-label={t(m.itemDue, { number: index + 1 })}
                    className={`${field} w-40`}
                    value={item.due_date}
                    onChange={(event) => update(item.key, { due_date: event.target.value })}
                  />
                  <div className="flex gap-1">
                    <Button
                      size="sm"
                      variant="ghost"
                      aria-label={t(m.moveUp, { label })}
                      disabled={index === 0}
                      onClick={() => move(index, index - 1)}
                    >
                      {UP}
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      aria-label={t(m.moveDown, { label })}
                      disabled={index === items.length - 1}
                      onClick={() => move(index, index + 1)}
                    >
                      {DOWN}
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      aria-label={t(m.remove, { label })}
                      onClick={() => setItems((list) => list.filter((row) => row.key !== item.key))}
                    >
                      {REMOVE}
                    </Button>
                  </div>
                </li>
              );
            })}
          </ol>
          <div>
            <Button variant="secondary" onClick={() => setItems((list) => [...list, blankItem()])}>
              {t(m.addItem)}
            </Button>
          </div>
        </section>

        {client && !client.has_owner ? (
          <p className="flex flex-wrap gap-1 text-sm text-fg-warning" data-no-owner="">
            <span>{t(m.noOwner, { organisation: client.name })}</span>
            <Link className="font-semibold underline" href={`/o/${client.id}/settings/users`}>
              {t(m.inviteOwner)}
            </Link>
          </p>
        ) : null}
        {error ? (
          <div role="alert" className="flex flex-col gap-1 text-sm font-medium text-fg-danger">
            <p>{error}</p>
            {invite ? (
              <Link className="font-semibold underline" href={invite}>
                {t(m.inviteOwner)}
              </Link>
            ) : null}
          </div>
        ) : null}
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" disabled={!ready || busy} onClick={() => void save(false)}>
            {t(m.saveDraft)}
          </Button>
          <Button variant="primary" disabled={!ready || busy} onClick={() => void save(true)}>
            {t(m.sendToClient)}
          </Button>
        </div>
      </div>

      <aside
        aria-labelledby={`${id}-preview`}
        className="flex flex-col gap-3 rounded-lg border border-border bg-surface-muted p-4"
        data-preview={width}
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 id={`${id}-preview`} className="text-lg font-semibold text-fg">
            {t(m.preview)}
          </h2>
          <div role="group" aria-label={t(m.previewWidth)} className="flex gap-1">
            {(["mobile", "desktop"] as const).map((value) => (
              <Button
                key={value}
                size="sm"
                variant={width === value ? "primary" : "secondary"}
                aria-pressed={width === value}
                onClick={() => setWidth(value)}
              >
                {t(m[value])}
              </Button>
            ))}
          </div>
        </div>
        <div
          className={`mx-auto w-full rounded-xl border border-border bg-surface p-4 ${
            width === "mobile" ? "max-w-[360px]" : ""
          }`}
        >
          <Checklist
            title={title || t(m.newTitle)}
            practice={client?.name ?? ""}
            dueDate={dueDate || null}
            message={message}
            items={preview}
            done={0}
            percent={0}
            headingLevel={2}
            renderItem={() => <PreviewDropZone />}
          />
        </div>
      </aside>
    </div>
  );
}
