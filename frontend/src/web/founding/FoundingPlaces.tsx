"use client";

import { useState, type PointerEvent } from "react";

import { useFormatMessage } from "@/i18n";

import { foundingMessages as m } from "./messages";

const COLUMNS = 50;
/** One stripe per product, in the order of the products. */
const STRIPES = [
  "fill-[var(--n9-note-green-note)]",
  "fill-[var(--n9-note-violet-note)]",
  "fill-[var(--n9-note-blue-note)]",
  "fill-[var(--n9-note-gold-note)]",
  "fill-[var(--n9-note-rose-note)]",
];
const GAP = 0.28;

/** The first `taken` squares, as one shape: whole rows, then the start of the next one. */
export function takenPath(taken: number, columns = COLUMNS): string {
  if (taken <= 0) return "";
  const rows = Math.floor(taken / columns);
  const rest = taken % columns;
  const full = rows > 0 ? `M0 0H${columns}V${rows}H0Z` : "";
  return rest > 0 ? `${full}M0 ${rows}H${rest}V${rows + 1}H0Z` : full;
}

/** The lines between the squares. */
function gaps(rows: number): string {
  const line = (n: number) => (n + 1 - GAP / 2).toFixed(2);
  const down = Array.from({ length: COLUMNS }, (_, i) => `M${line(i)} 0V${rows}`).join("");
  const across = Array.from({ length: rows }, (_, i) => `M0 ${line(i)}H${COLUMNS}`).join("");
  return down + across;
}

/**
 * The founding offer as what it is: a field of a thousand places, one square each (Z-03). Taken
 * places fade; the pointer names the place it is over. The meter role carries the count.
 */
export function FoundingPlaces({
  total,
  taken,
  label,
  text,
  locale,
}: {
  total: number;
  taken: number;
  label: string;
  text: string;
  locale: string;
}) {
  const fm = useFormatMessage();
  const [pin, setPin] = useState<{ column: number; row: number } | null>(null);
  const [shown, setShown] = useState(false);
  const rows = Math.max(1, Math.ceil(total / COLUMNS));
  const number = pin ? pin.row * COLUMNS + pin.column + 1 : 0;

  const onMove = (event: PointerEvent<HTMLDivElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    const at = (from: number, size: number, count: number) =>
      Math.min(count - 1, Math.max(0, Math.floor((from / size) * count)));
    const column = at(event.clientX - box.left, box.width, COLUMNS);
    const row = at(event.clientY - box.top, box.height, rows);
    if (row * COLUMNS + column >= total) return;
    setPin((current) =>
      current?.column === column && current.row === row ? current : { column, row },
    );
    setShown(true);
  };

  return (
    <div
      role="meter"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={total}
      aria-valuenow={taken}
      aria-valuetext={text}
      className="n9-places"
      onPointerMove={onMove}
      onPointerLeave={() => setShown(false)}
    >
      <svg viewBox={`0 0 ${COLUMNS} ${rows}`} aria-hidden="true" focusable="false">
        {STRIPES.map((stripe, index) => (
          <rect key={stripe} x={index * 10} width={10} height={rows} className={stripe} />
        ))}
        <path d={takenPath(taken)} className="fill-web-paper" opacity={0.78} />
        <path d={gaps(rows)} className="stroke-web-paper" strokeWidth={GAP} />
      </svg>
      {pin ? (
        <span
          aria-hidden="true"
          className="n9-places-pin"
          style={{
            height: `${100 / rows}%`,
            transform: `translate(${pin.column * 100}%, ${pin.row * 100}%)`,
            opacity: shown ? 1 : 0,
          }}
        >
          <span>{fm(m.place, { number: new Intl.NumberFormat(locale).format(number) })}</span>
        </span>
      ) : null}
    </div>
  );
}
