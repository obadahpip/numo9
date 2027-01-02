"use client";

import { Rosette } from "@numo9/ui/craft";
import { useId, useMemo, useState } from "react";

import { defineMessages, useFormatMessage } from "@/i18n";

import type { CataloguePackage } from "../catalogue/types";
import { recommend, type RecommenderAnswers } from "./recommend";

const messages = defineMessages({
  title: {
    id: "web.recommender.title",
    defaultMessage: "Find my package",
    description: "Package recommender heading",
  },
  lead: {
    id: "web.recommender.lead",
    defaultMessage: "Answer three questions and we'll suggest a package from today's prices.",
    description: "Package recommender intro",
  },
  employees: {
    id: "web.recommender.employees",
    defaultMessage: "Do you pay employees?",
    description: "Recommender question 1 (payroll)",
  },
  stock: {
    id: "web.recommender.stock",
    defaultMessage: "Do you buy and sell goods you keep in stock?",
    description: "Recommender question 2 (inventory)",
  },
  salesTax: {
    id: "web.recommender.salesTax",
    defaultMessage: "Do you file GST/HST or QST returns?",
    description: "Recommender question 3 (tax)",
  },
  yes: { id: "web.recommender.yes", defaultMessage: "Yes", description: "Answer" },
  no: { id: "web.recommender.no", defaultMessage: "No", description: "Answer" },
  pending: {
    id: "web.recommender.pending",
    defaultMessage: "Answer all three to see a suggestion.",
    description: "Recommender result before every question is answered",
  },
  result: {
    id: "web.recommender.result",
    defaultMessage: "We suggest {package}.",
    description: "Recommender result; {package} is a package name",
  },
  resultBody: {
    id: "web.recommender.resultBody",
    defaultMessage: "It includes {products} — what you told us you need.",
    description: "Why the package is suggested; {products} is a list of product names",
  },
  partial: {
    id: "web.recommender.partial",
    defaultMessage:
      "No package includes {missing} yet. {package} is the closest — contact us about the rest.",
    description: "Recommender when no package covers every need",
  },
  closest: {
    id: "web.recommender.closest",
    defaultMessage:
      "{package} covers the most of what you need. Compare the features below for the rest.",
    description: "Recommender when needs are offered, but not all in one package",
  },
  seeCard: {
    id: "web.recommender.seeCard",
    defaultMessage: "See {package}",
    description: "Link from the suggestion to the package card",
  },
  none: {
    id: "web.recommender.none",
    defaultMessage: "No package is on sale right now. Contact us for current prices.",
    description: "Recommender when the catalogue has no priced package",
  },
});

type Answer = boolean | null;
const QUESTIONS = ["employees", "stock", "salesTax"] as const;

/**
 * Package recommender (Q-01-T13, [EXTRA] E11): three yes/no questions; the suggestion comes from
 * `recommend()` over the live packages, is announced politely and highlights the package card.
 */
export function Recommender({
  packages,
  productNames,
  locale,
  onSuggest,
}: {
  packages: CataloguePackage[];
  productNames: Record<string, string>;
  locale: string;
  onSuggest: (code: string | null) => void;
}) {
  const fm = useFormatMessage();
  const id = useId();
  const [answers, setAnswers] = useState<Record<(typeof QUESTIONS)[number], Answer>>({
    employees: null,
    stock: null,
    salesTax: null,
  });
  const complete = QUESTIONS.every((q) => answers[q] !== null);
  const suggestion = useMemo(
    () => (complete ? recommend(answers as RecommenderAnswers, packages) : null),
    [answers, complete, packages],
  );
  const list = new Intl.ListFormat(locale, { style: "long", type: "conjunction" });
  const pkg = suggestion ? packages.find((p) => p.code === suggestion.code) : undefined;

  const answer = (question: (typeof QUESTIONS)[number], value: boolean) => {
    const next = { ...answers, [question]: value };
    setAnswers(next);
    const done = QUESTIONS.every((q) => next[q] !== null);
    onSuggest(done ? (recommend(next as RecommenderAnswers, packages)?.code ?? null) : null);
  };

  return (
    <section
      aria-labelledby={`${id}-title`}
      data-testid="recommender"
      data-tone="sun"
      className="relative overflow-clip rounded-web-card bg-tone-tint p-6 md:p-9"
    >
      <Rosette className="-end-40 -bottom-80 size-[34rem] opacity-60" />
      <h2 id={`${id}-title`} className="site-title relative text-3xl">
        {fm(messages.title)}
      </h2>
      <p className="relative mt-2 text-lg">{fm(messages.lead)}</p>
      <div className="relative mt-6 grid gap-x-8 gap-y-5 md:grid-cols-3">
        {QUESTIONS.map((question) => (
          <fieldset key={question}>
            <legend className="text-lg leading-snug font-semibold">{fm(messages[question])}</legend>
            <div className="mt-2 flex gap-2">
              {[true, false].map((value) => (
                <label
                  key={String(value)}
                  className={`n9-press inline-flex min-h-12 min-w-22 cursor-pointer items-center justify-center rounded-md px-5 text-lg font-semibold has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-web-focus ${answers[question] === value ? "bg-web-sun inset-ring-2 inset-ring-web-text" : "bg-web-paper hover:bg-tone-note"}`}
                >
                  <input
                    type="radio"
                    name={`${id}-${question}`}
                    checked={answers[question] === value}
                    onChange={() => answer(question, value)}
                    className="sr-only"
                  />
                  {fm(value ? messages.yes : messages.no)}
                </label>
              ))}
            </div>
          </fieldset>
        ))}
      </div>
      <div
        aria-live="polite"
        data-testid="recommendation"
        className="relative mt-6 min-h-12 text-lg"
      >
        {!complete ? (
          <p className="text-web-text-muted">{fm(messages.pending)}</p>
        ) : !suggestion || !pkg ? (
          <p className="font-semibold">{fm(messages.none)}</p>
        ) : (
          <div className="n9-unmask rounded-2xl bg-web-paper p-5 md:p-6">
            <p className="site-title text-2xl">{fm(messages.result, { package: pkg.name })}</p>
            <p className="mt-1">
              {suggestion.covers
                ? fm(messages.resultBody, {
                    products: list.format(
                      suggestion.needs.map((code) => productNames[code] ?? code),
                    ),
                  })
                : suggestion.missing.length
                  ? fm(messages.partial, {
                      missing: list.format(
                        suggestion.missing.map((code) => productNames[code] ?? code),
                      ),
                      package: pkg.name,
                    })
                  : fm(messages.closest, { package: pkg.name })}
            </p>
            <a
              href={`#package-${pkg.code}`}
              className="mt-2 inline-flex min-h-11 items-center font-semibold underline"
            >
              {fm(messages.seeCard, { package: pkg.name })}
            </a>
          </div>
        )}
      </div>
    </section>
  );
}
