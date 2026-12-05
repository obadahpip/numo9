"use client";

/**
 * Export and Send to working paper (K-10-T08, wireframe K-10.3 markers 6–7): the Export menu —
 * PDF (Letter working paper), Excel / Google Sheets (totals as formulas), CSV — downloads
 * `reports/adjusted-trial-balance/export` for the screen's period and book: the same rows and
 * totals as the screen. Send to working paper hands the run to the L-03 working-paper templates
 * (`reports/adjusted-tb/working-paper`); until L-03 registers its target the button is disabled
 * with "Working paper templates are coming soon".
 */
import { Button, Dialog, Select } from "@numo9/ui";
import { useState } from "react";

import { apiRequest } from "@/auth/client";
import { useFormatMessage } from "@/i18n";

import { EXPORT_FILES, exportUrl } from "../api";
import { exportLabels, runner } from "../messages";
import { refusalText } from "./AdjustmentDrawer";
import type { AdjustedTrialBalance, Refusal, TbBook } from "./api";
import { adj, wp } from "./messages";

interface Options {
  available: boolean;
  templates: { key: string; name: string }[];
}

interface Made {
  id: string;
  name: string;
  url: string;
}

const paperUrl = (org: string) =>
  `/api/v1/o/${encodeURIComponent(org)}/reports/adjusted-tb/working-paper`;

export const workingPaperApi = {
  options: (org: string) => apiRequest<Options>(paperUrl(org)),
  send: (
    org: string,
    body: { date_from: string; date_to: string; book: TbBook; template: string | null },
  ) => apiRequest<Made & Refusal>(paperUrl(org), { method: "POST", body }),
};

export function WorkingPaperActions({
  org,
  body,
  params,
}: {
  org: string;
  body: AdjustedTrialBalance;
  params: { date_from: string; date_to: string; book: TbBook };
}) {
  const fm = useFormatMessage();
  const [open, setOpen] = useState(false);
  const [options, setOptions] = useState<Options | null>(null);
  const [template, setTemplate] = useState<string>("");
  const [made, setMade] = useState<Made | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const query = { date_from: body.date_from, date_to: body.date_to, book: body.book };

  async function openDialog() {
    setOpen(true);
    setMade(null);
    setError(null);
    const result = await workingPaperApi.options(org);
    if (result.status === 200) {
      setOptions(result.body);
      setTemplate(result.body.templates[0]?.key ?? "");
    }
  }

  async function send() {
    setBusy(true);
    setError(null);
    const result = await workingPaperApi.send(org, { ...params, template: template || null });
    setBusy(false);
    if (result.status === 201) setMade(result.body);
    else setError(fm(adj.actionFailed, { reason: refusalText(result.body, fm(adj.unknownError)) }));
  }

  return (
    <>
      <details className="relative" data-export-menu="">
        <summary className="inline-flex h-10 cursor-pointer list-none items-center rounded-md border border-border-strong bg-surface px-4 text-sm font-semibold text-fg hover:bg-surface-muted">
          {fm(runner.export)}
        </summary>
        <ul className="absolute end-0 z-30 mt-1 flex min-w-72 flex-col rounded-md border border-border bg-surface p-1 shadow-elevation-2">
          {EXPORT_FILES.map((file) => (
            <li key={file}>
              <a
                href={exportUrl(org, body.export_report, query, file)}
                download
                data-export={file}
                className="block rounded px-3 py-2 text-sm text-fg hover:bg-surface-muted"
              >
                {fm(exportLabels[file]!)}
              </a>
            </li>
          ))}
        </ul>
      </details>
      <span className="inline-flex flex-col">
        <Button
          variant="secondary"
          disabled={!body.working_paper.available}
          aria-describedby={body.working_paper.available ? undefined : "working-paper-soon"}
          onClick={() => void openDialog()}
        >
          {fm(wp.send)}
        </Button>
        {body.working_paper.available ? null : (
          <span id="working-paper-soon" className="text-xs text-fg-muted">
            {fm(wp.soon)}
          </span>
        )}
      </span>
      <Dialog
        open={open}
        onOpenChange={setOpen}
        title={fm(wp.title)}
        closeLabel={fm(adj.close)}
        footer={
          made ? (
            <Button onClick={() => setOpen(false)}>{fm(adj.close)}</Button>
          ) : (
            <>
              <Button variant="secondary" onClick={() => setOpen(false)}>
                {fm(adj.cancel)}
              </Button>
              <Button disabled={busy || !options?.available} onClick={() => void send()}>
                {fm(wp.create)}
              </Button>
            </>
          )
        }
      >
        <p className="text-sm">{fm(wp.body)}</p>
        {options?.templates.length ? (
          <div className="mt-3 flex flex-col gap-1">
            <span id="working-paper-template" className="text-sm font-medium">
              {fm(wp.template)}
            </span>
            <Select
              aria-labelledby="working-paper-template"
              value={template}
              options={options.templates.map((t) => ({ value: t.key, label: t.name }))}
              onValueChange={setTemplate}
            />
          </div>
        ) : null}
        {made ? (
          <p role="status" className="mt-3 text-sm">
            <a className="underline" href={made.url}>
              {fm(wp.made, { name: made.name })}
            </a>
          </p>
        ) : null}
        {error ? (
          <p role="alert" className="mt-3 text-sm text-fg-danger">
            {error}
          </p>
        ) : null}
      </Dialog>
    </>
  );
}
