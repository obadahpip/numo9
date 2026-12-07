"use client";

/**
 * The "view as client" notice (O-05-T16): while practice staff view the portal as the client,
 * a notice under the header says it is read-only, that changes are blocked and that the view is
 * audited, with "Exit the client view" (ends it, back to the organisation's app).
 */
import { BUTTON_BASE } from "@numo9/ui";

import { useFormatMessage } from "@/i18n";

import { portalApi, type PortalSession } from "./api";
import { pw } from "./viewAsMessages";

export function ViewAsNotice({ session }: { session: PortalSession }) {
  const fm = useFormatMessage();
  if (!session.view_as) return null;
  const org = session.organisation.id;
  const text = fm(pw.notice, { practice: session.view_as.practice ?? "" });
  return (
    <div
      role="region"
      aria-label={text}
      data-view-as=""
      className="border-b border-border-strong bg-surface-inverse text-fg-inverse"
    >
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-3 px-4 py-2">
        <p className="flex-1 text-sm font-medium">{text}</p>
        <button
          type="button"
          className={`${BUTTON_BASE} min-h-touch-target border border-border-inverse px-3 text-sm`}
          onClick={() =>
            void portalApi.viewAsStop(org).then(() => window.location.assign(`/o/${org}/home`))
          }
        >
          {fm(pw.exit)}
        </button>
      </div>
    </div>
  );
}
