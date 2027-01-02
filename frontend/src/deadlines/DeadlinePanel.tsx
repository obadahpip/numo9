"use client";

/**
 * The deadline side panel (O-04-T15, wireframe o04-632): client, program account and period, the
 * due date and time in the client's time zone, the date before the weekend / holiday roll and
 * why, the amount when known, the status, the risk badge [E3] with its reasons, and the actions
 * that apply — Open return, Pay (G-09 tax payments) and Open engagement. A custom entry is edited
 * or deleted here; a derived one says it changes at its source. Also: "Add a deadline" and the
 * personal iCal feed [E4].
 */
import {
  Button,
  Dialog,
  Drawer,
  formatDate,
  formatDateTime,
  formatMoney,
  INPUT_BASE,
  Input,
  type AppLocale,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useId, useState } from "react";

import { directoryApi } from "@/directory/api";
import { useFormatMessage } from "@/i18n";

import { deadlinesApi, refusal, type Deadline, type Feed } from "./api";
import { RiskBadge, StatusBadge, typeText } from "./DeadlineBits";
import { m } from "./messages";

const LINK =
  "inline-flex min-h-touch-target items-center rounded-md px-4 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-border-focus";

export interface PanelProps {
  practice: string;
  deadline: Deadline;
  onClose: () => void;
  onChanged: () => void;
}

export function DeadlinePanel({ practice, deadline, onClose, onChanged }: PanelProps) {
  const t = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const date = (iso: string) => formatDate(iso, { locale });
  const reasons = deadline.skipped
    .map((s) => (s.reason === "weekend" ? t(m.weekend) : s.reason))
    .filter((r, i, all) => all.indexOf(r) === i)
    .join(", ");
  const { open_return: openReturn, pay, open_engagement: engagement, source } = deadline.actions;
  return (
    <Drawer
      open
      onOpenChange={(open) => (open ? undefined : onClose())}
      title={typeText(t, deadline.type)}
      description={deadline.organisation.name}
      closeLabel={t(m.close)}
      size="md"
    >
      <div className="flex flex-col gap-4" data-deadline-panel={deadline.id}>
        <div className="flex flex-wrap gap-2">
          <StatusBadge t={t} status={deadline.status} />
          <RiskBadge t={t} deadline={deadline} />
        </div>
        <section aria-labelledby="deadline-facts">
          <h3 id="deadline-facts" className="sr-only">
            {t(m.facts)}
          </h3>
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
            <dt className="text-fg-muted">{t(m.factClient)}</dt>
            <dd className="text-fg">{deadline.organisation.name}</dd>
            {deadline.registration !== "-" ? (
              <>
                <dt className="text-fg-muted">{t(m.factAccount)}</dt>
                <dd className="text-fg">{deadline.registration}</dd>
              </>
            ) : null}
            {deadline.period_start && deadline.period_end ? (
              <>
                <dt className="text-fg-muted">{t(m.factPeriod)}</dt>
                <dd className="text-fg">
                  {t(m.periodRange, {
                    from: date(deadline.period_start),
                    to: date(deadline.period_end),
                  })}
                </dd>
              </>
            ) : null}
            <dt className="text-fg-muted">{t(m.factDue)}</dt>
            <dd className="text-fg" data-due="">
              {t(m.dueAt, {
                date: date(deadline.due_date),
                zone: deadline.organisation.time_zone,
              })}
            </dd>
            {deadline.rolled && deadline.nominal_due_date ? (
              <>
                <dt className="text-fg-muted">{t(m.factRolled)}</dt>
                <dd className="text-fg">
                  {t(m.rolledWhy, { date: date(deadline.nominal_due_date), reasons })}
                </dd>
              </>
            ) : null}
            {deadline.amount !== null ? (
              <>
                <dt className="text-fg-muted">{t(m.amount)}</dt>
                <dd className="tabular-nums text-fg">{formatMoney(deadline.amount, { locale })}</dd>
              </>
            ) : null}
            <dt className="text-fg-muted">{t(m.factSource)}</dt>
            <dd className="text-fg">{t(deadline.derived ? m.derivedSource : m.customSource)}</dd>
          </dl>
          {!deadline.holidays_checked ? (
            <p className="mt-2 text-xs text-fg-warning">{t(m.holidaysUnchecked)}</p>
          ) : null}
        </section>
        {deadline.risk.level !== "none" ? (
          <section
            aria-labelledby="deadline-risk"
            className="rounded-md border border-border-danger bg-surface-danger-subtle p-3"
          >
            <h3 id="deadline-risk" className="text-sm font-semibold text-fg-danger">
              {t(m.riskTitle)}
            </h3>
            <ul className="mt-1 list-disc ps-5 text-sm text-fg-danger">
              {deadline.risk.reasons.map((reason) => (
                <li key={reason}>{t(m[`risk_${reason}`])}</li>
              ))}
            </ul>
          </section>
        ) : null}
        {openReturn || pay || engagement || source ? (
          <section aria-labelledby="deadline-actions">
            <h3 id="deadline-actions" className="text-sm font-semibold text-fg">
              {t(m.actions)}
            </h3>
            <div className="mt-2 flex flex-wrap gap-2">
              {openReturn ? (
                <a
                  href={openReturn}
                  className={`${LINK} bg-surface-accent text-fg-on-accent`}
                  data-action="open-return"
                >
                  {t(m.openReturn)}
                </a>
              ) : null}
              {pay ? (
                <a
                  href={pay}
                  className={`${LINK} border border-border-strong text-fg`}
                  data-action="pay"
                >
                  {t(m.pay)}
                </a>
              ) : null}
              {engagement ? (
                <a
                  href={engagement}
                  className={`${LINK} border border-border-strong text-fg`}
                  data-action="open-engagement"
                >
                  {t(m.openEngagement)}
                </a>
              ) : null}
              {!openReturn && !engagement && source ? (
                <a href={source} className={`${LINK} border border-border text-fg`}>
                  {t(m.openSource)}
                </a>
              ) : null}
            </div>
          </section>
        ) : null}
        {deadline.editable ? (
          <CustomEditor practice={practice} deadline={deadline} onChanged={onChanged} />
        ) : null}
      </div>
    </Drawer>
  );
}

