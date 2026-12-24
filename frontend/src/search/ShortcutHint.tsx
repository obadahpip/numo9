"use client";

import { shortcutOf } from "./quickCreate";
import { quickCreateById } from "./shortcuts";

/**
 * Shortcut of a quick-create button or link (A-09-T08). The keys are no longer drawn as a chip
 * inside the button's label ("New contact N C" read as part of the name): they stay in the "+"
 * menu and the shortcut sheet (`?`), and the element keeps the keys in `data-shortcut` (kept out
 * of the accessible name).
 */
export function ShortcutHint({ id }: { id: string }) {
  const entry = quickCreateById(id);
  if (!entry) return null;
  return <span hidden aria-hidden="true" data-shortcut={shortcutOf(entry)} />;
}
