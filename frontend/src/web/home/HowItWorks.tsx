"use client";

import { IconSwap, RollingText, Rosette, type Tone } from "@numo9/ui/craft";
import { useEffect, useId, useLayoutEffect, useRef, useState, type ReactNode } from "react";

import { useFormatMessage } from "@/i18n";

import { WebIcon, type WebIconName } from "../icons";
import { sampleFormats } from "../samples/format";
import { returnMessages as s } from "../samples/returnMessages";
import { howMessages as h } from "./howMessages";

const ITEMS = [
  {
    key: "revision",
    tone: "green",
    icon: "revision",
    title: h.revisionTitle,
    body: h.revisionBody,
  },
  { key: "tax", tone: "violet", icon: "tax", title: h.taxTitle, body: h.taxBody },
  { key: "bank", tone: "blue", icon: "bank", title: h.bankTitle, body: h.bankBody },
  { key: "books", tone: "gold", icon: "books", title: h.booksTitle, body: h.booksBody },
] as const satisfies readonly {
  key: string;
  tone: Tone;
  icon: WebIconName;
  [k: string]: unknown;
}[];

const INVOICE = { number: "101", revised: "101-1", suffix: "-1", price: 100, rate: 0.13 } as const;
const CUSTOMER = "Lakeshore Hardware Ltd.";
const FIRST = 10;
const MOST = 12;
const STROKE = {
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 2.2,
  strokeLinecap: "round",
  strokeLinejoin: "round",
} as const;

// useLayoutEffect on the server warns; the first paint keeps the height of the tallest sheet.
const useMeasure = typeof window === "undefined" ? useEffect : useLayoutEffect;

/**
 * Four answers, one stage (Z-03): the chosen question opens in the list and its sheet takes the
 * stage beside it. The first sheet is a small working invoice: change the quantity, save, and the
 * old version steps back behind the new one — the thing the text says, done by the visitor.
 */
