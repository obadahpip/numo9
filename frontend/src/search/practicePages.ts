/**
 * Practice pages in global search (A-09 registry for the practice context; O-01-T15): typing a
 * page's name or one of its keywords in the "Go to…" dialog (Ctrl/⌘+K on practice pages) lists
 * the page before the organisations; Enter opens it. Later practice deliverables (engagements,
 * O-02) add their entry here. Matching ignores case and accents; every typed word must start a
 * word of the label or a keyword (English and French keywords both count).
 */
import { normaliseForSearch } from "@numo9/ui";

import { defineMessages, type FormatMessage, type MessageDescriptor } from "@/i18n";
import { practiceServicesUrl } from "@/routing/routes";

const labels = defineMessages({
  services: {
    id: "palette.practicePages.services",
    defaultMessage: "Services",
    description: "Global search result: the practice's service catalogue (O-01)",
  },
  servicesHint: {
    id: "palette.practicePages.servicesHint",
    defaultMessage: "Practice page — service catalogue and prices",
    description: "Under the Services result in global search",
  },
});

export interface PracticePage {
  id: string;
  label: MessageDescriptor;
  hint: MessageDescriptor;
  /** Extra words that find the page (English and French). */
  keywords: string[];
  href: (practice: string) => string;
}

export const PRACTICE_PAGES: PracticePage[] = [
  {
    id: "practice-services",
    label: labels.services,
    hint: labels.servicesHint,
    keywords: ["service", "services", "catalogue", "catalog", "prices", "price", "prix", "tarifs"],
    href: practiceServicesUrl,
  },
];

export interface PracticePageResult {
  id: string;
  label: string;
  hint: string;
  href: string;
}

/** The practice pages matching `query` (none for an empty query). */
export function matchPracticePages(
  t: FormatMessage,
  practice: string,
  query: string,
): PracticePageResult[] {
  const words = normaliseForSearch(query).split(/\s+/).filter(Boolean);
  if (!words.length) return [];
  return PRACTICE_PAGES.filter((page) => {
    const vocabulary = normaliseForSearch(`${t(page.label)} ${page.keywords.join(" ")}`).split(
      /\s+/,
    );
    return words.every((word) => vocabulary.some((known) => known.startsWith(word)));
  }).map((page) => ({
    id: page.id,
    label: t(page.label),
    hint: t(page.hint),
    href: page.href(practice),
  }));
}
