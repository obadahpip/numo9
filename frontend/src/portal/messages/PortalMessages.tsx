"use client";

/**
 * Messages in the portal (O-05-T10, wireframe o05-643): the organisation's conversations with
 * its accountant — unread counts per thread and in the navigation badge — a "New conversation"
 * form (subject, message, files) and, per thread, the messages with their attachments and a
 * reply box. An organisation no practice serves still has conversations among its own people;
 * the page says so.
 */
import {
  Badge,
  Button,
  EmptyState,
  ErrorState,
  formatDateTime,
  Skeleton,
  type AppLocale,
} from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useState } from "react";

import { filesApi } from "@/files/api";
import { useFormatMessage } from "@/i18n";

import { portalApi, type ThreadDetail, type ThreadRow } from "../api";
import { portalHref } from "../nav";
import { usePortal } from "../PortalShell";
import { ps } from "../shellMessages";
import { Composer } from "./Composer";
import { pc } from "./messages";

function Loading() {
  const fm = useFormatMessage();
  return (
    <div aria-busy="true">
      <p role="status" className="sr-only">
        {fm(pc.loading)}
      </p>
      <Skeleton className="h-24 w-full" />
    </div>
  );
}

function NewThread({ onDone, onCancel }: { onDone: (id: string) => void; onCancel: () => void }) {
  const fm = useFormatMessage();
  const { org } = usePortal();
  const id = useId();
  const [subject, setSubject] = useState("");
  return (
    <section aria-labelledby={`${id}-title`} className="rounded-lg border border-border p-4">
      <h2 id={`${id}-title`} className="mb-2 text-lg font-semibold">
        {fm(pc.newThread)}
      </h2>
      <Composer
        org={org}
        submitLabel={fm(pc.start)}
        disabled={!subject.trim()}
        before={
          <>
            <label htmlFor={`${id}-subject`} className="text-sm font-medium">
              {fm(pc.subject)}
            </label>
            <input
              id={`${id}-subject`}
              value={subject}
              maxLength={200}
              required
              onChange={(event) => setSubject(event.target.value)}
              className="min-h-touch-target w-full rounded-md border border-border-strong px-2"
            />
          </>
        }
        onSend={async (body, attachments) => {
          const answer = await portalApi.startThread(org, { subject, body, attachments });
          if (answer.status !== 201) return false;
          onDone(answer.body.id);
          return true;
        }}
      />
      <Button variant="secondary" className="mt-2 min-h-touch-target" onClick={onCancel}>
        {fm(pc.cancel)}
      </Button>
    </section>
  );
}

