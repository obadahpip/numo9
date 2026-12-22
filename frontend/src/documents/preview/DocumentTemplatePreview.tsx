"use client";

/**
 * Settings › Document templates (X-02-T45): the invoice or statement template shown side by side
 * in English and French. The server renders the real template with Canadian sample data only:
 * a Toronto ON customer in English (HST) and a Montréal QC customer in French (TPS/TVQ). Each
 * PDF goes in a frame from a blob URL, because the API's responses can't be framed (no `sandbox`:
 * Chrome's PDF viewer doesn't open inside a sandboxed frame; a blob of our own PDF runs no script).
 */
import { RadioGroup } from "@numo9/ui";
import { useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { tpm } from "./messages";

type Kind = "invoice" | "statement";
const SAMPLES = [
  { sample: "toronto", language: "en" },
  { sample: "montreal", language: "fr" },
] as const;

export const previewUrl = (org: string, kind: Kind, sample: string) =>
  `/api/v1/o/${encodeURIComponent(org)}/documents/templates/preview?kind=${kind}&sample=${sample}`;

function Frame({
  org,
  kind,
  sample,
  language,
}: {
  org: string;
  kind: Kind;
  sample: string;
  language: "en" | "fr";
}) {
  const fm = useFormatMessage();
  const [url, setUrl] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let live = true;
    let made: string | null = null;
    setUrl(null);
    setFailed(false);
    fetch(previewUrl(org, kind, sample), { credentials: "same-origin" })
      .then(async (response) => {
        if (!response.ok) throw new Error(String(response.status));
        made = URL.createObjectURL(await response.blob());
        if (live) setUrl(made);
        else URL.revokeObjectURL(made);
      })
      .catch(() => live && setFailed(true));
    return () => {
      live = false;
      if (made) URL.revokeObjectURL(made);
    };
  }, [org, kind, sample]);
  return (
    <section className="flex flex-1 flex-col gap-2" data-sample={sample} lang={`${language}-CA`}>
      <h2 className="text-sm font-semibold">{fm(language === "fr" ? tpm.french : tpm.english)}</h2>
      {failed ? (
        <p role="alert" className="text-sm text-fg-danger">
          {fm(tpm.failed)}
        </p>
      ) : url ? (
        <iframe
          title={fm(tpm.frameTitle, { language, kind })}
          src={url}
          className="h-[80vh] w-full rounded-md border border-border"
        />
      ) : (
        <p role="status" className="text-sm text-fg-muted">
          {fm(tpm.loading)}
        </p>
      )}
    </section>
  );
}

export function DocumentTemplatePreview({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const ids = useId();
  const [kind, setKind] = useState<Kind>("invoice");
  return (
    <div className="flex flex-col gap-4" data-template-preview="">
      <h1 className="text-xl font-semibold text-fg">{fm(tpm.title)}</h1>
      <p className="max-w-3xl text-sm text-fg-muted">{fm(tpm.intro)}</p>
      <div className="flex flex-col gap-1 text-sm">
        <span id={`${ids}-kind`} className="font-medium">
          {fm(tpm.kind)}
        </span>
        <RadioGroup
          aria-labelledby={`${ids}-kind`}
          value={kind}
          onValueChange={(value) => setKind(value as Kind)}
          options={[
            { value: "invoice", label: fm(tpm.invoice) },
            { value: "statement", label: fm(tpm.statement) },
          ]}
          className="flex gap-4"
        />
      </div>
      <div className="flex flex-col gap-4 lg:flex-row">
        {SAMPLES.map(({ sample, language }) => (
          <Frame key={sample} org={org} kind={kind} sample={sample} language={language} />
        ))}
      </div>
    </div>
  );
}
