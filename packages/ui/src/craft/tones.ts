import type { NavIconName } from "../shell/icons";

/**
 * Tones (Z-03): every Numo9 product owns one light colour, the same on the website and in the app.
 * An element takes a tone with `data-tone`; styles/craft.css names its six steps
 * (`--n9-tone-wash` … `--n9-tone-ink`), so components never know a hue.
 */
export const TONES = ["sun", "green", "violet", "blue", "gold", "rose", "slate"] as const;

export type Tone = (typeof TONES)[number];

/** The tone of a module, by its sidebar icon. */
export const NAV_TONES: Record<NavIconName, Tone> = {
  home: "sun",
  sales: "green",
  purchases: "green",
  banking: "green",
  contacts: "green",
  accounting: "green",
  projects: "green",
  reports: "green",
  tax: "violet",
  payroll: "blue",
  people: "blue",
  me: "blue",
  inventory: "gold",
  finance: "rose",
  documents: "slate",
  settings: "slate",
  practice: "green",
  favourites: "sun",
  recent: "slate",
};

/** Product codes of the catalogue (`accounting`, `tax` …) to their tone. */
export const PRODUCT_TONES: Readonly<Record<string, Tone>> = {
  accounting: "green",
  tax: "violet",
  payroll: "blue",
  inventory: "gold",
  finance: "rose",
};
