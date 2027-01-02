/**
 * Website building blocks (Q-01-T08/T09, Z-03) on the web tokens (Q-01-T02): sections on the four
 * light surfaces, page heroes in the tone of the page, notes with a paper, button-style links and
 * the closing band. Server components.
 */
import { Rosette, type Tone } from "@numo9/ui/server-safe";
import { Fragment, type ReactNode } from "react";

export { ButtonLink } from "./button";

export type Surface = "wash" | "paper" | "mist" | "sun";

const SURFACES: Record<Surface, string> = {
  wash: "bg-tone-wash text-web-text",
  paper: "bg-web-paper text-web-text",
  mist: "bg-web-mist text-web-text",
  sun: "n9-sun-band",
};

export function Section({
  surface = "paper",
  children,
  className = "",
  labelledBy,
  testId,
  engraved = false,
}: {
  surface?: Surface;
  children: ReactNode;
  className?: string;
  labelledBy?: string;
  testId?: string;
  /** The engraving stands in the free half of the section (a form, a short text). */
  engraved?: boolean;
}) {
  return (
    <section
      aria-labelledby={labelledBy}
      data-testid={testId}
      data-tone={surface === "sun" ? "sun" : undefined}
      className={`relative overflow-clip ${SURFACES[surface]}`}
    >
      {engraved ? (
        <Rosette className="-end-72 top-1/2 size-[72rem] -translate-y-1/2 max-lg:opacity-40" />
      ) : null}
      <div
        className={`n9-site-in py-[var(--n9-web-space-section-sm)] lg:py-[var(--n9-web-space-section-lg)] ${className}`}
      >
        {children}
      </div>
    </section>
  );
}

/** Between two words of a heading. */
const SPACE = " ";

/** A heading that comes up from under its own line, word by word, so it wraps in any language. */
export function RisingTitle({ text }: { text: string }) {
  return text.split(SPACE).map((word, index) => (
    <span key={index}>
      {index > 0 ? SPACE : null}
      <span className="n9-site-mask">
        <span>{word}</span>
      </span>
    </span>
  ));
}

/** A heading that never breaks inside a word such as "30-day". */
function Words({ children }: { children: ReactNode }) {
  if (typeof children !== "string" || !children.includes("-")) return children;
  return children.split(SPACE).map((word, index) => (
    <Fragment key={index}>
      {index > 0 ? SPACE : null}
      {word.includes("-") ? <span className="whitespace-nowrap">{word}</span> : word}
    </Fragment>
  ));
}

/**
 * The top of a page: a band in the tone of the page with its title, one paragraph and what to do
 * next; beside it, `aside` — usually a <Specimen> — stands in the band and over its lower edge.
 */
export function PageHero({
  id,
  testId,
  tone,
  title,
  lead,
  children,
  aside,
  before,
}: {
  id: string;
  testId?: string;
  tone?: Tone;
  title: ReactNode;
  lead?: ReactNode;
  children?: ReactNode;
  aside?: ReactNode;
  /** Above the title: a way back, the kind of page. */
  before?: ReactNode;
}) {
  return (
    <section
      aria-labelledby={id}
      data-testid={testId}
      data-tone={tone}
      data-foot={aside ? "true" : undefined}
      className="n9-site-hero overflow-clip text-web-text"
    >
      {aside ? null : <Rosette className="-end-64 -top-80 size-[64rem] max-md:opacity-50" />}
      <div
        className={`n9-site-in grid items-end gap-x-16 gap-y-12 pt-10 md:pt-14 ${aside ? "pb-10 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] lg:pb-0" : "pb-14 md:pb-20"}`}
      >
        <div className={aside ? "lg:pt-6 lg:pb-44" : undefined}>
          {before ? <div className="mb-4">{before}</div> : null}
          <h1
            id={id}
            className="site-title max-w-[18ch] text-web-display-sm md:text-web-display-md xl:text-web-display-lg"
          >
            {typeof title === "string" ? <RisingTitle text={title} /> : title}
          </h1>
          {lead ? <p className="mt-6 max-w-[36rem] text-web-lead text-pretty">{lead}</p> : null}
          {children ? <div className="mt-8">{children}</div> : null}
        </div>
        {aside}
      </div>
    </section>
  );
}

/** A toned note with the paper of what the page is about. Decoration: the text beside it says it. */
export function Specimen({
  tone,
  children,
  className = "",
}: {
  tone?: Tone;
  children: ReactNode;
  className?: string;
}) {
  return (
    <div aria-hidden="true" data-tone={tone} className={`n9-specimen ${className}`}>
      <Rosette />
      <div className="n9-specimen-paper">{children}</div>
    </div>
  );
}

/** Heading of a section. */
export function SectionTitle({
  id,
  children,
  className = "",
}: {
  id?: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <h2
      id={id}
      className={`site-title max-w-[22ch] text-web-display-sm md:text-web-display-md ${className}`}
    >
      <Words>{children}</Words>
    </h2>
  );
}

/** A short line over a heading: what kind of page this is. */
export function Eyebrow({ children }: { children: ReactNode }) {
  return <p className="text-web-eyebrow font-semibold text-web-text-muted">{children}</p>;
}

/** Closing call to action: one big yellow note with a heading, one line and one button. */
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
    <Section labelledBy={id}>
      <div
        data-tone="sun"
        className="n9-sun-band relative flex flex-col gap-8 overflow-clip rounded-[1.75rem] px-7 py-12 md:flex-row md:items-center md:justify-between md:px-14 md:py-20"
      >
        <Rosette className="-end-40 -top-56 size-[52rem]" />
        <div className="relative">
          <h2
            id={id}
            className="site-title max-w-[16ch] text-web-display-sm md:text-web-display-md xl:text-web-display-lg"
          >
            <Words>{title}</Words>
          </h2>
          <p className="mt-4 max-w-[34rem] text-web-lead">{body}</p>
        </div>
        <div className="relative shrink-0">{action}</div>
      </div>
    </Section>
  );
}
