import type { ReactNode } from "react";

/** FAQ accordion (Q-01-T11): native <details>, so it works without JavaScript and by keyboard. */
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
    <div>
      <h2 id={id} className="text-web-display-sm font-extrabold md:text-web-display-md">
        {title}
      </h2>
      <div className="mt-8 divide-y divide-web-rule border-y border-web-rule">
        {items.map((item) => (
          <details key={item.question} className="group py-1">
            <summary className="flex min-h-12 cursor-pointer list-none items-center justify-between gap-4 rounded-md px-1 text-lg font-semibold focus-visible:outline-2 focus-visible:outline-web-focus [&::-webkit-details-marker]:hidden">
              {item.question}
              <span aria-hidden="true" className="text-2xl leading-none group-open:rotate-45">
                {PLUS}
              </span>
            </summary>
            <div className="px-1 pt-1 pb-4 text-web-text-muted">{item.answer}</div>
          </details>
        ))}
      </div>
    </div>
  );
}

const PLUS = "+";