function CustomEditor({
  practice,
  deadline,
  onChanged,
}: {
  practice: string;
  deadline: Deadline;
  onChanged: () => void;
}) {
  const t = useFormatMessage();
  const id = useId();
  const [title, setTitle] = useState(deadline.label);
  const [due, setDue] = useState(deadline.due_date);
  const [note, setNote] = useState(deadline.note);
  const [error, setError] = useState("");
  const save = async () => {
    const result = await deadlinesApi.update(practice, deadline.id, {
      title,
      due_date: due,
      note,
    });
    if (result.status === 200) onChanged();
    else setError(refusal(result) ?? t(m.failed));
  };
  const remove = async () => {
    const result = await deadlinesApi.remove(practice, deadline.id);
    if (result.status === 204) onChanged();
    else setError(refusal(result) ?? t(m.failed));
  };
  return (
    <section className="flex flex-col gap-2 border-t border-border pt-3" data-custom-editor="">
      <label htmlFor={`${id}-title`} className="text-sm font-semibold text-fg">
        {t(m.editTitle)}
      </label>
      <Input id={`${id}-title`} value={title} onChange={(e) => setTitle(e.target.value)} />
      <label htmlFor={`${id}-due`} className="text-sm font-semibold text-fg">
        {t(m.editDate)}
      </label>
      <Input id={`${id}-due`} type="date" value={due} onChange={(e) => setDue(e.target.value)} />
      <label htmlFor={`${id}-note`} className="text-sm font-semibold text-fg">
        {t(m.editNote)}
      </label>
      <textarea
        id={`${id}-note`}
        className={`${INPUT_BASE} border-border py-2`}
        value={note}
        onChange={(e) => setNote(e.target.value)}
      />
      {error ? (
        <p role="alert" className="text-sm text-fg-danger">
          {error}
        </p>
      ) : null}
      <div className="flex gap-2">
        <Button variant="primary" onClick={() => void save()} disabled={!title.trim() || !due}>
          {t(m.save)}
        </Button>
        <Button variant="secondary" onClick={() => void remove()}>
          {t(m.remove)}
        </Button>
      </div>
    </section>
  );
}

