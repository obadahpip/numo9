"use client";

/**
 * Management packs (K-06-T09), `/o/:org/reports/packs`: the organisation's pack definitions with
 * their last run, a New pack field (a new pack starts with the profit and loss, the balance sheet
 * and key figures), and the link to the engagement templates.
 */
import { Button, ErrorState, Input, Skeleton } from "@numo9/ui";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState, type FormEvent } from "react";

import { useFormatMessage } from "@/i18n";

import { packsApi, type PackDefinition, type PackInput } from "./api";
import { pb, pm } from "./messages";

export const STARTER_SECTIONS: PackInput["sections"] = [
  { key: "report", title: "", options: { report: "profit_and_loss" } },
  { key: "report", title: "", options: { report: "balance_sheet" } },
  { key: "kpis", title: "", options: {} },
];

export function PacksHome({ org }: { org: string }) {
  const fm = useFormatMessage();
  const router = useRouter();
  const [items, setItems] = useState<PackDefinition[] | null | "failed">(null);
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setItems(null);
    const result = await packsApi.list(org);
    setItems(result.status === 200 ? result.body.results : "failed");
  }, [org]);

  useEffect(() => {
    void load();
  }, [load]);

  async function create(event: FormEvent) {
    event.preventDefault();
    if (!name.trim()) return;
    const result = await packsApi.create(org, {
      name: name.trim(),
      description: "",
      sections: STARTER_SECTIONS,
      options: { cover: true, contents: true, title: "", subtitle: "", branding: "practice" },
      default_params: { period: "last_financial_year", book: "accounting" },
    });
    if (result.status === 201) router.push(`/o/${org}/reports/packs/${result.body.id}`);
    else
      setError(
        fm(pm.actionFailed, {
          reason: String(
            result.body.detail ??
              (result.body as Record<string, unknown>).name ??
              fm(pm.unknownError),
          ),
        }),
      );
  }

  const state = (pack: PackDefinition) => {
    const run = pack.last_run;
    if (!run) return fm(pm.never);
    if (run.status === "failed") return fm(pb.statusFailed, { reason: run.error?.detail ?? "" });
    if (run.status !== "succeeded")
      return fm(run.status === "queued" ? pb.statusQueued : pb.statusRunning);
    return fm(pm.lastRun, {
      state: fm(run.state === "published" ? pb.statusPublished : pb.statusDraft),
    });
  };

  return (
    <div className="flex flex-col gap-6 p-6" data-packs-home="">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(pm.title)}</h1>
          <p className="max-w-3xl text-sm text-fg-muted">{fm(pm.intro)}</p>
        </div>
        <Link className="text-sm underline" href={`/o/${org}/reports/engagement-templates`}>
          {fm(pm.templates)}
        </Link>
      </header>
      <form onSubmit={create} className="flex flex-wrap items-end gap-3">
        <div className="flex flex-col gap-1">
          <label htmlFor="new-pack" className="text-sm font-medium">
            {fm(pm.newName)}
          </label>
          <Input
            id="new-pack"
            value={name}
            maxLength={120}
            onChange={(e) => setName(e.target.value)}
          />
        </div>
        <Button type="submit">{fm(pm.newPack)}</Button>
        {error ? (
          <p role="alert" className="text-sm text-fg-danger">
            {error}
          </p>
        ) : null}
      </form>
      {items === "failed" ? (
        <ErrorState title={fm(pm.failed)} retryLabel={fm(pm.retry)} onRetry={() => void load()} />
      ) : items === null ? (
        <Skeleton className="h-32" />
      ) : items.length === 0 ? (
        <p className="text-sm text-fg-muted">{fm(pm.empty)}</p>
      ) : (
        <ul className="flex flex-col gap-2" data-packs="">
          {items.map((pack) => (
            <li
              key={pack.id}
              className="flex items-center justify-between rounded-md border border-border px-4 py-3"
            >
              <Link
                href={`/o/${org}/reports/packs/${pack.id}`}
                aria-label={fm(pm.open, { name: pack.name })}
                className="font-semibold underline-offset-2 hover:underline"
              >
                {pack.name}
              </Link>
              <span className="text-sm text-fg-muted">{state(pack)}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
