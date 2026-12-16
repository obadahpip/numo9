/**
 * Numo9 mobile icon set (Y-01-T06) — original, drawn for this app on a 24 × 24 grid with 2 px
 * round strokes (no third-party icon pack). Each icon is a list of SVG path `d` strings;
 * `filled` paths are drawn solid (dots), the rest stroked.
 */
export interface IconPaths {
  stroke: readonly string[];
  filled?: readonly string[];
}

export const ICONS = {
  check: { stroke: ["M5 12.5l4.5 4.5L19 7.5"] },
  close: { stroke: ["M6 6l12 12", "M18 6L6 18"] },
  plus: { stroke: ["M12 5v14", "M5 12h14"] },
  minus: { stroke: ["M5 12h14"] },
  chevronRight: { stroke: ["M9.5 5.5L16 12l-6.5 6.5"] },
  chevronLeft: { stroke: ["M14.5 5.5L8 12l6.5 6.5"] },
  chevronDown: { stroke: ["M5.5 9.5L12 16l6.5-6.5"] },
  chevronUp: { stroke: ["M5.5 14.5L12 8l6.5 6.5"] },
  search: { stroke: ["M10.5 4a6.5 6.5 0 1 1 0 13a6.5 6.5 0 1 1 0-13z", "M15.5 15.5L20 20"] },
  info: {
    stroke: ["M12 3a9 9 0 1 1 0 18a9 9 0 1 1 0-18z", "M12 11v5.5"],
    filled: ["M12 6.8a1.2 1.2 0 1 1 0 2.4a1.2 1.2 0 1 1 0-2.4z"],
  },
  warning: {
    stroke: ["M12 3.5L21.5 20h-19L12 3.5z", "M12 10v4.5"],
    filled: ["M12 16.3a1.1 1.1 0 1 1 0 2.2a1.1 1.1 0 1 1 0-2.2z"],
  },
  error: { stroke: ["M12 3a9 9 0 1 1 0 18a9 9 0 1 1 0-18z", "M9 9l6 6", "M15 9l-6 6"] },
  success: { stroke: ["M12 3a9 9 0 1 1 0 18a9 9 0 1 1 0-18z", "M8 12.3l2.8 2.8L16.2 9.5"] },
  clock: { stroke: ["M12 3a9 9 0 1 1 0 18a9 9 0 1 1 0-18z", "M12 7.5V12l3 2"] },
  circle: { stroke: ["M12 5a7 7 0 1 1 0 14a7 7 0 1 1 0-14z"] },
  dot: { stroke: [], filled: ["M12 8a4 4 0 1 1 0 8a4 4 0 1 1 0-8z"] },
  lock: { stroke: ["M6 11h12v9H6z", "M8.5 11V8a3.5 3.5 0 0 1 7 0v3"] },
  calendar: { stroke: ["M4 6h16v14H4z", "M4 10h16", "M8.5 3.5v4", "M15.5 3.5v4"] },
  offline: {
    stroke: [
      "M3 3l18 18",
      "M5 9.5a11 11 0 0 1 4-2.2",
      "M13.5 7.1A11 11 0 0 1 19 9.5",
      "M8.3 13a6 6 0 0 1 3-1.3",
      "M15.4 12.6a6 6 0 0 1 .4.4",
    ],
    filled: ["M12 16.4a1.3 1.3 0 1 1 0 2.6a1.3 1.3 0 1 1 0-2.6z"],
  },
  refresh: { stroke: ["M19.5 12a7.5 7.5 0 1 1-2.2-5.3", "M19.5 4v4.5H15"] },
  undo: { stroke: ["M9 6.5L4.5 11 9 15.5", "M4.5 11H14a5.5 5.5 0 0 1 0 11h-2"] },
  backspace: { stroke: ["M9 5h11v14H9l-6-7 6-7z", "M12.5 9.5l5 5", "M17.5 9.5l-5 5"] },
  external: { stroke: ["M14 4h6v6", "M20 4l-9 9", "M18 14v6H4V6h6"] },
  document: { stroke: ["M6 3h8l4 4v14H6z", "M14 3v4h4", "M9 12h6", "M9 16h6"] },
  eye: {
    stroke: ["M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"],
    filled: ["M12 9.2a2.8 2.8 0 1 1 0 5.6a2.8 2.8 0 1 1 0-5.6z"],
  },
  eyeOff: {
    stroke: [
      "M3 3l18 18",
      "M6.5 7.2C4 9 2.5 12 2.5 12s3.5 6.5 9.5 6.5c1.9 0 3.5-.6 4.9-1.5",
      "M10 5.7c.6-.1 1.3-.2 2-.2 6 0 9.5 6.5 9.5 6.5s-.9 1.7-2.6 3.4",
    ],
  },
  bell: { stroke: ["M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15L6 16z", "M10 20.5h4"] },
  more: {
    stroke: [],
    filled: [
      "M5.5 10.5a1.5 1.5 0 1 1 0 3a1.5 1.5 0 1 1 0-3z",
      "M12 10.5a1.5 1.5 0 1 1 0 3a1.5 1.5 0 1 1 0-3z",
      "M18.5 10.5a1.5 1.5 0 1 1 0 3a1.5 1.5 0 1 1 0-3z",
    ],
  },
  filter: { stroke: ["M4 6h16", "M7 12h10", "M10 18h4"] },
  star: {
    stroke: ["M12 3.5l2.6 5.4 5.9.8-4.3 4.1 1 5.8L12 16.8l-5.2 2.8 1-5.8-4.3-4.1 5.9-.8L12 3.5z"],
  },
  // Y-01-T20: the tab bar and the shell header.
  home: { stroke: ["M3.5 11L12 4l8.5 7", "M6 9.5V20h12V9.5", "M10 20v-5.5h4V20"] },
  sales: { stroke: ["M6 3h12v18l-3-2-3 2-3-2-3 2z", "M9 8h6", "M9 12h6", "M9 16h3"] },
  camera: {
    stroke: [
      "M3.5 8h4l1.5-2.5h6L16.5 8h4v11h-17z",
      "M12 10.5a3.2 3.2 0 1 1 0 6.4a3.2 3.2 0 1 1 0-6.4z",
    ],
  },
  approvals: { stroke: ["M4 4h16v16H4z", "M8 12.3l2.8 2.8L16.2 9.5"] },
  wallet: { stroke: ["M4 7h15v13H4z", "M4 7l11-3.5V7", "M15 12.5h4v3h-4z"] },
  inbox: { stroke: ["M4 13l2.5-8h11l2.5 8v6H4z", "M4 13h4.5l1 2.5h5l1-2.5H20"] },
  swap: { stroke: ["M7 4L3.5 7.5 7 11", "M3.5 7.5h14", "M17 13l3.5 3.5L17 20", "M20.5 16.5h-14"] },
} as const satisfies Record<string, IconPaths>;

export type IconName = keyof typeof ICONS;
