"use client";

/**
 * Console → CRA payroll tables → one edition (N-12-T14), `/console/payroll-editions/:id`: what the
 * edition is (status chip, tax year, effective date, file, who uploaded / activated it, the
 * source and notes from its metadata), its row-level validation report, the diff viewer against
 * the edition in force before it (changed values only, before → after, the change named in text
 * as well as colour), and the actions its status allows — validate again or delete a draft,
 * reopen a validated edition, and the activate dialog (effective date, which edition it takes over
 * from, two-person rule: the uploader sees why the button is off).
 */
import { Badge, Button, Dialog, ErrorState, ExplainPanel, Input, type BadgeTone } from "@numo9/ui";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useId, useState } from "react";

import { usePlatformMe } from "@/console/shell/ConsoleFrame";
import { useFormatMessage, type MessageDescriptor } from "@/i18n";

import {
  editionsApi,
  refusalText,
  type ChangeKind,
  type DiffEntry,
  type EditionDetail,
  type EditionDiff,
} from "./api";
import { MANAGE } from "./EditionsScreen";
import { em } from "./messages";
import { EditionStatusChip, ReportTable, useDay, useInForce } from "./parts";

const LIST = "/console/payroll-editions";
/** Rows shown before "Show all" (a first edition lists every figure as added). */
const DIFF_PAGE = 50;

const SECTIONS: Record<string, MessageDescriptor> = {
  federal: em.sectionFederal,
  provinces: em.sectionProvinces,
  provincial_constants: em.sectionProvincialConstants,
  statutory: em.sectionStatutory,
  misc: em.sectionMisc,
  claim_codes: em.sectionClaimCodes,
};

const CHANGE: Record<ChangeKind, { label: MessageDescriptor; tone: BadgeTone; row: string }> = {
  changed: { label: em.changed, tone: "warning", row: "bg-surface-warning-subtle" },
  added: { label: em.added, tone: "success", row: "" },
  removed: { label: em.removed, tone: "danger", row: "" },
};

export function EditionDetailScreen({ id, canManage }: { id: string; canManage?: boolean }) {
  const fm = useFormatMessage();
  const me = usePlatformMe();
  const manage = canManage ?? Boolean(me?.permissions.includes(MANAGE));
  const [edition, setEdition] = useState<EditionDetail | null>(null);
  const [diff, setDiff] = useState<EditionDiff | null>(null);
  const [state, setState] = useState<"loading" | "ok" | "missing" | "failed">("loading");
  const [attempt, setAttempt] = useState(0);
  const [status, setStatus] = useState("");

  const reload = useCallback(async () => {
    const [one, changes] = await Promise.all([editionsApi.get(id), editionsApi.diff(id)]);
    if (one.status === 404) return setState("missing");
    if (one.status !== 200) return setState("failed");
    setEdition(one.body);
    setDiff(changes.status === 200 ? changes.body : null);
    setState("ok");
  }, [id]);

  useEffect(() => {
    void reload();
  }, [reload, attempt]);

  if (state === "loading") return <p className="text-sm text-fg-muted">{fm(em.loading)}</p>;
  if (state === "missing") {
    return (
      <ExplainPanel
        kind="notFound"
        headingLevel={1}
        title={fm(em.notFound)}
        body={fm(em.notFoundBody)}
        actions={[
          <Link key="back" href={LIST} className="text-sm font-semibold text-fg-accent underline">
            {fm(em.back)}
          </Link>,
        ]}
      />
    );
  }
  if (state === "failed" || edition === null) {
    return (
      <ErrorState
        title={fm(em.loadFailed)}
        retryLabel={fm(em.retry)}
        onRetry={() => setAttempt((n) => n + 1)}
        headingLevel={2}
      />
    );
  }

  return (
    <div className="flex flex-col gap-6" data-payroll-edition={edition.id}>
      <div className="flex flex-col gap-2">
        <Link href={LIST} className="text-sm text-fg-accent underline">
          {fm(em.back)}
        </Link>
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-2xl font-semibold tracking-tight text-fg">{edition.name}</h1>
          <EditionStatusChip edition={edition} />
          {!edition.confirmed ? <Badge tone="warning">{fm(em.unconfirmed)}</Badge> : null}
        </div>
      </div>
      <Facts edition={edition} />
      <p role="status" aria-live="polite" className="text-sm font-semibold text-fg-success">
        {status}
      </p>
      {manage ? (
        <Actions
          edition={edition}
          previousName={diff?.previous?.name ?? null}
          onChanged={(next, message) => {
            setEdition(next);
            setStatus(message);
            void reload();
          }}
        />
      ) : null}
      <ReportTable problems={edition.validation_report} />
      {diff ? <DiffViewer diff={diff} /> : null}
    </div>
  );
}

