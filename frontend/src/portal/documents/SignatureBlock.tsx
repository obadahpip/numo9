"use client";

/**
 * Signing an engagement letter in the portal (O-05-T12, wireframe o05-643), on the O-02 flow:
 * the letter's facts and fingerprint, the PDF and its text, the **consent text** with its
 * checkbox, the **typed name** (as on the account) and Sign — for an Owner; everyone else reads
 * it with a view-only note. Once signed: the **evidence summary** (signer, time, IP, browser,
 * fingerprint, consent) and the certificate; the engagement is engaged.
 */
import { Button, Checkbox, ErrorState, formatDateTime, Skeleton, type AppLocale } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useState, type FormEvent } from "react";

import { filesApi } from "@/files/api";
import { useFormatMessage } from "@/i18n";

import { failureText, portalApi, type PortalLetter } from "../api";
import { portalHref } from "../nav";
import { usePortal } from "../PortalShell";
import { pg } from "./signMessages";

function Evidence({ letter }: { letter: PortalLetter }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const { org } = usePortal();
  const rows: [string, string][] = [
    [fm(pg.evSigner), letter.signer ? `${letter.signer.name} <${letter.signer.email}>` : ""],
    [fm(pg.evWhen), letter.signed_at ? formatDateTime(letter.signed_at, { locale }) : ""],
    [fm(pg.evIp), letter.signer_ip ?? ""],
    [fm(pg.evBrowser), letter.signer_user_agent],
    [fm(pg.evFingerprint), letter.sha256],
    [fm(pg.evConsent), letter.consent],
  ];
  return (
    <section aria-labelledby="signature-evidence" className="flex flex-col gap-2" data-evidence="">
      <h2 id="signature-evidence" className="text-lg font-semibold">
        {fm(pg.evidence)}
      </h2>
      <dl className="grid gap-x-4 gap-y-1 text-sm md:grid-cols-[max-content_1fr]">
        {rows.map(([label, value]) => (
          <div key={label} className="contents">
            <dt className="font-medium text-fg-muted">{label}</dt>
            <dd className="break-all">{value}</dd>
          </div>
        ))}
      </dl>
      {letter.certificate ? (
        <Button
          className="min-h-touch-target self-start"
          onClick={() =>
            void filesApi
              .signedUrl(org, letter.certificate ?? "", "file", true)
              .then((answer) => answer.status === 200 && window.location.assign(answer.body.url))
          }
        >
          {fm(pg.certificate)}
        </Button>
      ) : null}
    </section>
  );
}

export function SignatureBlock({ id }: { id: string }) {
  const fm = useFormatMessage();
  const { org, session, reload } = usePortal();
  const formId = useId();
  const [letter, setLetter] = useState<PortalLetter | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "failed">("loading");
  const [consent, setConsent] = useState(false);
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    void portalApi.signature(org, id).then((answer) => {
      if (answer.status !== 200) return setState("failed");
      setLetter(answer.body);
      setState("ready");
    });
  }, [org, id]);
  useEffect(load, [load]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    const answer = await portalApi.sign(org, id, { consent, typed_name: typed });
    setBusy(false);
    if (answer.status === 200) {
      setLetter(answer.body);
      reload();
      return;
    }
    setError(failureText(answer.body) ?? fm(pg.loadFailed));
  }

  const back = (
    <Link href={portalHref(org, "documents")} className="text-sm underline">
      {fm(pg.back)}
    </Link>
  );
  if (state === "failed") {
    return (
      <div className="flex flex-col gap-3">
        {back}
        <ErrorState title={fm(pg.loadFailed)} retryLabel={fm(pg.retry)} onRetry={load} />
      </div>
    );
  }
  if (letter === null) {
    return (
      <div aria-busy="true">
        <p role="status" className="sr-only">
          {fm(pg.loading)}
        </p>
        <Skeleton className="h-48 w-full" />
      </div>
    );
  }
  const signed = letter.status === "signed";
  const pending = letter.status === "sent";
  return (
    <div className="flex max-w-3xl flex-col gap-4" data-signature={letter.status}>
      {back}
      <header className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">
          {fm(signed ? pg.signedTitle : pg.title)}
        </h1>
        <p className="font-semibold">{letter.engagement.title}</p>
        <p className="text-sm text-fg-muted">
          {fm(pg.facts, {
            practice: letter.engagement.practice,
            number: letter.engagement.number,
            version: letter.version,
          })}
        </p>
        <p className="break-all text-xs text-fg-muted">
          {fm(pg.fingerprint, { sha: letter.sha256 })}
        </p>
      </header>
      {letter.document ? (
        <Button
          className="min-h-touch-target self-start"
          onClick={() =>
            void filesApi
              .signedUrl(org, letter.document ?? "", "file", true)
              .then((answer) => answer.status === 200 && window.location.assign(answer.body.url))
          }
        >
          {fm(pg.openPdf)}
        </Button>
      ) : null}
      <details className="rounded-md border border-border p-3">
        <summary className="min-h-touch-target cursor-pointer">{fm(pg.showText)}</summary>
        <p className="mt-2 whitespace-pre-wrap text-sm">{letter.text}</p>
      </details>
      {signed ? (
        <>
          <p role="status" className="rounded-md bg-surface-success-subtle p-3">
            {fm(pg.engaged)}
          </p>
          <Evidence letter={letter} />
        </>
      ) : !pending ? (
        <p role="note">{fm(pg.notPending)}</p>
      ) : letter.may_sign ? (
        <form
          onSubmit={(event) => void submit(event)}
          className="flex flex-col gap-3 rounded-lg border border-border-strong p-4"
          aria-describedby={error ? `${formId}-error` : undefined}
        >
          <fieldset className="flex flex-col gap-2">
            <legend className="font-semibold">{fm(pg.consent)}</legend>
            <Checkbox
              checked={consent}
              onCheckedChange={(value) => setConsent(value === true)}
              label={letter.consent}
            />
          </fieldset>
          <label htmlFor={`${formId}-name`} className="text-sm font-medium">
            {fm(pg.typedName)}
          </label>
          <input
            id={`${formId}-name`}
            value={typed}
            autoComplete="name"
            onChange={(event) => setTyped(event.target.value)}
            aria-describedby={`${formId}-help`}
            className="min-h-touch-target rounded-md border border-border-strong px-2"
          />
          <p id={`${formId}-help`} className="text-xs text-fg-muted">
            {fm(pg.typedNameHelp, { name: session.person.name })}
          </p>
          {error ? (
            <p id={`${formId}-error`} role="alert" className="text-sm text-fg-danger">
              {error}
            </p>
          ) : null}
          <Button
            type="submit"
            variant="primary"
            className="min-h-touch-target self-start"
            disabled={busy || !consent || !typed.trim()}
          >
            {fm(busy ? pg.signing : pg.sign)}
          </Button>
        </form>
      ) : (
        <p role="note" className="text-sm text-fg-muted">
          {fm(pg.ownerOnly)}
        </p>
      )}
    </div>
  );
}
