import type { MaskedFieldLabels } from "./MaskedField";

/** English labels for the MaskedField stories and tests (the app passes i18n messages). */
export const sinLabels: MaskedFieldLabels = {
  label: "SIN",
  reveal: "Reveal",
  revealing: "Checking…",
  hide: (time) => `Hide · ${time}`,
  maskedDescription: (digits) => `SIN, masked, ends in ${digits}`,
  revealedAnnouncement: (seconds) => `SIN shown for ${seconds} seconds`,
  remasked: "SIN masked again",
  empty: "No SIN on file",
  add: "Add",
};

export const bankLabels: MaskedFieldLabels = {
  ...sinLabels,
  label: "Bank account",
  maskedDescription: (digits) => `Bank account, masked, ends in ${digits}`,
  revealedAnnouncement: (seconds) => `Bank account shown for ${seconds} seconds`,
  remasked: "Bank account masked again",
  empty: "No bank details on file",
};

/** The CRA's published test SIN (never a real number). */
export const TEST_SIN = "046 454 286";
