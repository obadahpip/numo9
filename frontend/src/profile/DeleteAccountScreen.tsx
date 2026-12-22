"use client";

/**
 * Profile › Delete my account (Y-04-T08) — the web page the Google Play listing gives as the
 * account-deletion URL (and the App Store review notes): the same request as the app's Settings ›
 * Delete my account (Y-02-T44). It says what happens (support confirms it is the person, deletes
 * the account and personal information within 30 days; records an organisation must keep by law
 * stay with it), takes an optional reason and sends `POST /api/v1/support/account-deletion` — a
 * support ticket and a confirmation email. An open request is shown instead of the form.
 * Signed-in page: a visitor who isn't signed in is sent to sign in first (AppShell).
 */
import { Button, ErrorState, LoadingRegion, SkeletonText } from "@numo9/ui";
import { useEffect, useId, useState } from "react";

import { apiRequest } from "@/auth/client";
import { defineMessages, useFormatMessage } from "@/i18n";

export const ACCOUNT_DELETION_URL = "/api/v1/support/account-deletion";

const m = defineMessages({
  title: {
    id: "profile.deleteAccount.title",
    defaultMessage: "Delete your Numo9 account",
    description: "Page heading (Profile › Delete my account)",
  },
  what: {
    id: "profile.deleteAccount.what",
    defaultMessage:
      "Our support team confirms the request is really yours, then deletes your account and your personal information within 30 days. You get an email now and when it's done.",
    description: "What happens after the request",
  },
  kept: {
    id: "profile.deleteAccount.kept",
    defaultMessage:
      "Records an organisation must keep by law (for example its accounting and payroll records) stay with that organisation.",
    description: "What is not deleted",
  },
  reason: {
    id: "profile.deleteAccount.reason",
    defaultMessage: "Why are you leaving? (optional)",
    description: "Label of the optional reason field",
  },
  request: {
    id: "profile.deleteAccount.request",
    defaultMessage: "Request account deletion",
    description: "Submit button",
  },
  sending: {
    id: "profile.deleteAccount.sending",
    defaultMessage: "Sending…",
    description: "Submit button while sending",
  },
  sent: {
    id: "profile.deleteAccount.sent",
    defaultMessage:
      "Request #{number} received on {date}. We sent a confirmation to {email}; support will contact you there.",
    description: "After the request (or when one is open)",
  },
  failed: {
    id: "profile.deleteAccount.failed",
    defaultMessage: "Your request couldn't be sent. Verify your connection and try again.",
    description: "Error after submitting",
  },
  loadFailed: {
    id: "profile.deleteAccount.loadFailed",
    defaultMessage: "This page couldn't be loaded.",
    description: "Error loading the page",
  },
  retry: {
    id: "profile.deleteAccount.retry",
    defaultMessage: "Try again",
    description: "Retry button",
  },
  loading: {
    id: "profile.deleteAccount.loading",
    defaultMessage: "Loading",
    description: "Loading region label",
  },
});

interface DeletionRequest {
  id: string;
  number: number;
  status: string;
  reported_at: string;
  email: string;
}

export function DeleteAccountScreen() {
  const fm = useFormatMessage();
  const headingId = useId();
  const reasonId = useId();
  const [state, setState] = useState<"loading" | "error" | "ready">("loading");
  const [open, setOpen] = useState<DeletionRequest | null>(null);
  const [reason, setReason] = useState("");
  const [status, setStatus] = useState<"idle" | "sending" | "failed">("idle");

  const load = async () => {
    setState("loading");
    const result = await apiRequest<DeletionRequest>(ACCOUNT_DELETION_URL);
    if (result.status === 200) setOpen(result.body);
    else if (result.status !== 404) {
      setState("error");
      return;
    }
    setState("ready");
  };

  useEffect(() => {
    void load();
  }, []);

  const send = async () => {
    setStatus("sending");
    const result = await apiRequest<DeletionRequest>(ACCOUNT_DELETION_URL, {
      method: "POST",
      body: { reason, context: { route: "/account/delete" } },
    });
    if (result.status !== 200 && result.status !== 201) {
      setStatus("failed");
      return;
    }
    setOpen(result.body);
    setStatus("idle");
  };

  return (
    <main className="mx-auto grid max-w-2xl gap-6 p-6">
      <header className="grid gap-2">
        <h1 id={headingId} className="text-2xl font-semibold tracking-tight text-fg">
          {fm(m.title)}
        </h1>
      </header>
      {state === "loading" ? (
        <LoadingRegion label={fm(m.loading)}>
          <SkeletonText lines={3} />
        </LoadingRegion>
      ) : state === "error" ? (
        <ErrorState title={fm(m.loadFailed)} retryLabel={fm(m.retry)} onRetry={() => void load()} />
      ) : open ? (
        <p role="status" className="rounded-lg border border-border p-4">
          {fm(m.sent, {
            number: open.number,
            date: open.reported_at.slice(0, 10),
            email: open.email,
          })}
        </p>
      ) : (
        <form
          className="grid gap-4"
          aria-labelledby={headingId}
          onSubmit={(event) => {
            event.preventDefault();
            void send();
          }}
        >
          <p>{fm(m.what)}</p>
          <p>{fm(m.kept)}</p>
          <label htmlFor={reasonId} className="font-medium">
            {fm(m.reason)}
          </label>
          <textarea
            id={reasonId}
            className="min-h-24 rounded-md border border-border p-2"
            maxLength={2000}
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
          <div>
            <Button type="submit" variant="danger" disabled={status === "sending"}>
              {status === "sending" ? fm(m.sending) : fm(m.request)}
            </Button>
          </div>
          {status === "failed" ? (
            <p role="alert" className="text-sm font-medium text-fg-danger">
              {fm(m.failed)}
            </p>
          ) : null}
        </form>
      )}
    </main>
  );
}
