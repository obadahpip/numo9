/**
 * The website's buttons (Q-01-T08, Z-03), apart from the page blocks of `ui.tsx`: a client component
 * that only needs a button takes nothing else with it to the browser (Q-01-T22).
 */
import Link from "next/link";
import type { ReactNode } from "react";

export type ButtonKind = "primary" | "secondary" | "sun";

const BUTTONS: Record<ButtonKind, string> = {
  primary: "bg-web-ink text-web-text-on-ink hover:bg-web-ink-hover",
  secondary: "text-web-text inset-ring-2 inset-ring-web-text hover:bg-tone-note",
  sun: "bg-web-sun text-web-text-on-sun hover:bg-web-sun-hover",
};

/** A link styled as a button (56 px tall); `data-cta` names it for the funnel analytics. */
export function ButtonLink({
  href,
  kind = "primary",
  children,
  cta,
  className = "",
}: {
  href: string;
  kind?: ButtonKind;
  children: ReactNode;
  cta?: string;
  className?: string;
}) {
  return (
    <Link href={href} data-cta={cta} className={`n9-site-button ${BUTTONS[kind]} ${className}`}>
      {children}
    </Link>
  );
}

/** The same look for a real button (client components). */
export const siteButton = (kind: ButtonKind = "primary") => `n9-site-button ${BUTTONS[kind]}`;
