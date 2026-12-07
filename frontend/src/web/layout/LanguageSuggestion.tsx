"use client";

import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

import { defineMessages, useFormatMessage } from "@/i18n";

import { HREFLANG_OF, rememberLanguage, suggestLanguage, translatedHref } from "../languageChoice";
import { webPath, type WebSegment } from "../locale";

/** Written in the suggested language (one message, both languages), so the visitor can read it. */
const messages = defineMessages({
  label: {
    id: "web.languageSuggestion.label",
    defaultMessage: "{target, select, fr {Langue} other {Language}}",
    description: "Accessible name of the language suggestion banner, in the suggested language",
  },
  text: {
    id: "web.languageSuggestion.text",
    defaultMessage:
      "{target, select, fr {Ce site est aussi offert en français.} other {This site is also available in English.}}",
    description: "First-visit suggestion, in the suggested language",
  },
  go: {
    id: "web.languageSuggestion.go",
    defaultMessage:
      "{target, select, fr {Voir cette page en français} other {View this page in English}}",
    description: "Link to the same page in the suggested language",
  },
  stay: {
    id: "web.languageSuggestion.stay",
    defaultMessage: "{target, select, fr {Rester en anglais} other {Stay in French}}",
    description:
      "Dismisses the suggestion and keeps the page's language (in the suggested language)",
  },
});

/**
 * First-visit language suggestion (X-03-T09): when the browser's languages prefer the other
 * language and no language was chosen yet, a banner — in that language — offers the same page
 * there. It never redirects; "stay" and "go" both remember the choice (cookie) so it shows once.
 */
export function LanguageSuggestion({ segment }: { segment: WebSegment }) {
  const fm = useFormatMessage();
  const pathname = usePathname() ?? webPath(segment);
  const [target, setTarget] = useState<WebSegment | null>(null);
  useEffect(() => {
    setTarget(
      suggestLanguage({
        page: segment,
        languages: navigator.languages?.length ? navigator.languages : [navigator.language],
        cookies: document.cookie,
      }),
    );
  }, [segment]);
  if (target === null) return null;
  const lang = HREFLANG_OF[target];
  return (
    <aside
      aria-label={fm(messages.label, { target })}
      lang={lang}
      data-testid="language-suggestion"
      className="bg-web-sun text-web-text-on-sun"
    >
      <div className="mx-auto flex w-full max-w-web-container flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3 md:px-8">
        <p className="font-semibold">{fm(messages.text, { target })}</p>
        <a
          href={translatedHref(pathname, target)}
          hrefLang={lang}
          onClick={() => rememberLanguage(target)}
          className="inline-flex min-h-11 items-center font-bold underline focus-visible:outline-2 focus-visible:outline-offset-2"
        >
          {fm(messages.go, { target })}
        </a>
        <button
          type="button"
          onClick={() => {
            rememberLanguage(segment);
            setTarget(null);
          }}
          className="inline-flex min-h-11 items-center rounded-md px-2 underline focus-visible:outline-2 focus-visible:outline-offset-2"
        >
          {fm(messages.stay, { target })}
        </button>
      </div>
    </aside>
  );
}