/** "Add a deadline": a custom entry for one of the practice's clients. */
export function AddDeadline({ practice, onAdded }: { practice: string; onAdded: () => void }) {
  const t = useFormatMessage();
  const id = useId();
  const [open, setOpen] = useState(false);
  const [clients, setClients] = useState<{ id: string; name: string }[]>([]);
  const [client, setClient] = useState("");
  const [title, setTitle] = useState("");
  const [due, setDue] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    if (!open) return;
    void directoryApi.list({ practice, facets: false }).then((result) => {
      if (result.status === 200 && Array.isArray(result.body.results))
        setClients(result.body.results.map((row) => ({ id: row.id, name: row.name })));
    });
  }, [open, practice]);
  const add = async () => {
    const result = await deadlinesApi.create(practice, {
      organisation: client,
      title,
      due_date: due,
    });
    if (result.status === 201) {
      setOpen(false);
      setTitle("");
      setDue("");
      onAdded();
    } else setError(refusal(result) ?? t(m.failed));
  };
  return (
    <>
      <Button variant="secondary" onClick={() => setOpen(true)}>
        {t(m.add)}
      </Button>
      {open ? (
        <Dialog
          open
          onOpenChange={(next) => setOpen(next)}
          title={t(m.addTitle)}
          closeLabel={t(m.close)}
          size="sm"
          footer={
            <>
              <Button variant="secondary" onClick={() => setOpen(false)}>
                {t(m.cancel)}
              </Button>
              <Button
                variant="primary"
                disabled={!client || !title.trim() || !due}
                onClick={() => void add()}
              >
                {t(m.save)}
              </Button>
            </>
          }
        >
          <div className="flex flex-col gap-2">
            <label htmlFor={`${id}-client`} className="text-sm font-semibold text-fg">
              {t(m.factClient)}
            </label>
            <select
              id={`${id}-client`}
              className={`${INPUT_BASE} border-border`}
              value={client}
              onChange={(e) => setClient(e.target.value)}
            >
              <option value="">{t(m.chooseClient)}</option>
              {clients.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
            <label htmlFor={`${id}-title`} className="text-sm font-semibold text-fg">
              {t(m.editTitle)}
            </label>
            <Input id={`${id}-title`} value={title} onChange={(e) => setTitle(e.target.value)} />
            <label htmlFor={`${id}-due`} className="text-sm font-semibold text-fg">
              {t(m.editDate)}
            </label>
            <Input
              id={`${id}-due`}
              type="date"
              value={due}
              onChange={(e) => setDue(e.target.value)}
            />
            {error ? (
              <p role="alert" className="text-sm text-fg-danger">
                {error}
              </p>
            ) : null}
          </div>
        </Dialog>
      ) : null}
    </>
  );
}

/** The person's own iCal feed [E4]: create (the link is shown once), replace, revoke. */
export function IcalFeed({ practice }: { practice: string }) {
  const t = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [feed, setFeed] = useState<Feed | null>(null);
  const [url, setUrl] = useState("");
  const [note, setNote] = useState("");
  useEffect(() => {
    void deadlinesApi.feed(practice).then((result) => {
      if (result.status === 200) setFeed(result.body);
    });
  }, [practice]);
  const create = async () => {
    const result = await deadlinesApi.createFeed(practice);
    if (result.status === 201) {
      setFeed(result.body);
      setUrl(result.body.url ?? "");
      setNote("");
    }
  };
  const revoke = async () => {
    const result = await deadlinesApi.revokeFeed(practice);
    if (result.status === 204) {
      setFeed({ live: false, created_at: null, hint: "", last_used_at: null, url: null });
      setUrl("");
      setNote(t(m.feedRevoked));
    }
  };
  return (
    <section
      aria-labelledby="deadlines-ical"
      className="flex flex-col gap-2 rounded-md border border-border p-3"
    >
      <h2 id="deadlines-ical" className="text-sm font-semibold text-fg">
        {t(m.feedTitle)}
      </h2>
      <p className="text-xs text-fg-muted">{t(m.feedIntro)}</p>
      <p className="text-sm text-fg" data-feed-state="">
        {feed?.live && feed.created_at
          ? t(m.feedLive, {
              hint: feed.hint,
              date: formatDateTime(feed.created_at, { locale }),
            })
          : t(m.feedNone)}
      </p>
      {url ? (
        <label className="flex flex-col gap-1 text-sm font-semibold text-fg">
          {t(m.feedUrl)}
          <Input readOnly value={url} onFocus={(e) => e.target.select()} />
        </label>
      ) : null}
      <p role="status" className="text-sm text-fg-muted">
        {note}
      </p>
      <div className="flex flex-wrap gap-2">
        <Button variant="secondary" onClick={() => void create()}>
          {t(feed?.live ? m.feedReplace : m.feedCreate)}
        </Button>
        {feed?.live ? (
          <Button variant="secondary" onClick={() => void revoke()}>
            {t(m.feedRevoke)}
          </Button>
        ) : null}
      </div>
    </section>
  );
}
