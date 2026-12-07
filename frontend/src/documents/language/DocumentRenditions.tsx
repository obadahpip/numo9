"use client";

/**
 * Renditions of an issued document (X-02-T24): the issue language ("As issued", what every
 * re-print uses) and the copies made with "Regenerate in other language", each with its PDF;
 * buttons to regenerate in the other language or bilingual. The original is never replaced.
 */
import { Badge, Button } from "@numo9/ui";
import { useCallback, useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import {
  regenerateChoices,
  renditionsApi,
  type DocumentRef,
  type RegenerateLanguage,
  type Rendition,
} from "./api";
import { dlm } from "./messages";

export function languageKey(r: Pick<Rendition, "language" | "bilingual">): string {
  const fr = r.language === "fr-ca";
  if (r.bilingual) return fr ? "bilingualFr" : "bilingualEn";
  return fr ? "fr" : "en";
}

/** fr / en / bilingual — the select key of the "regenerate" messages. */
export function choiceKey(r: Pick<Rendition, "language" | "bilingual">): string {
  return r.bilingual ? "bilingual" : r.language.slice(0, 2);
}

export function DocumentRenditions({ documentRef }: { documentRef: DocumentRef }) {
  const fm = useFormatMessage();
  const [rows, setRows] = useState<Rendition[] | null>(null);
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  const { org, side, kind, id, revision } = documentRef;

  const load = useCallback(async () => {
    const result = await renditionsApi.list({ org, side, kind, id, revision });
    setRows(result.status === 200 ? result.body.results : []);
  }, [org, side, kind, id, revision]);

  useEffect(() => {
    void load();
  }, [load]);

  if (rows === null) return null;
  const original = rows.find((r) => r.original);
  if (!original) {
    return (
      <p className="text-sm text-fg-muted" data-renditions="none">
        {fm(dlm.notIssued)}
      </p>
    );
  }

  const regenerate = async (language: RegenerateLanguage) => {
    setBusy(true);
    const result = await renditionsApi.regenerate(documentRef, language);
    setBusy(false);
    if (result.status === 201 && "rendition" in result.body) {
      setStatus(fm(dlm.regenerateDone, { language: choiceKey(result.body) }));
      await load();
    } else {
      setStatus(fm(dlm.regenerateFailed));
    }
  };

  return (
    <section
      className="flex flex-col gap-2"
      aria-labelledby={`renditions-${id}`}
      data-renditions=""
    >
      <h3 id={`renditions-${id}`} className="text-sm font-semibold text-fg">
        {fm(dlm.renditions)}
      </h3>
      <ul className="flex flex-col gap-1">
        {rows.map((r) => (
          <li
            key={`${r.revision}-${r.rendition}`}
            className="flex flex-wrap items-center gap-2 text-sm"
          >
            <span>{fm(dlm.languageName, { language: languageKey(r) })}</span>
            <Badge tone={r.original ? "neutral" : "info"}>
              {fm(r.original ? dlm.original : dlm.regenerated)}
            </Badge>
            <a
              className="underline"
              href={renditionsApi.pdfUrl(documentRef, r.rendition)}
              target="_blank"
              rel="noreferrer"
            >
              {fm(dlm.openPdf)}
            </a>
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap gap-2">
        {regenerateChoices(original).map((language) => (
          <Button
            key={language}
            size="sm"
            variant="secondary"
            disabled={busy}
            onClick={() => void regenerate(language)}
          >
            {fm(dlm.regenerateIn, {
              language: language === "bilingual" ? "bilingual" : language.slice(0, 2),
            })}
          </Button>
        ))}
      </div>
      {status ? (
        <p role="status" className="text-sm text-fg">
          {status}
        </p>
      ) : null}
    </section>
  );
}
