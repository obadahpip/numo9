import localFont from "next/font/local";

/**
 * The product's typefaces (Z-03): Radio Canada for text and Radio Canada Big for titles and
 * figures, on the website and in the app. Self-hosted variable files with the Latin letters English
 * and French use (26 kB + 17 kB; SIL Open Font License, packages/ui/src/fonts), served from the
 * site itself — no third-party font host. `swap` with a fallback face sized to the same metrics, so
 * nothing moves when they arrive. Other Latin letters (ł, ş, ğ …, in people's names) come from the
 * "Radio Canada Ext" faces in globals.css, fetched only when a page has one.
 */
const text = localFont({
  src: "../../packages/ui/src/fonts/radio-canada-latin.woff2",
  weight: "300 700",
  variable: "--font-radio-canada",
  display: "swap",
  preload: true,
  fallback: ["ui-sans-serif", "system-ui", "-apple-system", "Segoe UI", "Arial", "sans-serif"],
  adjustFontFallback: "Arial",
});

const display = localFont({
  src: "../../packages/ui/src/fonts/radio-canada-big-latin.woff2",
  weight: "400 700",
  variable: "--font-radio-canada-big",
  display: "swap",
  preload: true,
  fallback: ["ui-sans-serif", "system-ui", "-apple-system", "Segoe UI", "Arial", "sans-serif"],
  adjustFontFallback: "Arial",
});

/** Classes for <html>: they define the two font variables globals.css builds its stacks from. */
export const fontVariables = `${text.variable} ${display.variable}`;
