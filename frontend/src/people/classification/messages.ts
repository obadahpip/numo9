import { defineMessages } from "@/i18n";

/** The classification questionnaire (N-11-T09, wireframe n11-460). Questions, guidance and the
 * disclaimer come from the API in the person's language (N-11-T11 copy). */
export const cqm = defineMessages({
  title: {
    id: "people.classification.title",
    defaultMessage: "Worker classification — {name}",
    description: "Page heading of the classification questionnaire; name = the worker",
  },
  loading: {
    id: "people.classification.loading",
    defaultMessage: "Loading the classification…",
    description: "Loading state",
  },
  failed: {
    id: "people.classification.failed",
    defaultMessage: "The classification couldn't be loaded.",
    description: "Error state",
  },
  retry: { id: "people.classification.retry", defaultMessage: "Try again", description: "Button" },
  back: {
    id: "people.classification.backToProfile",
    defaultMessage: "Back to the profile",
    description: "Link back to the worker's profile",
  },
  disclaimer: {
    id: "people.classification.disclaimerLabel",
    defaultMessage: "Not legal or tax advice",
    description: "Accessible name of the always-visible disclaimer banner",
  },
  start: {
    id: "people.classification.start",
    defaultMessage: "Start the questionnaire",
    description: "Button: starts a draft assessment",
  },
  startIntro: {
    id: "people.classification.startIntro",
    defaultMessage:
      "Answer {count} questions about how {name} works for you. Your answers are saved as you go; a suggestion appears when every factor has an answer.",
    description: "Text before a draft exists; count = number of questions",
  },
  setVersion: {
    id: "people.classification.setVersion",
    defaultMessage: "{name}, version {version}",
    description: "Factor set name and version",
  },
  factors: {
    id: "people.classification.factors",
    defaultMessage: "Factors",
    description: "Accessible name of the factors rail",
  },
  factorProgress: {
    id: "people.classification.factorProgress",
    defaultMessage: "{answered} of {total}",
    description: "Answered questions of a factor in the rail",
  },
  factorItem: {
    id: "people.classification.factorItem",
    defaultMessage: "{state, select, done {✓} partial {●} other {○}} {title}",
    description: "A factor in the rail: icon for all / some / no answers, then its title",
  },
  factorDone: {
    id: "people.classification.factorDone",
    defaultMessage: "{title}, {answered} of {total} answered",
    description: "Accessible name of a factor in the rail",
  },
  progress: {
    id: "people.classification.progress",
    defaultMessage: "Questions answered: {answered} of {total}.",
    description: "Progress bar name and live text (never conveyed by the bar alone)",
  },
  saved: {
    id: "people.classification.saved",
    defaultMessage: "Draft saved.",
    description: "Live status after an answer is saved",
  },
  saveFailed: {
    id: "people.classification.saveFailed",
    defaultMessage: "The answer couldn't be saved. Try again.",
    description: "Live status when saving an answer failed",
  },
  factorHeading: {
    id: "people.classification.factorHeading",
    defaultMessage: "Factor {position} of {count}: {title}",
    description: "Heading of the current factor card",
  },
  quebec: {
    id: "people.classification.quebec",
    defaultMessage: "Québec:",
    description: "Label of the Québec Civil Code note",
  },
  answer: {
    id: "people.classification.answer",
    defaultMessage: "{answer, select, yes {Yes} no {No} not_sure {Not sure} other {{answer}}}",
    description: "Answer choice",
  },
  pointsTo: {
    id: "people.classification.pointsTo",
    defaultMessage:
      "{side, select, employee {— points to employee} contractor {— points to contractor} other {— counts for neither}}",
    description: "What an answer points to, shown next to Yes / No",
  },
  keys: {
    id: "people.classification.keys",
    defaultMessage: "Keys: 1 Yes · 2 No · 3 Not sure · Enter next factor",
    description: "Keyboard hint under the questions",
  },
  note: {
    id: "people.classification.note",
    defaultMessage: "Note (optional)",
    description: "Label of an answer's note",
  },
  clear: {
    id: "people.classification.clear",
    defaultMessage: "Clear answer",
    description: "Button: removes an answer",
  },
  evidence: {
    id: "people.classification.evidence",
    defaultMessage: "Evidence ({count})",
    description: "Evidence files of an answer",
  },
  attach: {
    id: "people.classification.attach",
    defaultMessage: "Attach evidence",
    description: "Button: upload a file as evidence for the answer",
  },
  attachFor: {
    id: "people.classification.attachFor",
    defaultMessage: "Attach evidence for: {question}",
    description: "Accessible name of the file input of a question",
  },
  attachNeedsAnswer: {
    id: "people.classification.attachNeedsAnswer",
    defaultMessage: "Answer the question first, then attach evidence.",
    description: "Why the attach button is disabled",
  },
  uploading: {
    id: "people.classification.uploading",
    defaultMessage: "Uploading {name}…",
    description: "Live status while a file uploads",
  },
  attached: {
    id: "people.classification.attached",
    defaultMessage: "{name} attached.",
    description: "Live status after evidence was attached",
  },
  attachFailed: {
    id: "people.classification.attachFailed",
    defaultMessage: "{name} couldn't be attached.",
    description: "Live status when attaching failed",
  },
  previous: {
    id: "people.classification.previous",
    defaultMessage: "Previous factor",
    description: "Button",
  },
  next: { id: "people.classification.next", defaultMessage: "Next factor", description: "Button" },
  meter: {
    id: "people.classification.meter",
    defaultMessage: "Leaning so far",
    description: "Heading of the leaning meter",
  },
  points: {
    id: "people.classification.points",
    defaultMessage: "Employee {employee} points · Contractor {contractor} points",
    description: "Points per side so far",
  },
  threshold: {
    id: "people.classification.threshold",
    defaultMessage: "A side needs {percent} of the points for a leaning suggestion.",
    description: "The factor set's threshold",
  },
  outcome: {
    id: "people.classification.outcome",
    defaultMessage:
      "{outcome, select, employee_leaning {✓ Employee-leaning} contractor_leaning {✓ Contractor-leaning} other {? Inconclusive}}",
    description: "Suggestion chip (icon + word)",
  },
  review: {
    id: "people.classification.review",
    defaultMessage: "Review and decide",
    description: "Button: go to the determination once every factor has an answer",
  },
  locked: {
    id: "people.classification.locked",
    defaultMessage:
      "This assessment is determined: its answers can't change. Reassess to start a new one.",
    description: "Notice on a determined assessment",
  },
});
