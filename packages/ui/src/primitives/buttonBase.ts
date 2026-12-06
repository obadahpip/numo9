/**
 * The base classes of every button-looking control (A-10-T06). In a module of its own — not in
 * the client `Button.tsx` — so server components (the 404 page, website links styled as buttons)
 * can use them without pulling the Button's client code into every page (Q-01-T22 JS budget).
 */
export const BUTTON_BASE =
  "inline-flex items-center justify-center gap-2 rounded-md font-semibold whitespace-nowrap " +
  "transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-50 " +
  "aria-disabled:cursor-not-allowed aria-disabled:opacity-50";
