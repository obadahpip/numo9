"use client";

import { useFormatMessage } from "@/i18n";

import type { AppScope } from "./api";
import { d } from "./detailMessages";

/**
 * Every scope in plain language (Phase 8 §3.5): an eye for read, a pencil and the word *write*
 * for scopes that change data — nothing hidden behind "permissions".
 */
export function ScopeList({ scopes }: Readonly<{ scopes: AppScope[] }>) {
  const fm = useFormatMessage();
  return (
    <ul className="flex flex-col gap-3" data-scope-list="">
      {scopes.map((scope) => (
        <li key={scope.name} className="flex items-start gap-3" data-scope={scope.name}>
          <span
            aria-hidden
            className={
              scope.access === "write"
                ? "mt-0.5 inline-flex size-6 shrink-0 items-center justify-center rounded-full bg-surface-warning-subtle text-fg-warning"
                : "mt-0.5 inline-flex size-6 shrink-0 items-center justify-center rounded-full bg-surface-info-subtle text-fg-info"
            }
          >
            <svg
              viewBox="0 0 24 24"
              className="size-4"
              fill="none"
              stroke="currentColor"
              strokeWidth={1.8}
            >
              {scope.access === "write" ? (
                <path
                  d="M4 20h4L19 9l-4-4L4 16v4zM14 6l4 4"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              ) : (
                <path
                  d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zm10 3a3 3 0 100-6 3 3 0 000 6z"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              )}
            </svg>
          </span>
          <span className="text-sm">
            <span className="me-1 font-medium text-fg">{scope.label}</span>
            <span
              className={
                scope.access === "write"
                  ? "rounded-sm bg-surface-warning-subtle px-1 text-xs font-semibold text-fg-warning"
                  : "rounded-sm bg-surface-muted px-1 text-xs text-fg-muted"
              }
            >
              {fm(scope.access === "write" ? d.write : d.read)}
            </span>
            <span className="block text-fg-muted">{scope.description}</span>
          </span>
        </li>
      ))}
    </ul>
  );
}
