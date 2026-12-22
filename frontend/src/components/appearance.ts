"use client";

import { useCallback, useEffect, useState } from "react";

import { APPEARANCE_KEY, APP_PATH } from "./appearanceScript";

/**
 * Appearance (Z-02-T02): light, dark or follow the device. The choice is the person's, kept in
 * this browser (`numo9.appearance`), and applied as `data-theme` on <html>, which switches the
 * semantic tokens (`@numo9/ui/appearance.css`).
 *
 * The public website keeps its own light design: the attribute is applied only on app pages
 * (`APP_PATH`). `appearanceScript` (./appearanceScript.ts) runs before the first paint (root
 * layout) so a dark choice never flashes light.
 */

export type Appearance = "light" | "dark" | "system";

export { APPEARANCE_KEY, APP_PATH } from "./appearanceScript";

const isAppearance = (value: unknown): value is Appearance =>
  value === "light" || value === "dark" || value === "system";

export function readAppearance(): Appearance {
  try {
    const value = window.localStorage.getItem(APPEARANCE_KEY);
    return isAppearance(value) ? value : "light";
  } catch {
    return "light";
  }
}

function apply(value: Appearance) {
  const root = document.documentElement;
  if (value === "light") delete root.dataset.theme;
  else root.dataset.theme = value;
}

/** The current appearance and a setter that stores and applies it. */
export function useAppearance(): [Appearance, (value: Appearance) => void] {
  const [value, setValue] = useState<Appearance>("light");

  useEffect(() => {
    const stored = readAppearance();
    setValue(stored);
    apply(stored);
    // Every page mounts its own shell, so unmounting is usually a move to another app page (which
    // re-applies the same value). Only when the next page is outside the app — the public website
    // — does the page return to light.
    return () => {
      window.setTimeout(() => {
        if (!APP_PATH.test(window.location.pathname)) delete document.documentElement.dataset.theme;
      }, 0);
    };
  }, []);

  const update = useCallback((next: Appearance) => {
    setValue(next);
    apply(next);
    try {
      window.localStorage.setItem(APPEARANCE_KEY, next);
    } catch {
      // Not remembered, still applied for this page.
    }
  }, []);

  return [value, update];
}
