"use client";

import { Badge, Button, ErrorState, formatMoney, Tabs, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { engagementsApi, forwardMove, refusal, type EngagementDetail as Detail } from "./api";
import { statusText } from "./EngagementsBoard";
import { m } from "./messages";

const NONE = "—";

/**
 * One engagement (O-02-T14, wireframes o02-612 / o02-613): header with the next allowed move;
 * tabs Overview (lines at their snapshot price, override reasons, total), Letter & signature (the
 * letter text — what the PDF says — with version, status, fingerprint and the signature evidence;
 * send / re-issue), Tasks and Requests (the services' checklist items queued for O-06 / O-03),
 * Billing (the invoice, or Bill once completed) and Activity (every status change, newest first).
 */
export function EngagementDetail({
  engagementId,
  extraActions,
}: {
  engagementId: string;
  extraActions?: (engagement: Detail, reload: () => Promise<void>) => React.ReactNode;
}) {
  const t = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [engagement, setEngagement] = useState<Detail | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState("");
  const money = (amount: string) => formatMoney(amount, { locale, currency: "CAD" });

  const load = useCallback(async () => {
    const result = await engagementsApi.get(engagementId);
    if (result.status === 200) {
      setEngagement(result.body);
      setState("ready");
    } else setState("error");
  }, [engagementId]);
  useEffect(() => {
    void load();
  }, [load]);

  const act = async (action: () => ReturnType<typeof engagementsApi.send>) => {
    setError("");
    const result = await action();
    if (result.status === 200) setEngagement(result.body);
    else setError(refusal(result) ?? t(m.failed));
  };

  if (state === "error")
    return (
      <ErrorState
        title={t(m.loadFailed)}
        retryLabel={t(m.retry)}
        onRetry={() => void load()}
        headingLevel={2}
      />
    );
  if (!engagement) return <p className="text-sm text-fg-muted">{t(m.loading)}</p>;

  const next = forwardMove(engagement);
  const sendable = engagement.status === "proposed" || engagement.status === "awaiting_signature";
  const tasks = engagement.deliverables.filter((d) => d.kind !== "document");
  const requests = engagement.deliverables.filter((d) => d.kind === "document");
  const items = (list: typeof tasks) =>
    list.length ? (
      <ul className="flex flex-col gap-1">
        {list.map((item) => (
          <li key={item.source} className="text-sm">
            {item.label}
            {item.due_date ? (
              <span className="ms-2 text-fg-muted">{t(m.dueOn, { date: item.due_date })}</span>
            ) : null}
          </li>
        ))}
      </ul>
    ) : (
      <p className="text-sm text-fg-muted">{t(m.noItems)}</p>
    );

  return (
    <div className="flex flex-col gap-4" data-engagement-detail="">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-fg">
            {t(m.heading, { number: engagement.number, title: engagement.title })}
          </h1>
          <p className="flex flex-wrap items-center gap-2 text-sm text-fg-muted">
            <Badge tone="info">{statusText(t, engagement.status)}</Badge>
            {engagement.organisation.name}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {next && next !== "awaiting_signature" && next !== "billed" ? (
            <Button
              variant="primary"
              onClick={() => void act(() => engagementsApi.transition(engagement.id, next))}
            >
              {t(m.nextMove, { status: statusText(t, next) })}
            </Button>
          ) : null}
          {extraActions?.(engagement, load)}
        </div>
      </header>
      {error ? (
        <p role="alert" className="text-sm font-medium text-fg-danger">
          {error}
        </p>
      ) : null}
      <Tabs
        label={t(m.tabsLabel)}
        defaultValue="overview"
        items={[
          {
            value: "overview",
            label: t(m.tabOverview),
            content: (
              <div className="flex flex-col gap-3">
                <dl className="grid grid-cols-2 gap-2 text-sm sm:grid-cols-4">
                  <div>
                    <dt className="text-fg-muted">{t(m.client)}</dt>
                    <dd>{engagement.organisation.name}</dd>
                  </div>
                  <div>
                    <dt className="text-fg-muted">{t(m.owner)}</dt>
                    <dd>{engagement.owner?.name ?? NONE}</dd>
                  </div>
                  <div>
                    <dt className="text-fg-muted">{t(m.period)}</dt>
                    <dd>
                      {engagement.period_start
                        ? t(m.periodRange, {
                            start: engagement.period_start,
                            end: engagement.period_end ?? "",
                          })
                        : NONE}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-fg-muted">{t(m.dueLabel)}</dt>
                    <dd>{engagement.due_date ?? NONE}</dd>
                  </div>
                </dl>
                <ul className="flex flex-col gap-1">
                  {engagement.lines.map((line, index) => (
                    <li key={index} className="text-sm">
                      <span className="me-2 font-semibold">{line.description}</span>
                      {t(m.lineRow, { quantity: line.quantity, price: money(line.unit_price) })}
                      {line.override_reason ? (
                        <span className="block text-xs text-fg-muted">
                          {t(m.override, {
                            price: money(line.catalogue_price),
                            reason: line.override_reason,
                          })}
                        </span>
                      ) : null}
                    </li>
                  ))}
                </ul>
                <p className="font-semibold">{t(m.total, { amount: money(engagement.total) })}</p>
              </div>
            ),
          },
          {
            value: "letter",
            label: t(m.tabLetter),
            content: (
              <div className="flex flex-col gap-3">
                {sendable ? (
                  <div>
                    <Button
                      variant="secondary"
                      onClick={() => void act(() => engagementsApi.send(engagement.id))}
                    >
                      {engagement.status === "proposed" ? t(m.sendForSignature) : t(m.reissue)}
                    </Button>
                  </div>
                ) : null}
                {engagement.letters.length === 0 ? (
                  <p className="text-sm text-fg-muted">{t(m.noLetter)}</p>
                ) : null}
                {engagement.letters.map((letter) => (
                  <article
                    key={letter.id}
                    className="flex flex-col gap-2 rounded-md border border-border p-3"
                    data-letter={letter.version}
                  >
                    <h3 className="font-semibold">
                      {t(m.letterVersion, { version: letter.version, status: letter.status_label })}
                    </h3>
                    <p className="break-all text-xs text-fg-muted">
                      {t(m.fingerprint, { hash: letter.sha256 })}
                    </p>
                    {letter.signer ? (
                      <p className="text-sm">
                        {t(m.signedBy, {
                          name: letter.signer.name,
                          email: letter.signer.email,
                          date: letter.signed_at ?? "",
                          ip: letter.signer_ip ?? NONE,
                          browser: letter.signer_user_agent || NONE,
                        })}
                      </p>
                    ) : null}
                    <pre className="whitespace-pre-wrap rounded bg-surface-subtle p-3 font-sans text-sm">
                      {letter.text}
                    </pre>
                  </article>
                ))}
              </div>
            ),
          },
          {
            value: "tasks",
            label: t(m.tabTasks),
            count: tasks.length,
            content: (
              <div className="flex flex-col gap-2">
                <p className="text-xs text-fg-muted">{t(m.tasksIntro)}</p>
                {items(tasks)}
              </div>
            ),
          },
          {
            value: "requests",
            label: t(m.tabRequests),
            count: requests.length,
            content: (
              <div className="flex flex-col gap-2">
                <p className="text-xs text-fg-muted">{t(m.requestsIntro)}</p>
                {items(requests)}
              </div>
            ),
          },
          {
            value: "billing",
            label: t(m.tabBilling),
            content: engagement.invoice ? (
              <p className="text-sm">
                {t(m.invoiceLink, { number: engagement.invoice.number || t(m.invoiceDraft) })}
              </p>
            ) : engagement.status === "completed" ? (
              <Button
                variant="primary"
                onClick={() => void act(() => engagementsApi.bill(engagement.id))}
              >
                {t(m.bill)}
              </Button>
            ) : (
              <p className="text-sm text-fg-muted">{t(m.notBilled)}</p>
            ),
          },
          {
            value: "activity",
            label: t(m.tabActivity),
            count: engagement.activity.length,
            content: (
              <ol className="flex flex-col gap-3" data-activity="">
                {engagement.activity.map((row) => (
                  <li key={row.id} className="text-sm">
                    <span className="font-semibold">
                      {row.from
                        ? t(m.activityRow, { from: row.from_label, to: row.to_label })
                        : t(m.created)}
                    </span>
                    <span className="block text-xs text-fg-muted">
                      {t(m.activityMeta, { at: row.at, by: row.by })}
                    </span>
                    {row.reason ? <span className="block">{row.reason}</span> : null}
                  </li>
                ))}
              </ol>
            ),
          },
        ]}
      />
    </div>
  );
}
