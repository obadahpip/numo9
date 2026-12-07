/**
 * Practice pages in global search (A-09 registry for the practice context; O-01-T15): typing a
 * page's name or one of its keywords in the "Go to…" dialog (Ctrl/⌘+K on practice pages) lists
 * the page before the organisations; Enter opens it. Later practice deliverables (engagements,
 * O-02; document requests, O-03; tasks, O-06) add their entry here. Matching ignores case and accents; every typed word must start a
 * word of the label or a keyword (English and French keywords both count).
 */
import { normaliseForSearch } from "@numo9/ui";

import { defineMessages, type FormatMessage, type MessageDescriptor } from "@/i18n";
import {
  practiceDeadlinesUrl,
  practiceEngagementsUrl,
  practiceRequestsUrl,
  practiceServicesUrl,
  practiceTasksUrl,
} from "@/routing/routes";

const labels = defineMessages({
  services: {
    id: "palette.practicePages.services",
    defaultMessage: "Services",
    description: "Global search result: the practice's service catalogue (O-01)",
  },
  engagements: {
    id: "palette.practicePages.engagements",
    defaultMessage: "Engagements",
    description: "Global search result: the practice's engagements board (O-02)",
  },
  engagementsHint: {
    id: "palette.practicePages.engagementsHint",
    defaultMessage: "Practice page — engagements board and list · g e",
    description: "Under the Engagements result in global search",
  },
  requests: {
    id: "palette.practicePages.requests",
    defaultMessage: "Document requests",
    description: "Global search result: the practice's document requests (O-03)",
  },
  requestsHint: {
    id: "palette.practicePages.requestsHint",
    defaultMessage: "Practice page — checklists of documents sent to clients · g r",
    description: "Under the Document requests result in global search",
  },
  deadlines: {
    id: "palette.practicePages.deadlines",
    defaultMessage: "Deadlines",
    description: "Global search result: the practice's deadline calendar (O-04)",
  },
  deadlinesHint: {
    id: "palette.practicePages.deadlinesHint",
    defaultMessage: "Practice page — every client's filing and payment due dates",
    description: "Under the Deadlines result in global search",
  },
  tasks: {
    id: "palette.practicePages.tasks",
    defaultMessage: "Tasks",
    description: "Global search result: the practice's staff task board (O-06)",
  },
  tasksHint: {
    id: "palette.practicePages.tasksHint",
    defaultMessage: "Practice page — staff task board, list and workload · g t",
    description: "Under the Tasks result in global search",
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
  {
    id: "practice-engagements",
    label: labels.engagements,
    hint: labels.engagementsHint,
    keywords: ["engagement", "engagements", "pipeline", "board", "letters", "mandat", "mandats"],
    href: practiceEngagementsUrl,
  },
  {
    id: "practice-requests",
    label: labels.requests,
    hint: labels.requestsHint,
    keywords: [
      "request",
      "requests",
      "documents",
      "checklist",
      "uploads",
      "demande",
      "demandes",
      "pièces",
    ],
    href: practiceRequestsUrl,
  },
  {
    id: "practice-deadlines",
    label: labels.deadlines,
    hint: labels.deadlinesHint,
    keywords: [
      "deadline",
      "deadlines",
      "calendar",
      "due",
      "ical",
      "échéance",
      "échéances",
      "calendrier",
    ],
    href: practiceDeadlinesUrl,
  },
  {
    id: "practice-tasks",
    label: labels.tasks,
    hint: labels.tasksHint,
    keywords: ["task", "tasks", "todo", "to-do", "workload", "tâche", "tâches", "travail"],
    href: practiceTasksUrl,
  },
];

/** Two-key "go to" shortcuts of the practice pages (O-02-T17): `g` then the letter. */
export const PRACTICE_GO_KEYS: Record<string, (practice: string) => string> = {
  e: practiceEngagementsUrl,
  r: practiceRequestsUrl,
  t: practiceTasksUrl,
};

/** How long after `g` the second key counts. */
export const GO_SEQUENCE_MS = 1500;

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
