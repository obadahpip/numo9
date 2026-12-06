/**
 * Pre-flight checklist (G-09-T29, [EXTRA] E2, wireframe G-09.2 marker 1): every check of the
 * pre-flight service in plain words (§3.5) with an icon and its severity named — never colour
 * alone. Warnings never disable the pay button; an error does (the server refuses it too).
 */
import { cn } from "@numo9/ui";

import { useFormatMessage } from "@/i18n";

import type { Check, Preflight } from "./api";
import { pm } from "./reviewMessages";

const ICON = { ok: "✓", info: "ℹ", warning: "⚠", error: "✕" } as const;
const TONE = {
  ok: "text-fg-success",
  info: "text-fg-info",
  warning: "text-fg-warning",
  error: "text-fg-danger",
} as const;
const WORD = {
  ok: pm.severityOk,
  info: pm.severityInfo,
  warning: pm.severityWarning,
  error: pm.severityError,
} as const;

export function PreflightChecklist({ preflight }: Readonly<{ preflight: Preflight }>) {
  const fm = useFormatMessage();
  return (
    <section
      aria-labelledby="preflight-heading"
      data-preflight={preflight.can_pay ? "ok" : "blocked"}
    >
      <h3 id="preflight-heading" className="mb-2 font-semibold text-fg">
        {fm(pm.preflightTitle)}
      </h3>
      <ul className="flex flex-col gap-2">
        {preflight.checks.map((check: Check) => (
          <li
            key={check.key}
            data-check={check.key}
            data-severity={check.severity}
            className="flex gap-2 text-sm"
          >
            <span aria-hidden="true" className={cn("w-4 shrink-0 font-bold", TONE[check.severity])}>
              {ICON[check.severity]}
            </span>
            <span>
              <span className="sr-only">{fm(WORD[check.severity])}</span>
              <span className="text-fg">{check.message}</span>
              {check.help ? <span className="block text-fg-muted">{check.help}</span> : null}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
