/**
 * Website line icons (Q-01-T02 iconography): original Numo9 set on a 24 px grid, 1.75 px stroke,
 * round caps and joins, outline only. Decorative: always `aria-hidden` — the visible text names
 * the thing. Colour follows `currentColor` (black on light surfaces, yellow on ink).
 */
const PATHS = {
  accounting: [
    "M5 4h11a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3z",
    "M9 8.5h6",
    "M9 12h6",
    "M5 17a3 3 0 0 1 3-3h11",
  ],
  tax: ["M6 3h12v18l-3-2-3 2-3-2-3 2z", "M9 15l6-6", "M9.5 9.5h.01", "M14.5 14.5h.01"],
  payroll: [
    "M3 7h18v10H3z",
    "M6.5 13.5h6",
    "M6.5 10.5h3",
    "M15.5 10v4",
    "M14 11.25h2.5",
    "M14 12.75h2.5",
  ],
  inventory: ["M4 8l8-4 8 4v8l-8 4-8-4z", "M4 8l8 4 8-4", "M12 12v8"],
  finance: ["M4 20h16", "M7 16v-3", "M12 16V9", "M17 16V5", "M15 7l2-2 2 2"],
  practice: ["M4 8h16v11H4z", "M9 8V5.5h6V8", "M4 13h16", "M12 12v2"],
  portal: ["M4 5h16v11H4z", "M9 20h6", "M12 16v4", "M8 10l2.5 2.5L16 8"],
  demo: ["M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z", "M10 8.5v7l6-3.5z"],
  check: ["M5 12.5l4 4L19 6.5"],
  revision: ["M7 4h8l4 4v12H7z", "M15 4v4h4", "M10 13h6", "M10 16.5h4", "M4 8v12h2"],
  bank: ["M3 9l9-5 9 5", "M5 9v8", "M9.5 9v8", "M14.5 9v8", "M19 9v8", "M3 20h18"],
  books: ["M4 6h7v13H4z", "M13 6h7v13h-7z", "M6.5 10h2", "M15.5 10h2", "M6.5 13h2", "M15.5 13h2"],
} as const satisfies Record<string, readonly string[]>;

export type WebIconName = keyof typeof PATHS;
export const WEB_ICON_NAMES = Object.keys(PATHS) as WebIconName[];

export function WebIcon({
  name,
  size = 24,
  className,
}: {
  name: WebIconName;
  size?: number;
  className?: string;
}) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.75}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
      className={className}
    >
      {PATHS[name].map((d) => (
        <path key={d} d={d} />
      ))}
    </svg>
  );
}
