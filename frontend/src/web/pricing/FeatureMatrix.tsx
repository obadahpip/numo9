"use client";

import { useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import type { FeatureMatrix as Matrix, MatrixRow } from "../catalogue/types";
import { WebIcon } from "../icons";
import { pricingMessages as m } from "./messages";

/** Shown (aria-hidden) where a package doesn't include a feature. */
const DASH = "—";

/** Matrix rows grouped by product, in the matrix's product order (only products with features). */
export function groupRows(matrix: Matrix): { code: string; name: string; rows: MatrixRow[] }[] {
  const groups = new Map<string, { code: string; name: string; rows: MatrixRow[] }>();
  for (const product of matrix.products) {
    groups.set(product.code, { code: product.code, name: product.name, rows: [] });
  }
  for (const row of matrix.features) {
    const group = groups.get(row.product) ?? {
      code: row.product,
      name: row.product_name,
      rows: [],
    };
    group.rows.push(row);
    groups.set(row.product, group);
  }
  return [...groups.values()].filter((g) => g.rows.length > 0);
}

/**
 * The full feature matrix (Q-01-T11): exactly the in-app matrix from the public catalogue
 * (gap-61) — every feature key once, grouped by product, a column per package. Groups expand and
 * collapse (buttons with aria-expanded; the first group starts open); the header row stays in
 * view while scrolling (sticky). Marks carry screen-reader text ("Included in Growth").
 */
export function FeatureMatrix({ matrix }: { matrix: Matrix }) {
  const fm = useFormatMessage();
  const groups = groupRows(matrix);
  const [open, setOpen] = useState<Set<string>>(
    () => new Set(groups.slice(0, 1).map((g) => g.code)),
  );
  const baseId = useId();
  const toggle = (code: string) =>
    setOpen((current) => {
      const next = new Set(current);
      if (next.has(code)) next.delete(code);
      else next.add(code);
      return next;
    });
  const packages = matrix.packages;
  const allOpen = open.size === groups.length;
  return (
    <div>
      <div className="mb-3 flex justify-end">
        <button
          type="button"
          onClick={() => setOpen(allOpen ? new Set() : new Set(groups.map((g) => g.code)))}
          className="min-h-11 rounded-md px-3 text-sm font-semibold text-web-link underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-web-focus"
        >
          {fm(allOpen ? m.collapseAll : m.expandAll)}
        </button>
      </div>
      <table
        data-testid="feature-matrix"
        className="w-full border-separate border-spacing-0 text-sm"
      >
        <caption className="sr-only">{fm(m.matrixTitle)}</caption>
        <thead>
          <tr>
            <th
              scope="col"
              className="sticky top-0 z-10 rounded-ss-lg bg-web-ink px-3 py-3 text-start font-bold text-web-text-on-ink"
            >
              {fm(m.feature)}
            </th>
            {packages.map((pkg, i) => (
              <th
                key={pkg.code}
                scope="col"
                className={`sticky top-0 z-10 w-[18%] bg-web-ink px-2 py-3 text-center font-bold text-web-accent-on-ink ${i === packages.length - 1 ? "rounded-se-lg" : ""}`}
              >
                {pkg.name}
              </th>
            ))}
          </tr>
        </thead>
        {groups.map((group) => {
          const expanded = open.has(group.code);
          const bodyId = `${baseId}-${group.code}`;
          return (
            <tbody key={group.code} data-group={group.code}>
              <tr>
                <th
                  scope="colgroup"
                  colSpan={packages.length + 1}
                  className="border-b border-web-rule bg-web-mist p-0 text-start"
                >
                  <button
                    type="button"
                    aria-expanded={expanded}
                    aria-controls={group.rows.map((_, i) => `${bodyId}-${i}`).join(" ")}
                    onClick={() => toggle(group.code)}
                    className="flex min-h-11 w-full items-center gap-2 px-3 text-start font-bold focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-web-focus"
                  >
                    <svg
                      aria-hidden="true"
                      width="12"
                      height="12"
                      viewBox="0 0 12 12"
                      className={expanded ? "rotate-90" : ""}
                    >
                      <path
                        d="M4.5 2.5 8 6l-3.5 3.5"
                        fill="none"
                        stroke="currentColor"
                        strokeWidth="1.5"
                        strokeLinecap="round"
                      />
                    </svg>
                    {group.name}
                    <span className="font-normal text-web-text-muted">
                      {fm(m.featureCount, { count: group.rows.length })}
                    </span>
                  </button>
                </th>
              </tr>
              {group.rows.map((row, index) => (
                <tr
                  key={row.key}
                  id={`${bodyId}-${index}`}
                  hidden={!expanded}
                  data-feature={row.key}
                >
                  <th
                    scope="row"
                    className="border-b border-web-rule px-3 py-2.5 text-start font-normal"
                  >
                    {row.description}
                    {row.is_read_only ? (
                      <span className="ms-2 rounded bg-web-mist px-1.5 py-0.5 text-xs text-web-text-muted">
                        {fm(m.readOnly)}
                      </span>
                    ) : null}
                  </th>
                  {packages.map((pkg) => {
                    const yes = row.packages.includes(pkg.code);
                    return (
                      <td
                        key={pkg.code}
                        className="border-b border-web-rule px-2 py-2.5 text-center"
                        data-included={yes ? "yes" : "no"}
                      >
                        {yes ? (
                          <WebIcon name="check" size={18} className="inline-block" />
                        ) : (
                          <span aria-hidden="true" className="text-web-text-muted">
                            {DASH}
                          </span>
                        )}
                        <span className="sr-only">
                          {fm(yes ? m.included : m.notIncluded, { package: pkg.name })}
                        </span>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          );
        })}
      </table>
    </div>
  );
}