function Facts({ edition }: { edition: EditionDetail }) {
  const fm = useFormatMessage();
  const day = useDay();
  const inForce = useInForce();
  const id = useId();
  const who = (person: { name: string } | null, at: string | null) =>
    at ? fm(em.uploadedBy, { name: person?.name ?? fm(em.system), date: day(at) }) : null;
  const meta = edition.metadata;
  const rows: [string, string | null][] = [
    [fm(em.taxYear), String(edition.tax_year)],
    [fm(em.effective), inForce(edition)],
    [fm(em.file), `${edition.source_name} (${edition.source_format.toUpperCase()})`],
    [fm(em.uploaded), who(edition.uploaded_by, edition.uploaded_at)],
    [fm(em.activated), who(edition.activated_by, edition.activated_at)],
    [fm(em.source), typeof meta.source === "string" ? meta.source : null],
    [fm(em.notes), typeof meta.notes === "string" ? meta.notes : null],
  ];
  return (
    <section aria-labelledby={`${id}-facts`} className="rounded-lg border border-border p-4">
      <h2 id={`${id}-facts`} className="sr-only">
        {fm(em.facts)}
      </h2>
      <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-[max-content_1fr]">
        {rows
          .filter(([, value]) => value)
          .map(([label, value]) => (
            <div key={label} className="contents">
              <dt className="font-semibold text-fg-muted">{label}</dt>
              <dd className="text-fg">{value}</dd>
            </div>
          ))}
      </dl>
    </section>
  );
}

function Actions({
  edition,
  previousName,
  onChanged,
}: {
  edition: EditionDetail;
  previousName: string | null;
  onChanged: (edition: EditionDetail, message: string) => void;
}) {
  const fm = useFormatMessage();
  const router = useRouter();
  const day = useDay();
  const id = useId();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const run = async (
    call: () => ReturnType<typeof editionsApi.validate>,
    done: (e: EditionDetail) => string,
  ) => {
    setBusy(true);
    setError("");
    const result = await call();
    setBusy(false);
    if (result.status === 200) {
      const next = result.body as EditionDetail;
      onChanged(next, done(next));
    } else setError(refusalText(result.body) || fm(em.failed));
  };

  const remove = async () => {
    setBusy(true);
    const result = await editionsApi.remove(edition.id);
    setBusy(false);
    setConfirmDelete(false);
    if (result.status === 204) router.push(LIST);
    else setError(refusalText(result.body) || fm(em.failed));
  };

  return (
    <section aria-labelledby={`${id}-actions`} className="flex flex-col gap-2">
      <h2 id={`${id}-actions`} className="sr-only">
        {fm(em.actions)}
      </h2>
      <div className="flex flex-wrap gap-2">
        {edition.status === "draft" ? (
          <>
            <Button
              variant="secondary"
              disabled={busy}
              onClick={() =>
                void run(
                  () => editionsApi.validate(edition.id),
                  (next) => fm(em.validatedDone, { status: next.status_label }),
                )
              }
            >
              {fm(em.validate)}
            </Button>
            <Dialog
              open={confirmDelete}
              onOpenChange={setConfirmDelete}
              trigger={
                <Button variant="secondary" disabled={busy}>
                  {fm(em.delete)}
                </Button>
              }
              title={fm(em.deleteTitle, { name: edition.name })}
              description={fm(em.deleteBody)}
              closeLabel={fm(em.close)}
              size="sm"
              footer={
                <>
                  <Button variant="secondary" onClick={() => setConfirmDelete(false)}>
                    {fm(em.cancel)}
                  </Button>
                  <Button variant="danger" disabled={busy} onClick={() => void remove()}>
                    {fm(em.delete)}
                  </Button>
                </>
              }
            />
          </>
        ) : null}
        {edition.status === "validated" ? (
          <>
            <Button
              variant="secondary"
              disabled={busy}
              onClick={() =>
                void run(
                  () => editionsApi.reopen(edition.id),
                  (next) => fm(em.validatedDone, { status: next.status_label }),
                )
              }
            >
              {fm(em.reopen)}
            </Button>
            <ActivateDialog
              edition={edition}
              previousName={previousName}
              onActivated={(next) =>
                onChanged(
                  next,
                  fm(em.activatedDone, { name: next.name, date: day(next.effective_from) }),
                )
              }
            />
          </>
        ) : null}
      </div>
      {edition.status === "validated" && edition.uploaded_by_you ? (
        <p className="text-sm text-fg-muted" data-two-person="">
          {fm(em.twoPerson)}
        </p>
      ) : null}
      {error ? (
        <p role="alert" className="text-sm font-semibold text-fg-danger">
          {error}
        </p>
      ) : null}
    </section>
  );
}

