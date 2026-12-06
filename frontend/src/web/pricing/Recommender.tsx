"use client";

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
      className="rounded-web-card border-2 border-web-text bg-web-sun-soft p-6 md:p-8"
    >
      <h2 id={`${id}-title`} className="text-2xl font-extrabold">
        {fm(messages.title)}
      </h2>
      <p className="mt-2 text-web-text-muted">{fm(messages.lead)}</p>
      <div className="mt-5 grid gap-4 md:grid-cols-3">
        {QUESTIONS.map((question) => (
          <fieldset key={question}>
            <legend className="font-semibold">{fm(messages[question])}</legend>
            <div className="mt-2 flex gap-2">
              {[true, false].map((value) => (
                <label
                  key={String(value)}
                  className={`inline-flex min-h-11 min-w-20 cursor-pointer items-center justify-center rounded-full border-2 px-4 font-semibold has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-web-focus ${answers[question] === value ? "border-web-text bg-web-ink text-web-text-on-ink" : "border-web-text bg-web-paper"}`}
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
      <div aria-live="polite" data-testid="recommendation" className="mt-5 min-h-12">
        {!complete ? (
          <p className="text-web-text-muted">{fm(messages.pending)}</p>
        ) : !suggestion || !pkg ? (
          <p className="font-semibold">{fm(messages.none)}</p>
        ) : (
          <div className="rounded-lg bg-web-ink p-4 text-web-text-on-ink">
            <p className="text-lg font-bold text-web-accent-on-ink">
              {fm(messages.result, { package: pkg.name })}
            </p>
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
              className="mt-2 inline-flex min-h-11 items-center font-semibold text-web-text-on-ink underline focus-visible:outline-2 focus-visible:outline-web-focus-on-ink"
            >
              {fm(messages.seeCard, { package: pkg.name })}
            </a>
          </div>
        )}
      </div>
    </section>
  );
}
