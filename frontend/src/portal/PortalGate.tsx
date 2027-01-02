"use client";

/**
 * The portal's explicit gate panel (O-05-T14; gaps 6 / 14 / 41): a section whose product isn't in
 * the organisation's package shows this **in place** — the URL unchanged, never a redirect — with
 * the product, the packages that include it, the current package and "Compare packages". Fed by
 * the API's 402 body (`entitlement.feature_not_in_package`) or a gated KPI tile.
 */
import { ExplainPanel } from "@numo9/ui";
import Link from "next/link";

import { useFormatMessage } from "@/i18n";

import type { GateBody } from "./api";
import { pq } from "./gateMessages";
import { portalHref } from "./nav";
import { usePortal } from "./PortalShell";

export const COMPARE_HREF = "/pricing";

export function PortalGate({ gate, headingLevel = 2 }: { gate: GateBody; headingLevel?: 1 | 2 }) {
  const fm = useFormatMessage();
  const { org, session } = usePortal();
  const product = gate.product_name ?? gate.product;
  const packages = (gate.packages ?? []).map((p) => p.name).join(", ");
  const current = session.state.package_name;
  const body = !product
    ? ""
    : packages && current
      ? fm(pq.bodyPackages, { product, packages, current })
      : packages
        ? fm(pq.bodyNoCurrent, { product, packages })
        : fm(pq.bodyProduct, { product });
  return (
    <div data-portal-gate={gate.product ?? ""}>
      <ExplainPanel
        kind="gated"
        headingLevel={headingLevel}
        title={product ? fm(pq.title, { product }) : fm(pq.titleUnknown)}
        body={body}
        actions={[
          <a
            key="compare"
            href={COMPARE_HREF}
            className="n9-press inline-flex min-h-touch-target items-center rounded-[0.8125rem] border border-border px-3 text-sm font-medium bg-surface hover:border-tone-line hover:bg-surface-muted"
          >
            {fm(pq.compare)}
          </a>,
          <Link
            key="account"
            href={portalHref(org, "account")}
            className="inline-flex min-h-touch-target items-center px-3 text-sm underline"
          >
            {fm(pq.yourPackage)}
          </Link>,
        ]}
      />
    </div>
  );
}