export function HowItWorks({ locale }: { locale: string }) {
  const fm = useFormatMessage();
  const f = sampleFormats(locale);
  const id = useId();
  const [chosen, setChosen] = useState(0);
  const [quantity, setQuantity] = useState(FIRST);
  const [saved, setSaved] = useState(false);
  const [rub, setRub] = useState(0);
  const [height, setHeight] = useState<number>();
  const face = useRef<HTMLDivElement>(null);

  useMeasure(() => {
    const element = face.current;
    if (!element) return;
    setHeight(element.offsetHeight);
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => setHeight(element.offsetHeight));
    observer.observe(element);
    return () => observer.disconnect();
  }, [chosen]);

  const step = (by: number) => {
    const next = quantity + by;
    if (next < 1 || next > MOST) {
      setRub((current) => (current === 1 ? 2 : 1));
      return;
    }
    setRub(0);
    setQuantity(next);
    setSaved(false);
  };

  const subtotal = quantity * INVOICE.price;
  const tax = subtotal * INVOICE.rate;
  const sheets: ReactNode[] = [
    <>
      <p className="site-title text-3xl">
        {fm(h.invoice, { number: INVOICE.number })}
        <span className="n9-suffix" data-on={saved ? "true" : "false"}>
          {INVOICE.suffix}
        </span>
      </p>
      <p className="mt-1 text-web-text-muted">{CUSTOMER}</p>
      <div className="mt-4 flex items-center gap-3 border-y border-web-rule py-3.5">
        <p className="flex-1">
          {fm(h.item)}
          <span className="block text-sm text-web-text-muted">
            {fm(h.each, { price: f.cad(INVOICE.price) })}
          </span>
        </p>
        <div role="group" aria-label={fm(h.quantity)} className="n9-stepper">
          <button type="button" aria-label={fm(h.less)} onClick={() => step(-1)}>
            <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" {...STROKE}>
              <path d="M5 12h14" />
            </svg>
          </button>
          <output
            key={rub}
            data-rub={rub || undefined}
            className="w-8 text-center text-lg font-bold"
          >
            {f.count(quantity)}
          </output>
          <button type="button" aria-label={fm(h.more)} onClick={() => step(1)}>
            <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" {...STROKE}>
              <path d="M12 5v14M5 12h14" />
            </svg>
          </button>
        </div>
      </div>
      <dl className="pt-3">
        <div className="flex justify-between py-1">
          <dt>{fm(h.subtotal)}</dt>
          <dd>{f.number(subtotal)}</dd>
        </div>
        <div className="flex justify-between py-1">
          <dt>{fm(h.hst, { rate: f.percent(INVOICE.rate) })}</dt>
          <dd>{f.number(tax)}</dd>
        </div>
        <div className="figure flex items-baseline justify-between pt-2 text-3xl">
          <dt>{fm(h.total)}</dt>
          <dd>
            <RollingText value={f.cad(subtotal + tax)} />
          </dd>
        </div>
      </dl>
      <button
        type="button"
        disabled={saved || quantity === FIRST}
        onClick={() => setSaved(true)}
        className="n9-press mt-4 flex min-h-14 w-full items-center justify-center gap-2.5 rounded-[14px] bg-web-sun px-4 text-center text-lg font-semibold text-web-text-on-sun not-disabled:hover:bg-web-sun-hover disabled:bg-web-mist disabled:text-web-text-muted"
      >
        <IconSwap
          on={saved}
          from={<WebIcon name="revision" size={22} />}
          to={<WebIcon name="check" size={22} />}
        />
        {saved
          ? fm(h.saved)
          : quantity === FIRST
            ? fm(h.change)
            : fm(h.save, { number: INVOICE.revised })}
      </button>
    </>,
    <>
      <p className="site-title text-3xl">{fm(s.returnTitle)}</p>
      <p className="mt-1 mb-4 text-web-text-muted">
        {fm(h.period, {
          period: f.range("2026-10-01", "2026-12-31"),
          due: f.day("2027-01-31"),
        })}
      </p>
      <Lines
        rows={[
          [fm(h.sales, { line: 101 }), f.number(13310)],
          [fm(h.collected, { line: 105 }), f.number(1730.3)],
          [fm(h.credits, { line: 108 }), f.number(1513.2)],
          [fm(s.lineNet, { line: 109 }), f.cad(217.1), "sum"],
        ]}
      />
    </>,
    <>
      <p className="site-title text-3xl">{fm(h.bank)}</p>
      <p className="mt-1 mb-4 text-web-text-muted">{fm(h.bankNote)}</p>
      <Lines
        rows={[
          [withDay(fm(h.spent), f.day("2027-02-05")), f.number(1695)],
          [withDay(fm(h.received, { customer: CUSTOMER }), f.day("2027-02-03")), f.number(2260)],
          [withDay(fm(h.moved), f.day("2027-02-01")), f.number(300)],
        ]}
      />
    </>,
    <>
      <p className="site-title text-3xl">{fm(h.asset)}</p>
      <p className="mt-1 mb-4 text-web-text-muted">{fm(h.assetNote)}</p>
      <dl className="grid grid-cols-2 gap-3">
        {[
          { name: fm(h.accountingBook), value: 2400, what: fm(h.depreciation) },
          { name: fm(h.taxBook), value: 3000, what: fm(h.cca, { number: 8 }) },
        ].map((book) => (
          <div key={book.name} className="rounded-md bg-tone-wash p-4">
            <dt className="text-sm text-web-text-muted">{book.name}</dt>
            <dd>
              <span className="figure block text-2xl">{f.cad(book.value)}</span>
              <span className="text-sm text-web-text-muted">{book.what}</span>
            </dd>
          </div>
        ))}
      </dl>
      <div className="mt-4">
        <Lines rows={[[fm(h.difference), f.cad(600), "sum"]]} />
        <p>{fm(h.timing)}</p>
      </div>
    </>,
  ];

  return (
    <div className="mt-11 flex flex-wrap items-stretch gap-x-18 gap-y-10">
      <ul className="flex-[1_1_25rem]">
        {ITEMS.map((item, index) => {
          const open = index === chosen;
          return (
            <li key={item.key} data-open={open ? "true" : "false"} className="n9-ask">
              <h3>
                <button
                  type="button"
                  aria-expanded={open}
                  aria-controls={`${id}-${item.key} ${id}-stage`}
                  onClick={() => setChosen(index)}
                  className="site-title flex min-h-21 w-full items-center gap-4 rounded-md py-3 text-start text-[1.375rem] leading-tight font-semibold"
                >
                  <span
                    aria-hidden="true"
                    data-tone={item.tone}
                    className="grid size-11 shrink-0 place-items-center rounded-md bg-tone-note text-tone-ink"
                  >
                    <WebIcon name={item.icon} />
                  </span>
                  {fm(item.title)}
                </button>
              </h3>
              <div id={`${id}-${item.key}`} className="n9-fold">
                <div>
                  <p className="pb-6 text-lg leading-relaxed text-pretty text-web-text-muted md:ps-15 md:pe-6">
                    {fm(item.body)}
                  </p>
                </div>
              </div>
            </li>
          );
        })}
      </ul>

      <div
        id={`${id}-stage`}
        role="group"
        aria-label={fm(h.stage)}
        data-tone={ITEMS[chosen]!.tone}
        className="n9-stage flex-[1_1_32.5rem]"
      >
        <Rosette />
        <div
          aria-hidden="true"
          data-on={chosen === 0 && saved ? "true" : "false"}
          className="n9-stage-old"
        >
          <p className="figure text-3xl">{INVOICE.number}</p>
          <p className="text-web-text-muted">{f.cad(FIRST * INVOICE.price * (1 + INVOICE.rate))}</p>
        </div>
        <div className="n9-stage-sheet" style={height ? { height } : undefined}>
          {sheets.map((sheet, index) => (
            <div
              key={ITEMS[index]!.key}
              ref={index === chosen ? face : undefined}
              data-on={index === chosen ? "true" : "false"}
              className="n9-face"
            >
              {sheet}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

const withDay = (what: string, day: string): ReactNode => (
  <>
    {what}
    <small>{day}</small>
  </>
);

function Lines({ rows }: { rows: [label: ReactNode, value: string, sum?: "sum"][] }) {
  return (
    <table className="n9-paper-table" data-size="lg">
      <tbody>
        {rows.map(([label, value, sum], index) => (
          <tr key={index} data-sum={sum ? true : undefined}>
            <th scope="row">{label}</th>
            <td>{value}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
