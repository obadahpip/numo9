"use client";

/**
 * Explicit gated states of the portal shop (P-03-T11, wireframe p03-622 frames 5–6) — every one
 * says what is going on and what to do; none redirects or silently hides Buy:
 * - `NotOnboarded` — the practice can't take online payments yet: its services stay visible, each
 *   card says "Contact your accountant to buy";
 * - `CannotBuy` — the person may see the shop but not buy (no `purchases.practice_services.buy`);
 * - `BillsNoticePanel` — what happens in the organisation's books: no bill when turned off in
 *   Settings, or when the package has no Accounting (with "See packages");
 * - `ShopRefused` — 403 (no permission to see the shop) or 402 (the feature isn't in the package:
 *   the shared locked panel).
 */
import { useFormatMessage } from "@/i18n";
import { orgModuleUrl } from "@/routing/routes";

import type { BillsNotice } from "./api";
import { g } from "./gateMessages";

const PANEL = "rounded-md border p-3 text-sm";

export function NotOnboarded({ practice }: Readonly<{ practice: string }>) {
  const t = useFormatMessage();
  return (
    <div
      role="note"
      className={`${PANEL} border-warning bg-warning-subtle`}
      data-gate="not-onboarded"
    >
      <p className="font-semibold">{t(g.notOnboardedTitle)}</p>
      <p>{t(g.notOnboardedBody, { practice })}</p>
    </div>
  );
}

export function CannotBuy() {
  const t = useFormatMessage();
  return (
    <p role="note" className={`${PANEL} border-border bg-surface-muted`} data-gate="cannot-buy">
      {t(g.cannotBuy)}
    </p>
  );
}

export function BillsNoticePanel({ org, notice }: Readonly<{ org: string; notice: BillsNotice }>) {
  const t = useFormatMessage();
  if (notice === "recorded") {
    return <p className="text-sm text-fg-muted">{t(g.billsRecorded)}</p>;
  }
  if (notice === "disabled") {
    return (
      <p
        role="note"
        className={`${PANEL} border-border bg-surface-muted`}
        data-gate="bills-disabled"
      >
        {t(g.billsDisabled)}
      </p>
    );
  }
  return (
    <div
      role="note"
      className={`${PANEL} border-warning bg-warning-subtle`}
      data-gate="no-accounting"
    >
      <p>{t(g.noAccounting)}</p>
      <a className="font-semibold underline" href={orgModuleUrl(org, "settings/package-features")}>
        {t(g.seePackages)}
      </a>
    </div>
  );
}

export function ShopRefused({ status }: Readonly<{ status: number }>) {
  const t = useFormatMessage();
  return (
    <div
      role="alert"
      className={`${PANEL} border-border bg-surface-muted`}
      data-gate={`refused-${status}`}
    >
      <p className="font-semibold">
        {status === 402 ? t(g.notInPackageTitle) : t(g.forbiddenTitle)}
      </p>
      <p>{status === 402 ? t(g.notInPackageBody) : t(g.forbiddenBody)}</p>
    </div>
  );
}