export function PortalMessages() {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const { org, session, counts, setCounts } = usePortal();
  const [rows, setRows] = useState<ThreadRow[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [writing, setWriting] = useState(false);

  const load = useCallback(() => {
    setFailed(false);
    void portalApi.threads(org).then((answer) => {
      if (answer.status !== 200) return setFailed(true);
      setRows(answer.body.threads);
      setCounts({ ...counts, messages: answer.body.unread });
    });
    // counts is read once per load; including it would reload on every badge change.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [org, setCounts]);
  useEffect(load, [load]);

  return (
    <div className="flex flex-col gap-4" data-portal-messages="">
      <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(pc.title)}</h1>
      <p className="max-w-3xl text-sm text-fg-muted">{fm(pc.intro)}</p>
      {session.practices.length === 0 ? (
        <p className="rounded-md bg-surface-info-subtle p-3 text-sm">{fm(ps.noPractice)}</p>
      ) : null}
      {writing ? (
        <NewThread
          onCancel={() => setWriting(false)}
          onDone={(id) => {
            setWriting(false);
            window.location.assign(portalHref(org, `messages/${id}`));
          }}
        />
      ) : (
        <Button
          variant="primary"
          className="min-h-touch-target self-start"
          onClick={() => setWriting(true)}
        >
          {fm(pc.newThread)}
        </Button>
      )}
      {failed ? (
        <ErrorState title={fm(pc.loadFailed)} retryLabel={fm(pc.retry)} onRetry={load} />
      ) : rows === null ? (
        <Loading />
      ) : rows.length === 0 ? (
        <EmptyState
          title={fm(pc.noThreads)}
          body={fm(pc.noThreadsBody)}
          illustration="inbox"
          headingLevel={2}
        />
      ) : (
        <section aria-labelledby="portal-threads">
          <h2 id="portal-threads" className="sr-only">
            {fm(pc.threads)}
          </h2>
          <ul className="flex flex-col gap-2">
            {rows.map((row) => (
              <li key={row.id}>
                <Link
                  href={portalHref(org, `messages/${row.id}`)}
                  data-thread={row.id}
                  className="flex min-h-touch-target flex-col gap-1 rounded-lg border border-border p-3 hover:border-border-strong"
                >
                  <span className="flex flex-wrap items-center justify-between gap-2">
                    <span className={row.unread ? "font-bold" : "font-medium"}>{row.subject}</span>
                    {row.unread ? (
                      <Badge tone="accent">{fm(pc.unread, { count: row.unread })}</Badge>
                    ) : null}
                  </span>
                  <span className="text-sm text-fg-muted">
                    {row.practice
                      ? fm(pc.withPractice, { practice: row.practice.name })
                      : fm(pc.ownNotes)}
                  </span>
                  <span className="text-sm text-fg-muted">
                    {row.last_message && row.last_message_at
                      ? fm(pc.from, {
                          name: row.last_message.author,
                          when: formatDateTime(row.last_message_at, { locale }),
                        })
                      : null}
                  </span>
                  {row.last_message ? (
                    <span className="line-clamp-1 text-sm">{row.last_message.excerpt}</span>
                  ) : null}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

export function ThreadView({ id }: { id: string }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const { org } = usePortal();
  const [data, setData] = useState<ThreadDetail | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "failed">("loading");

  const load = useCallback(() => {
    void portalApi.thread(org, id).then((answer) => {
      if (answer.status !== 200) return setState("failed");
      setData(answer.body);
      setState("ready");
    });
  }, [org, id]);
  useEffect(load, [load]);

  async function download(documentId: string) {
    const answer = await filesApi.signedUrl(org, documentId, "file", true);
    if (answer.status === 200) window.location.assign(answer.body.url);
  }

  const back = (
    <Link href={portalHref(org, "messages")} className="text-sm underline">
      {fm(pc.back)}
    </Link>
  );
  if (state === "failed") {
    return (
      <div className="flex flex-col gap-3">
        {back}
        <ErrorState title={fm(pc.loadFailed)} retryLabel={fm(pc.retry)} onRetry={load} />
      </div>
    );
  }
  if (data === null) return <Loading />;
  return (
    <div className="flex flex-col gap-4" data-thread-view={data.id}>
      {back}
      <header>
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{data.subject}</h1>
        <p className="max-w-3xl text-sm text-fg-muted">
          {data.practice ? fm(pc.withPractice, { practice: data.practice.name }) : fm(pc.ownNotes)}
        </p>
      </header>
      <ol className="flex flex-col gap-3" aria-label={fm(pc.title)}>
        {data.messages.map((message) => (
          <li
            key={message.id}
            data-message={message.id}
            className={
              message.author.side === "practice"
                ? "rounded-lg border border-border bg-surface-subtle p-3"
                : "rounded-lg border border-border p-3"
            }
          >
            <p className="text-sm font-medium">
              {fm(pc.from, {
                name:
                  message.author.side === "practice"
                    ? fm(pc.practiceSide, { name: message.author.name })
                    : message.author.name,
                when: formatDateTime(message.created_at, { locale }),
              })}
            </p>
            <p className="whitespace-pre-wrap">{message.body}</p>
            {message.attachments.length ? (
              <ul className="mt-2 flex flex-wrap gap-2">
                {message.attachments.map((file) => (
                  <li key={file.id}>
                    <button
                      type="button"
                      className="min-h-touch-target rounded-md border border-border-strong px-2 text-sm underline"
                      onClick={() => void download(file.id)}
                    >
                      {fm(pc.download, { name: file.name })}
                    </button>
                  </li>
                ))}
              </ul>
            ) : null}
          </li>
        ))}
      </ol>
      <Composer
        org={org}
        submitLabel={fm(pc.send)}
        onSend={async (body, attachments) => {
          const answer = await portalApi.post(org, id, { body, attachments });
          if (answer.status !== 201) return false;
          setData((current) =>
            current ? { ...current, messages: [...current.messages, answer.body] } : current,
          );
          return true;
        }}
      />
    </div>
  );
}