function ActivateDialog({
  edition,
  previousName,
  onActivated,
}: {
  edition: EditionDetail;
  previousName: string | null;
  onActivated: (edition: EditionDetail) => void;
}) {
  const fm = useFormatMessage();
  const day = useDay();
  const ids = { date: useId(), hint: useId(), error: useId() };
  const [open, setOpen] = useState(false);
  const [date, setDate] = useState(edition.effective_from);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const valid = /^\d{4}-\d{2}-\d{2}$/.test(date);

  const submit = async () => {
    setBusy(true);
    setError("");
    const result = await editionsApi.activate(edition.id, date);
    setBusy(false);
    if (result.status === 200) {
      setOpen(false);
      onActivated(result.body as EditionDetail);
    } else setError(refusalText(result.body) || fm(em.failed));
  };

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (next) {
          setDate(edition.effective_from);
          setError("");
        }
      }}
      trigger={<Button disabled={!edition.can_activate}>{fm(em.activate)}</Button>}
      title={fm(em.activateTitle, { name: edition.name })}
      description={fm(em.activateBody)}
      closeLabel={fm(em.close)}
      footer={
        <>
          <Button variant="secondary" onClick={() => setOpen(false)}>
            {fm(em.cancel)}
          </Button>
          <Button disabled={busy || !valid} onClick={() => void submit()}>
            {fm(em.confirmActivate, { date: valid ? day(date) : date })}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-3">
        <div className="flex flex-col gap-1">
          <label htmlFor={ids.date} className="text-sm font-semibold text-fg">
            {fm(em.effectiveDate)}
          </label>
          <Input
            id={ids.date}
            type="date"
            value={date}
            min={`${edition.tax_year}-01-01`}
            max={`${edition.tax_year}-12-31`}
            invalid={Boolean(error)}
            aria-describedby={error ? `${ids.hint} ${ids.error}` : ids.hint}
            onChange={(event) => {
              setDate(event.target.value);
              setError("");
            }}
          />
          <p id={ids.hint} className="text-xs text-fg-muted">
            {fm(em.effectiveHint, { year: edition.tax_year, date: day(edition.effective_from) })}
          </p>
        </div>
        {previousName ? (
          <p className="text-sm text-fg" data-supersedes="">
            {fm(em.supersedes, { name: previousName })}
          </p>
        ) : null}
        {error ? (
          <p id={ids.error} role="alert" className="text-sm font-semibold text-fg-danger">
            {error}
          </p>
        ) : null}
      </div>
    </Dialog>
  );
}

function DiffViewer({ diff }: { diff: EditionDiff }) {
  const fm = useFormatMessage();
  const id = useId();
  const [all, setAll] = useState(false);
  const rows: DiffEntry[] = all ? diff.changes : diff.changes.slice(0, DIFF_PAGE);
  const value = (text: string | null) => text ?? fm(em.blank);
  return (
    <section aria-labelledby={`${id}-diff`} className="flex flex-col gap-2" data-diff-viewer="">
      <h2 id={`${id}-diff`} className="text-lg font-semibold text-fg">
        {fm(em.diffTitle)}
      </h2>
      <p className="text-sm text-fg-muted">
        {diff.previous ? fm(em.diffAgainst, { name: diff.previous.name }) : fm(em.diffFirst)}
      </p>
      <p className="text-sm font-semibold text-fg">{fm(em.diffCounts, diff.counts)}</p>
      {diff.changes.length === 0 ? (
        <p className="text-sm text-fg-muted">{fm(em.diffNone)}</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-border">
          <table className="w-full text-sm">
            <thead className="bg-surface-muted text-fg-muted">
              <tr>
                <th scope="col" className="px-3 py-2 text-start font-semibold">
                  {fm(em.colFigure)}
                </th>
                <th scope="col" className="px-3 py-2 text-end font-semibold">
                  {fm(em.colBefore)}
                </th>
                <th scope="col" className="px-3 py-2 text-end font-semibold">
                  {fm(em.colAfter)}
                </th>
                <th scope="col" className="px-3 py-2 text-start font-semibold">
                  {fm(em.colChange)}
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((entry) => {
                const kind = CHANGE[entry.change];
                const section = SECTIONS[entry.section];
                return (
                  <tr
                    key={`${entry.section}-${entry.key}-${entry.field}`}
                    className={`border-t border-border ${kind.row}`}
                    data-change={entry.change}
                  >
                    <td className="flex flex-wrap gap-x-2 px-3 py-2">
                      <span className="text-fg-muted">{section ? fm(section) : entry.section}</span>
                      <span className="font-mono text-fg">
                        {entry.key} {entry.field}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-end tabular-nums text-fg-muted">
                      {entry.change === "changed" ? (
                        <del>{value(entry.old)}</del>
                      ) : (
                        value(entry.old)
                      )}
                    </td>
                    <td className="px-3 py-2 text-end font-semibold tabular-nums text-fg">
                      {value(entry.new)}
                    </td>
                    <td className="px-3 py-2">
                      <Badge tone={kind.tone}>{fm(kind.label)}</Badge>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {!all && diff.changes.length > DIFF_PAGE ? (
        <Button variant="secondary" className="self-start" onClick={() => setAll(true)}>
          {fm(em.showAll, { count: diff.changes.length })}
        </Button>
      ) : null}
    </section>
  );
}
