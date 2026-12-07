/**
 * Storybook globals for the localisation visual suite (X-01-T18):
 * - `pseudo: en-XA` — every text node of the story pseudo-localised (src/test/pseudoDom.ts);
 * - `locale: fr-CA` — stories with a `locale` arg render in French (formats, pickers).
 * Toolbar menus in Storybook; URL `&globals=pseudo:en-XA` / `&globals=locale:fr-CA` in tests.
 */
import type { Decorator } from "@storybook/react";
import { useEffect, useRef } from "react";

import { keepPseudoLocalised } from "../src/test/pseudoDom";

export const i18nGlobalTypes = {
  pseudo: {
    description: "Pseudo-locale (long accented text)",
    toolbar: { title: "Pseudo", items: ["off", "en-XA"], dynamicTitle: true },
  },
  locale: {
    description: "Locale for stories with a locale arg",
    toolbar: { title: "Locale", items: ["en-CA", "fr-CA"], dynamicTitle: true },
  },
};

export const i18nInitialGlobals = { pseudo: "off", locale: "en-CA" };

function PseudoRoot({ children }: { children: React.ReactNode }) {
  const root = useRef<HTMLDivElement>(null);
  useEffect(() => (root.current ? keepPseudoLocalised(root.current) : undefined), []);
  return (
    <div ref={root} lang="en-XA">
      {children}
    </div>
  );
}

export const withI18nGlobals: Decorator = (Story, context) => {
  const { pseudo, locale } = context.globals as { pseudo?: string; locale?: string };
  const args =
    locale && locale !== "en-CA" && "locale" in context.args
      ? { ...context.args, locale }
      : context.args;
  const story = <Story args={args} />;
  return pseudo === "en-XA" ? <PseudoRoot>{story}</PseudoRoot> : story;
};
