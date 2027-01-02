/**
 * Server-safe entry of the design system (`@numo9/ui/server-safe`, Q-01-T22): only modules with
 * no "use client" code — the 404 panel, the button class string, the engraving, the website
 * blocks. Server components that import these from the main barrel pull every client component the
 * barrel re-exports (dialogs, grids, pickers: ~45 kB gzip) into the page; this entry doesn't.
 * Client components of the website take the shared movements from `@numo9/ui/craft`.
 */
export { BUTTON_BASE } from "./primitives/buttonBase";
export { FullPage } from "./states/FullPage";
export { ExplainPanel, type ExplainKind, type ExplainPanelProps } from "./states/ExplainPanel";
export { PRODUCT_TONES, type Tone } from "./craft/tones";
export { Rosette } from "./craft/Rosette";
export * from "./web-blocks";
