"use client";

/**
 * Document language in every document editor (X-02-T25): the LanguageChip (EN, FR, FR/EN) with
 * a "Change for this document" popover.
 *
 * - Draft (not issued): choose English, French or bilingual for this document only — the choice
 *   is frozen when the document is issued; "Use the contact's language" goes back to the rule.
 * - Issued: the language it was issued in, and its renditions ("Regenerate in other language",
 *   X-02-T24).
 * - Not saved yet, or a document that is never printed for the contact (a supplier bill): the
 *   contact's language, read-only.
 */
import { Button, LanguageChip, RadioGroup } from "@numo9/ui";
import { useCallback, useEffect, useState } from "react";

import { contactsApi } from "@/contacts/api";
import { useFormatMessage } from "@/i18n";

import { documentLanguageApi, type DocumentLanguageState, type DocumentRef } from "./api";
import { DocumentRenditions } from "./DocumentRenditions";
import { dlm } from "./messages";

type Choice = "en-ca" | "fr-ca" | "bilingual";

export function DocumentLanguageControl({
  org,
  documentRef,
  contactId,
  readOnly = false,
}: {
  org: string;
  /** The saved document (null while it is new). */
  documentRef: DocumentRef | null;
  /** The document's contact, for a new document or a read-only chip. */
  contactId?: string | null;
  readOnly?: boolean;
}) {
  const fm = useFormatMessage();
  const [state, setState] = useState<DocumentLanguageState | null>(null);
  const [choice, setChoice] = useState<Choice | "">("");
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState(false);
  const refKey = documentRef ? `${documentRef.side}/${documentRef.kind}/${documentRef.id}` : "";

  const load = useCallback(async () => {
    if (documentRef && !readOnly) {
      const result = await documentLanguageApi.get(documentRef);
      if (result.status === 200) {
        setState(result.body);
        return;
      }
    }
    if (contactId) {
      const result = await contactsApi.get(org, contactId);
      const effective = result.status === 200 ? result.body.document_language_effective : undefined;
      setState(
        effective
          ? {
              effective: { ...effective, secondary: effective.secondary ?? "" },
              issued: false,
              chosen: "",
            }
          : null,
      );
    } else {
      setState(null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- documentRef is keyed by refKey
  }, [org, refKey, contactId, readOnly]);

  useEffect(() => {
    void load();
  }, [load]);

  if (!state) return null;
  const { primary, secondary } = state.effective;
  const name = fm(dlm.languageName, {
    language: secondary
      ? primary === "fr-ca"
        ? "bilingualFr"
        : "bilingualEn"
      : primary.slice(0, 2),
  });
  const label = fm(dlm.chipLabel, { language: name });
  const editable = Boolean(documentRef) && !readOnly;

  const apply = async (value: Choice | "") => {
    if (!documentRef) return;
    setBusy(true);
    const result = await documentLanguageApi.set(documentRef, value);
    setBusy(false);
    if (result.status === 200 && "effective" in result.body) {
      setState(result.body);
      setStatus(fm(dlm.changed));
    } else {
      setStatus(fm(dlm.changeFailed));
    }
  };

  return (
    <span data-document-language="">
      <LanguageChip
        language={{ primary, secondary: secondary || null }}
        label={label}
        open={editable ? open : undefined}
        onOpenChange={editable ? setOpen : undefined}
      >
        {editable && documentRef ? (
          state.issued ? (
            <DocumentRenditions documentRef={documentRef} />
          ) : (
            <div className="flex flex-col gap-2 text-sm">
              <p className="font-semibold">{fm(dlm.changeForDocument)}</p>
              <p className="text-fg-muted">{fm(dlm.changeHint)}</p>
              <RadioGroup
                aria-label={fm(dlm.changeForDocument)}
                value={choice || state.chosen || ""}
                onValueChange={(value) => setChoice(value as Choice)}
                options={[
                  { value: "en-ca", label: fm(dlm.languageName, { language: "en" }) },
                  { value: "fr-ca", label: fm(dlm.languageName, { language: "fr" }) },
                  { value: "bilingual", label: fm(dlm.bilingual) },
                ]}
                className="flex flex-col gap-1"
              />
              <div className="flex flex-wrap gap-2">
                <Button
                  size="sm"
                  variant="primary"
                  disabled={busy || !choice}
                  onClick={() => void apply(choice)}
                >
                  {fm(dlm.apply)}
                </Button>
                {state.chosen ? (
                  <Button size="sm" variant="ghost" disabled={busy} onClick={() => void apply("")}>
                    {fm(dlm.useContact)}
                  </Button>
                ) : null}
              </div>
              {status ? (
                <p role="status" className="text-fg">
                  {status}
                </p>
              ) : null}
            </div>
          )
        ) : undefined}
      </LanguageChip>
    </span>
  );
}
