/**
 * Website building blocks (Q-01-T08/T09) on the web tokens (Q-01-T02): sections on the four
 * surfaces, the eyebrow label, button-style links and the CTA band. Server components.
 */
import Link from "next/link";
import type { ReactNode } from "react";

export type Surface = "ink" | "paper" | "mist" | "sun";

const SURFACES: Record<Surface, string> = {
  ink: "bg-web-ink text-web-text-on-ink",
  paper: "bg-web-paper text-web-text",
  mist: "bg-web-mist text-web-text",
  sun: "bg-web-sun text-web-text-on-sun",
};

export function Section({
  surface = "paper",
  children,
  className = "",
  labelledBy,
  testId,
}: {
  surface?: Surface;
  children: ReactNode;
  className?: string;
  labelledBy?: string;
  testId?: string;
}) {
  return (
    <section aria-labelledby={labelledBy} data-testid={testId} className={SURFACES[surface]}>
      <div
        className={`mx-auto w-full max-w-web-container px-5 py-[var(--n9-web-space-section-sm)] md:px-8 lg:py-[var(--n9-web-space-section-lg)] ${className}`}
      >
        {children}
      </div>
    </section>
  );
}

export function Eyebrow({ children, onInk = false }: { children: ReactNode; onInk?: boolean }) {
  return (
    <p
      className={`text-web-eyebrow font-bold tracking-[0.08em] uppercase ${onInk ? "text-web-accent-on-ink" : "text-web-text-muted"}`}
    >
      {children}
    </p>
  );
}

const focus = {
  light: "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-web-focus",
  ink: "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-web-focus-on-ink",
};

export type ButtonKind = "primary" | "secondaryOnInk" | "secondary" | "inkOnSun";

const BUTTONS: Record<ButtonKind, string> = {
  primary: `bg-web-sun text-web-text-on-sun hover:bg-web-sun-hover ${focus.ink}`,
  secondaryOnInk: `border-2 border-web-rule-on-ink text-web-text-on-ink hover:border-web-accent-on-ink ${focus.ink}`,
  secondary: `border-2 border-web-text text-web-text hover:bg-web-mist ${focus.light}`,
  inkOnSun: `bg-web-ink text-web-text-on-ink hover:bg-web-ink-raised ${focus.light}`,
};

/** A link styled as a button (≥ 48 px tall); `data-cta` names it for the funnel analytics. */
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
    <Link
      href={href}
      data-cta={cta}
      className={`inline-flex min-h-12 items-center justify-center rounded-[10px] px-6 text-base font-bold ${BUTTONS[kind]} ${className}`}
    >
      {children}
    </Link>
  );
}

/** Yellow call-to-action band: heading, one line, one button. */
export function CtaBand({
  id,
  title,
  body,
  action,
}: {
  id: string;
  title: string;
  body: string;
  action: ReactNode;
}) {
  return (
    <Section surface="paper" labelledBy={id}>
      <div className="flex flex-col gap-6 rounded-web-card bg-web-sun p-8 text-web-text-on-sun md:flex-row md:items-center md:justify-between md:p-12">
        <div>
          <h2 id={id} className="text-web-display-sm font-extrabold md:text-web-display-md">
            {title}
          </h2>
          <p className="mt-2 text-lg text-web-text-on-sun-muted">{body}</p>
        </div>
        <div className="shrink-0">{action}</div>
      </div>
    </Section>
  );
}
