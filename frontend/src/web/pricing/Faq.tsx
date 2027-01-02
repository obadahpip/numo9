import type { ReactNode } from "react";

/**
 * FAQ (Q-01-T11, Z-03): native <details>, so it works without JavaScript and by keyboard. The
 * answer grows under its question, and the plus turns into a minus.
 */
export function Faq({
  id,
  title,
  items,
}: {
  id: string;
  title: string;
  items: { question: string; answer: ReactNode }[];
}) {
  return (
    <div className="grid gap-x-16 gap-y-8 lg:grid-cols-[1fr_1.7fr]">
      <h2 id={id} className="site-title text-web-display-sm md:text-web-display-md">
        {title}
      </h2>
      <div data-tone="sun" className="n9-faq divide-y divide-web-rule border-y border-web-rule">
        {items.map((item) => (
          <details key={item.question}>
            <summary className="flex min-h-18 cursor-pointer list-none items-center justify-between gap-5 rounded-md py-3 text-xl font-semibold [&::-webkit-details-marker]:hidden">
              {item.question}
              <span aria-hidden="true" className="n9-faq-sign" />
            </summary>
            <div className="max-w-[60ch] pb-6 text-lg leading-relaxed text-web-text-muted">
              {item.answer}
            </div>
          </details>
        ))}
      </div>
    </div>
  );
}
