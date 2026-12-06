import localFont from "next/font/local";

/**
 * Website typeface (Q-01-T22): Inter, self-hosted and subset to the characters the English and
 * French copy uses (scripts/web-fonts-subset.sh — ~21 kB per weight instead of ~610 kB). Served
 * from the site itself (no third-party font host, no cookies), `font-display: swap`, and a fallback
 * face size-adjusted to Inter's metrics so the swap moves nothing (no layout shift). Only the
 * website (the `(web)` layout) uses it; the app keeps its stack.
 */
export const webFont = localFont({
  src: [
    { path: "./fonts/inter-latin-regular.woff2", weight: "400", style: "normal" },
    { path: "./fonts/inter-latin-semibold.woff2", weight: "600", style: "normal" },
    { path: "./fonts/inter-latin-bold.woff2", weight: "700", style: "normal" },
    { path: "./fonts/inter-latin-extrabold.woff2", weight: "800", style: "normal" },
  ],
  display: "swap",
  preload: true,
  fallback: [
    "ui-sans-serif",
    "system-ui",
    "-apple-system",
    "Segoe UI",
    "Roboto",
    "Arial",
    "sans-serif",
  ],
  adjustFontFallback: "Arial",
});
