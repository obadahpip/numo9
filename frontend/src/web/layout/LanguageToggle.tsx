"use client";

import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

import { defineMessages, useFormatMessage } from "@/i18n";

import { HREFLANG_OF, rememberLanguage, translatedHref } from "../languageChoice";
import { switchLocalePath, webPath, type WebSegment } from "../locale";

const messages = defineMessages({
  otherLanguage: {
    id: "web.nav.otherLanguage",
    defaultMessage: "{segment, select, fr {Français} other {English}}",
    description: "Locale switch link text: the name of the other language, in that language",
  },
});

/**
 * The language toggle (X-03-T09) of the header, the phone menu and the footer: a link to the
 * same page in the other language — its translated equivalent from the page's hreflang
 * alternates (articles keep their own slug per language), else the localised slug map — named in
 * that language. Following it remembers the choice (cookie), which then wins over the browser's
 * Accept-Language.
 */
export function LanguageToggle({
  segment,
  className,
}: {
  segment: WebSegment;
  className?: string;
}) {
  const fm = useFormatMessage();
  const pathname = usePathname() ?? webPath(segment);
  const other: WebSegment = segment === "en" ? "fr" : "en";
  const [href, setHref] = useState(() => switchLocalePath(pathname, other));
  useEffect(() => {
    setHref(translatedHref(pathname, other));
  }, [pathname, other]);
  return (
    <a
      href={href}
      hrefLang={HREFLANG_OF[other]}
      lang={HREFLANG_OF[other]}
      data-testid="language-toggle"
      onClick={() => rememberLanguage(other)}
      className={className}
    >
      {fm(messages.otherLanguage, { segment: other })}
    </a>
  );
}
