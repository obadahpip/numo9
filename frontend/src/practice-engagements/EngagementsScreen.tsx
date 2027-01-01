"use client";

import { NewEngagementDialog, nm } from "./NewEngagementDialog";
import { Button, Dialog, ErrorState, Input } from "@numo9/ui";
import { useCallback, useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";
import { practiceEngagementUrl } from "@/routing/routes";

import {
  engagementsApi,
  needsReason,
  refusal,
  type Engagement,
  type EngagementStatus,
  type ListFilters,
} from "./api";
import { EngagementsBoard, statusText } from "./EngagementsBoard";
import { EngagementsList } from "./EngagementsList";
import { m } from "./messages";

type Pending = { engagement: Engagement; to: EngagementStatus } | null;

/**
 * The practice's engagements (O-02-T12…T13), `/p/:practice/engagements`: the board (and, with
 * T13, the list). A move that needs a reason (engaged without a letter, sent back, cancelled)
 * asks for it first; a refusal from the server (409) is shown as it says.
 */
export function EngagementsScreen({ practice }: { practice: string }) {
  const t = useFormatMessage();
  const [rows, setRows] = useState<Engagement[]>([]);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [pending, setPending] = useState<Pending>(null);
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [announcement, setAnnouncement] = useState("");
  const reasonId = useId();
  const [view, setView] = useState<"board" | "list">("board");
  const [filters, setFilters] = useState<ListFilters>({});

  const load = useCallback(async () => {
    const result = await engagementsApi.list(practice, view === "list" ? filters : {});
    if (result.status === 200 && Array.isArray(result.body.engagements)) {
      setRows(result.body.engagements);
      setState("ready");
    } else setState("error");
  }, [practice, view, filters]);
  useEffect(() => {
    void load();
  }, [load]);

  const [creating, setCreating] = useState(false);
  const open = (engagement: Engagement) =>
    window.location.assign(practiceEngagementUrl(practice, engagement.id));

  const move = async (engagement: Engagement, to: EngagementStatus, why = "") => {
    setError("");
    const result = await engagementsApi.transition(engagement.id, to, why);
    if (result.status === 200) {
      setPending(null);
      setReason("");
      setAnnouncement(t(m.moved, { number: engagement.number, status: statusText(t, to) }));
      await load();
    } else setError(refusal(result) ?? t(m.failed));
  };

  const request = (engagement: Engagement, to: EngagementStatus) => {
    if (needsReason(engagement.status, to)) setPending({ engagement, to });
    else void move(engagement, to);
  };

  return (
    <div className="flex flex-col gap-4" data-engagements-screen="">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="page-title">{t(m.title)}</h1>
          <p className="max-w-3xl text-sm text-fg-muted">{t(m.intro)}</p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Button variant="primary" onClick={() => setCreating(true)} data-new-engagement="">
            {t(nm.open)}
          </Button>
          <div role="group" aria-label={t(m.views)} className="flex gap-1">
            {(["board", "list"] as const).map((choice) => (
              <Button
                key={choice}
                variant={view === choice ? "chosen" : "secondary"}
                aria-pressed={view === choice}
                onClick={() => setView(choice)}
              >
                {t(choice === "board" ? m.board : m.list)}
              </Button>
            ))}
          </div>
        </div>
      </header>
      <NewEngagementDialog
        practice={practice}
        open={creating}
        onOpenChange={setCreating}
        onCreated={(id) => window.location.assign(practiceEngagementUrl(practice, id))}
      />
      {error ? (
        <p role="alert" className="text-sm font-medium text-fg-danger">
          {error}
        </p>
      ) : null}
      <p role="status" className="sr-only">
        {announcement}
      </p>
      {state === "loading" ? <p className="text-sm text-fg-muted">{t(m.loading)}</p> : null}
      {state === "error" ? (
        <ErrorState
          title={t(m.loadFailed)}
          retryLabel={t(m.retry)}
          onRetry={() => void load()}
          headingLevel={2}
        />
      ) : null}
      {state === "ready" && view === "list" ? (
        <EngagementsList
          practice={practice}
          engagements={rows}
          filters={filters}
          onFilters={setFilters}
          onOpen={open}
        />
      ) : null}
      {state === "ready" && view === "board" && rows.length === 0 ? (
        <div className="flex flex-col gap-3 [&>button]:self-start">
          <p className="n9-none" data-size="page">
            {t(m.empty)}
          </p>
          <Button onClick={() => setCreating(true)}>{t(nm.open)}</Button>
        </div>
      ) : null}
      {state === "ready" && view === "board" && rows.length > 0 ? (
        <EngagementsBoard engagements={rows} onMove={request} onOpen={open} />
      ) : null}
      {pending ? (
        <Dialog
          open
          onOpenChange={(open) => (open ? undefined : setPending(null))}
          title={t(m.reasonTitle, {
            number: pending.engagement.number,
            status: statusText(t, pending.to),
          })}
          closeLabel={t(m.close)}
          size="sm"
          footer={
            <>
              <Button variant="secondary" onClick={() => setPending(null)}>
                {t(m.cancel)}
              </Button>
              <Button
                variant="primary"
                disabled={!reason.trim()}
                onClick={() => void move(pending.engagement, pending.to, reason)}
              >
                {t(m.reasonConfirm)}
              </Button>
            </>
          }
        >
          <label htmlFor={reasonId} className="text-sm font-semibold text-fg">
            {t(m.reasonLabel)}
          </label>
          <Input id={reasonId} value={reason} onChange={(event) => setReason(event.target.value)} />
        </Dialog>
      ) : null}
    </div>
  );
}
