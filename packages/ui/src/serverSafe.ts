/**
 * Server-safe entry of the design system (`@numo9/ui/server-safe`, Q-01-T22): only modules with
 * no "use client" code — the 404 panel, the button class string, the website blocks. Server
 * components that import these from the main barrel pull every client component the barrel
 * re-exports (dialogs, grids, pickers: ~45 kB gzip) into the page; this entry doesn't.
 */
export { BUTTON_BASE } from "./primitives/buttonBase";
export { ExplainPanel, type ExplainKind, type ExplainPanelProps } from "./states/ExplainPanel";
export * from "./web-blocks";
