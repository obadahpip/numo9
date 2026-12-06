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

/** The determination card and history timeline (N-11-T10, wireframe n11-461). */
export const cdm = defineMessages({
  title: {
    id: "people.classification.determination.title",
    defaultMessage: "Determination",
    description: "Heading of the determination card",
  },
  suggestion: {
    id: "people.classification.determination.suggestion",
    defaultMessage: "Suggestion from the answers",
    description: "Heading of the suggestion part",
  },
  suggestionMeta: {
    id: "people.classification.determination.suggestionMeta",
    defaultMessage:
      "Factor set version {version} · {answered} of {total} answered · employee {employee} : contractor {contractor} points · threshold {percent}",
    description: "Details under the suggestion chip",
  },
  why: {
    id: "people.classification.determination.why",
    defaultMessage: "Why",
    description: "Heading of the list of answers that counted",
  },
  whySide: {
    id: "people.classification.determination.whySide",
    defaultMessage:
      "{side, select, employee {→ employee} contractor {→ contractor} other {→ neither}} ({points} points)",
    description: "Side and points of one answer in the why list",
  },
  decision: {
    id: "people.classification.determination.decision",
    defaultMessage: "Your determination",
    description: "Legend of the outcome choice",
  },
  outcome: {
    id: "people.classification.determination.outcome",
    defaultMessage:
      "{outcome, select, employee {Employee} contractor {Contractor} other {{outcome}}}",
    description: "Outcome choice / chip text",
  },
  effective: {
    id: "people.classification.determination.effective",
    defaultMessage: "Effective date",
    description: "Label of the effective date",
  },
  effectiveHelp: {
    id: "people.classification.determination.effectiveHelp",
    defaultMessage: "Not before the hire date or the latest determination.",
    description: "Help under the effective date",
  },
  reason: {
    id: "people.classification.determination.reason",
    defaultMessage: "Reason (required)",
    description: "Label of the reason",
  },
  reasonRequired: {
    id: "people.classification.determination.reasonRequired",
    defaultMessage: "Give the reason: it is kept with the determination.",
    description: "Inline error when the reason is empty",
  },
  differs: {
    id: "people.classification.determination.differs",
    defaultMessage:
      "Review: your choice differs from the suggestion. That's allowed — the reason is kept in the history.",
    description: "Amber warning when the choice differs from the suggestion",
  },
  cancel: {
    id: "people.classification.determination.cancel",
    defaultMessage: "Cancel",
    description: "Button",
  },
  confirm: {
    id: "people.classification.determination.confirm",
    defaultMessage: "Confirm determination",
    description: "Button",
  },
  confirming: {
    id: "people.classification.determination.confirming",
    defaultMessage: "Saving…",
    description: "Button while saving",
  },
  failed: {
    id: "people.classification.determination.failed",
    defaultMessage: "The determination couldn't be saved. Review the fields marked below.",
    description: "Error summary",
  },
  forbidden: {
    id: "people.classification.determination.forbidden",
    defaultMessage: "You can't record determinations. Ask someone with payroll access.",
    description: "Error when the person lacks the permission",
  },
  done: {
    id: "people.classification.determination.done",
    defaultMessage: "Determination saved: {outcome} from {date}.",
    description: "Live status after confirming",
  },
  history: {
    id: "people.classification.history.title",
    defaultMessage: "History",
    description: "Heading of the determination timeline",
  },
  historyEmpty: {
    id: "people.classification.history.empty",
    defaultMessage: "No determination yet.",
    description: "Empty timeline",
  },
  historyItem: {
    id: "people.classification.history.item",
    defaultMessage: "{outcome} from {date}",
    description: "Timeline entry heading",
  },
  historyMeta: {
    id: "people.classification.history.meta",
    defaultMessage: "Confirmed by {who} on {when} · suggestion at the time: {suggestion}",
    description: "Who confirmed, when, and the suggestion then",
  },
  historyBefore: {
    id: "people.classification.history.before",
    defaultMessage:
      "Before: {type, select, employee {employee} contractor {contractor} other {as hired}}",
    description: "The type in force before the determination",
  },
  historyDiffers: {
    id: "people.classification.history.differs",
    defaultMessage: "Differs from the suggestion",
    description: "Flag on a timeline entry",
  },
  noSuggestion: {
    id: "people.classification.history.noSuggestion",
    defaultMessage: "none",
    description: "When no suggestion was stored",
  },
  someone: {
    id: "people.classification.history.someone",
    defaultMessage: "a former user",
    description: "When the person who confirmed is unknown",
  },
  treatmentToday: {
    id: "people.classification.history.treatmentToday",
    defaultMessage:
      "Today: {slip, select, T4A {no CPP, EI or income tax withheld; payments on a T4A (box {box})} other {CPP or QPP, EI and income tax withheld; earnings on a T4}}",
    description: "The payroll treatment in force today",
  },
  upcoming: {
    id: "people.classification.history.upcoming",
    defaultMessage: "{outcome} from {date} (decided ahead)",
    description: "A determination that starts later",
  },
  reassess: {
    id: "people.classification.history.reassess",
    defaultMessage: "Reassess",
    description: "Button: start a new assessment",
  },
  continueDraft: {
    id: "people.classification.history.continue",
    defaultMessage: "Continue the reassessment",
    description: "Button: open the open draft",
  },
});

/** The classification badge (N-11-T10, wireframe n11-462). */
export const cbm = defineMessages({
  badge: {
    id: "people.classification.badge.text",
    defaultMessage:
      "{state, select, undecided {○ Undecided} in_progress {● In progress · {answered} of {total}} employee {✓ Employee · confirmed {date}} contractor {✓ Contractor · confirmed {date}} needs_review {⚠ Needs review} other {{state}}}",
    description: "Badge text: icon + word, never colour alone",
  },
  badgeLabel: {
    id: "people.classification.badge.label",
    defaultMessage:
      "{state, select, undecided {Classification: undecided} in_progress {Classification: in progress, {answered} of {total} answered} employee {Classification: employee, confirmed {date}} contractor {Classification: contractor, confirmed {date}} needs_review {Classification: needs review} other {Classification: {state}}}",
    description: "Screen-reader name of the badge",
  },
  column: {
    id: "people.classification.badge.column",
    defaultMessage: "Classification",
    description: "Worker list column and filter label",
  },
  any: {
    id: "people.classification.badge.any",
    defaultMessage: "Any",
    description: "Classification filter: no filter",
  },
  filterOption: {
    id: "people.classification.badge.filterOption",
    defaultMessage:
      "{state, select, undecided {Undecided} in_progress {In progress} employee {Employee} contractor {Contractor} needs_review {Needs review} other {{state}}} ({count})",
    description: "Classification filter option with its count",
  },
  action: {
    id: "people.classification.badge.action",
    defaultMessage:
      "{state, select, undecided {Classify} in_progress {Continue} needs_review {Review} other {View}}",
    description: "Row action next to the badge",
  },
  actionFor: {
    id: "people.classification.badge.actionFor",
    defaultMessage:
      "{state, select, undecided {Classify} in_progress {Continue} needs_review {Review} other {View}} {name}'s classification",
    description: "Accessible name of the row action",
  },
  viewDetermination: {
    id: "people.classification.badge.viewDetermination",
    defaultMessage: "View determination",
    description: "Profile header link (Alt+C)",
  },
  details: {
    id: "people.classification.badge.details",
    defaultMessage: "Classification details",
    description: "Disclosure of the badge's details on the profile",
  },
});
