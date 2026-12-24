"use client";

/**
 * The shared "your role doesn't include this" panel for practice pages (`/p/:practice/…`): shown
 * when the practice API answers 403, with the API's own sentence — never a skeleton that keeps
 * loading or "couldn't be loaded — Try again" (a retry can't work).
 */
import { ExplainPanel } from "@numo9/ui";

import { defineMessages, useFormatMessage } from "@/i18n";
import { xm } from "@/settings/users-roles/messages";

const messages = defineMessages({
  body: {
    id: "permissions.practiceDenied.body",
    defaultMessage:
      "Your role in this practice doesn't include this page. Ask a practice admin if you need it.",
    description: "Permission panel of a practice page when the API gives no sentence of its own",
  },
});

/** The refusal sentence of a 403 body (`detail`), when it has one. */
export function refusalDetail(body: unknown): string | undefined {
  const detail = (body as { detail?: unknown } | null)?.detail;
  return typeof detail === "string" && detail ? detail : undefined;
}

export function PracticeDenied({ detail }: { detail?: string }) {
  const fm = useFormatMessage();
  return (
    <ExplainPanel
      kind="permission"
      headingLevel={1}
      title={fm(xm.title)}
      body={detail ?? fm(messages.body)}
      actions={[]}
    />
  );
}
