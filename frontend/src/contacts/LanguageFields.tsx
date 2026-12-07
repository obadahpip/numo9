"use client";

/**
 * Contact form › Language (X-02-T23): the contact's document language (automatic, English,
 * French, bilingual) and email language (same as documents, English, French). When the billing
 * address is in Quebec and the documents are not French, a hint suggests French with a one-click
 * "Use French" (Charter of the French language); the server applies the same rule to new
 * contacts when the organisation's toggle is on.
 */
import { Button, RadioGroup } from "@numo9/ui";

import { useFormatMessage } from "@/i18n";

import { lmsg } from "./languageMessages";

export type DocumentLanguage = "" | "en-ca" | "fr-ca" | "bilingual";
export type EmailLanguage = "" | "en-ca" | "fr-ca";

/** The suggestion shown under the choice: French for a Quebec billing address. */
export function quebecSuggestion(province: string, documentLanguage: DocumentLanguage): boolean {
  return (
    province.toUpperCase() === "QC" &&
    documentLanguage !== "fr-ca" &&
    documentLanguage !== "bilingual"
  );
}

export function LanguageFields({
  documentLanguage,
  emailLanguage,
  province,
  effective,
  onChange,
}: {
  documentLanguage: DocumentLanguage;
  emailLanguage: EmailLanguage;
  /** Province of the billing address in the form. */
  province: string;
  /** What "automatic" resolves to today (from the server), e.g. "fr-ca". */
  effective: string;
  onChange: (change: {
    document_language?: DocumentLanguage;
    email_language?: EmailLanguage;
  }) => void;
}) {
  const fm = useFormatMessage();
  return (
    <div className="grid gap-3 md:grid-cols-2" data-contact-language="">
      <div className="flex flex-col gap-1 text-sm" data-field="document_language">
        <span id="document-language">{fm(lmsg.documents)}</span>
        <RadioGroup
          aria-labelledby="document-language"
          value={documentLanguage || "auto"}
          onValueChange={(value) =>
            onChange({ document_language: (value === "auto" ? "" : value) as DocumentLanguage })
          }
          options={[
            {
              value: "auto",
              label: fm(lmsg.notChosen, { language: effective.startsWith("fr") ? "fr" : "en" }),
            },
            { value: "en-ca", label: fm(lmsg.english) },
            { value: "fr-ca", label: fm(lmsg.french) },
            { value: "bilingual", label: fm(lmsg.bilingual) },
          ]}
          className="flex flex-col gap-1"
        />
        {quebecSuggestion(province, documentLanguage) ? (
          <p
            className="flex flex-wrap items-center gap-2 text-xs text-fg-muted"
            role="note"
            data-quebec-hint=""
          >
            {fm(lmsg.quebecHint)}
            <Button
              size="sm"
              variant="secondary"
              onClick={() => onChange({ document_language: "fr-ca" })}
            >
              {fm(lmsg.useFrench)}
            </Button>
          </p>
        ) : null}
      </div>
      <div className="flex flex-col gap-1 text-sm" data-field="email_language">
        <span id="email-language">{fm(lmsg.emails)}</span>
        <RadioGroup
          aria-labelledby="email-language"
          value={emailLanguage || "same"}
          onValueChange={(value) =>
            onChange({ email_language: (value === "same" ? "" : value) as EmailLanguage })
          }
          options={[
            { value: "same", label: fm(lmsg.sameAsDocuments) },
            { value: "en-ca", label: fm(lmsg.english) },
            { value: "fr-ca", label: fm(lmsg.french) },
          ]}
          className="flex flex-col gap-1"
        />
      </div>
    </div>
  );
}
