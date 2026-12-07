/**
 * "Ledger lines" hero illustration (Q-01-T02 direction): ruled lines, columns of figures and the
 * revised invoice 101-1 as the one yellow shape. Decorative (aria-hidden), static (no motion).
 */
/** The revision suffix drawn in the illustration (a number, not copy). */
const REVISION = "101-1";

export function LedgerIllustration() {
  const bars = [60, 96, 80, 140, 118, 190];
  return (
    <svg
      viewBox="0 0 540 420"
      aria-hidden="true"
      focusable="false"
      className="h-auto w-full"
      role="presentation"
    >
      <rect width="540" height="420" rx="20" className="fill-web-ink-raised" />
      {Array.from({ length: 8 }, (_, i) => (
        <line
          key={i}
          x1="30"
          x2="510"
          y1={60 + i * 42}
          y2={60 + i * 42}
          className="stroke-web-rule-on-ink"
          strokeWidth="1"
          opacity="0.6"
        />
      ))}
      <text x="30" y="40" className="fill-web-accent-on-ink" fontSize="14" fontWeight="700">
        {REVISION}
      </text>
      {bars.map((h, i) => (
        <rect
          key={i}
          x={50 + i * 66}
          y={380 - h}
          width="42"
          height={h}
          rx="6"
          className="fill-neutral-800 stroke-web-rule-on-ink"
        />
      ))}
      <rect x={50 + 6 * 66} y={380 - 236} width="42" height="236" rx="6" className="fill-web-sun" />
    </svg>
  );
}
