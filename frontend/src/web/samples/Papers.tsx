import type { Tone } from "@numo9/ui/server-safe";
import type { ReactNode } from "react";

import type { FormatMessage } from "@/i18n";

import type { WebProduct } from "../nav";
import { sampleFormats } from "./format";
import { sampleMessages as m } from "./messages";
import { returnMessages as r } from "./returnMessages";

/**
 * The papers in the notes (Z-03): one real-looking page per product, drawn with text so that it
 * stays sharp and speaks both languages. The companies and people are the ones of the demo.
 */
export const DEMO_COMPANY = "Maple & Pine Supply Co.";
const DEMO_EMPLOYEE = "Maya Chen";
const OWED = [
  { name: "Lakeshore Hardware Ltd.", number: 101, late: 95, amount: 8588 },
  { name: "Rideau Home & Garden Inc.", number: 102, late: 48, amount: 6215 },
  { name: "Niagara Patio Supply Co.", number: 103, late: 11, amount: 3842 },
  { name: "Huron Builders Co-operative", number: 104, due: "2027-01-22", amount: 3051 },
] as const;
const RETURN = { from: "2026-10-01", to: "2026-12-31" } as const;
const LOAN = {
  amount: 35000,
  rate: 0.0699,
  months: 60,
  payment: 692.88,
  interest: 203.88,
  principal: 489,
} as const;

interface PaperProps {
  fm: FormatMessage;
  locale: string;
}

interface Row {
  key: string;
  label: ReactNode;
  value?: ReactNode;
  sum?: boolean;
}

/** Title, one line, and rows of a label and a figure. */
export function PaperTable({
  title,
  note,
  rows,
  size,
}: {
  title: string;
  note?: string;
  rows: Row[];
  size?: "lg";
}) {
  return (
    <>
      <p className={size === "lg" ? "text-lg font-semibold" : "text-base font-semibold"}>{title}</p>
      {note ? (
        <p className={`text-web-text-muted ${size === "lg" ? "mb-3 text-base" : "mb-2 text-sm"}`}>
          {note}
        </p>
      ) : null}
      <table className="n9-paper-table" data-size={size}>
        <tbody>
          {rows.map((row) => (
            <tr key={row.key} data-sum={row.sum || undefined}>
              <th scope="row">{row.label}</th>
              <td>{row.value}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

function AccountingPaper({ fm, locale }: PaperProps) {
  const f = sampleFormats(locale);
  return (
    <PaperTable
      title={fm(m.owedTitle)}
      note={DEMO_COMPANY}
      rows={OWED.map((row) => ({
        key: row.name,
        label: (
          <>
            {row.name}
            <small>
              {"late" in row
                ? fm(m.invoiceLate, { number: row.number, days: row.late })
                : fm(m.invoiceDue, { number: row.number, date: f.day(row.due) })}
            </small>
          </>
        ),
        value: f.cad(row.amount),
      }))}
    />
  );
}

function TaxPaper({ fm, locale }: PaperProps) {
  const f = sampleFormats(locale);
  const lines = [
    { line: 101, name: fm(m.lineSales), value: 13310 },
    { line: 105, name: fm(m.lineCollected), value: 1730.3 },
    { line: 108, name: fm(m.lineCredits), value: 1513.2 },
  ];
  return (
    <PaperTable
      title={fm(r.returnTitle)}
      note={f.range(RETURN.from, RETURN.to)}
      rows={[
        ...lines.map((row) => ({
          key: String(row.line),
          label: (
            <>
              {fm(m.line, { line: row.line })}
              <small>{row.name}</small>
            </>
          ),
          value: f.number(row.value),
        })),
        { key: "109", label: fm(r.lineNet, { line: 109 }), value: f.cad(217.1), sum: true },
      ]}
    />
  );
}

function PayrollPaper({ fm, locale }: PaperProps) {
  const f = sampleFormats(locale);
  return (
    <PaperTable
      title={fm(m.stubTitle)}
      note={fm(m.stubWho, { name: DEMO_EMPLOYEE })}
      rows={[
        { key: "gross", label: fm(m.gross), value: f.number(2307.69) },
        { key: "cpp", label: fm(m.cpp), value: f.number(129.3) },
        { key: "ei", label: fm(m.ei), value: f.number(37.62) },
        { key: "tax", label: fm(m.incomeTax), value: f.number(322.4) },
        { key: "net", label: fm(m.net), value: f.cad(1818.37), sum: true },
      ]}
    />
  );
}

/** How full the shelf is. */
function Level({ className }: { className: string }) {
  return (
    <span className="n9-paper-meter">
      <span className={className} />
    </span>
  );
}

function InventoryPaper({ fm, locale }: PaperProps) {
  const f = sampleFormats(locale);
  const stock = [
    { item: m.decking, level: "w-[82%]", count: 410 },
    { item: m.posts, level: "w-[56%]", count: 168 },
    { item: m.stone, level: "w-[31%]", count: 14 },
    { item: m.screws, level: "w-[12%]", count: 9, low: true },
  ];
  return (
    <PaperTable
      title={fm(m.stockTitle)}
      note={fm(m.warehouse)}
      rows={stock.map((row) => ({
        key: row.item.id,
        label: (
          <>
            {fm(row.item)}
            <Level className={row.level} />
            {row.low ? <small>{fm(m.reorder)}</small> : null}
          </>
        ),
        value: f.count(row.count),
      }))}
    />
  );
}

function FinancePaper({ fm, locale }: PaperProps) {
  const f = sampleFormats(locale);
  return (
    <PaperTable
      title={fm(m.loanTitle)}
      note={fm(m.loanTerms, {
        amount: f.cad(LOAN.amount),
        rate: f.percent(LOAN.rate),
        months: LOAN.months,
      })}
      rows={[
        { key: "payment", label: fm(m.payment), value: f.number(LOAN.payment) },
        { key: "interest", label: fm(m.interest), value: f.number(LOAN.interest) },
        { key: "principal", label: fm(m.principal), value: f.number(LOAN.principal) },
        {
          key: "balance",
          label: fm(m.balance),
          value: f.cad(LOAN.amount - LOAN.principal),
          sum: true,
        },
      ]}
    />
  );
}

const PAPERS: Record<WebProduct["code"], (props: PaperProps) => ReactNode> = {
  accounting: AccountingPaper,
  tax: TaxPaper,
  payroll: PayrollPaper,
  inventory: InventoryPaper,
  finance: FinancePaper,
};

/** The paper of a product. */
export function ProductPaper({ code, ...props }: PaperProps & { code: WebProduct["code"] }) {
  const Paper = PAPERS[code];
  return <Paper {...props} />;
}

const CLIENTS: { name: string; tone: Tone; due?: string; kind: keyof typeof CLIENT_STATES }[] = [
  { name: DEMO_COMPANY, tone: "violet", kind: "tax", due: "2027-01-31" },
  { name: "Northern Trail Outfitters Ltd.", tone: "blue", kind: "payroll", due: "2027-01-15" },
  { name: "Refined Imports Inc.", tone: "gold", kind: "count" },
  { name: "Blank Slate Consulting Inc.", tone: "green", kind: "done" },
];
const CLIENT_STATES = {
  tax: m.clientReturn,
  payroll: m.clientPayroll,
  count: m.clientCount,
  done: m.clientDone,
} as const;

/** What an accountant sees first: every client, and what each one needs next. */
export function ClientsPaper({ fm, locale }: PaperProps) {
  const f = sampleFormats(locale);
  return (
    <PaperTable
      title={fm(m.clientsTitle)}
      size="lg"
      rows={CLIENTS.map((client) => ({
        key: client.name,
        label: client.name,
        value: (
          <span
            data-tone={client.tone}
            className="inline-block rounded-full bg-tone-note px-2.5 py-0.5 text-sm font-semibold text-tone-ink"
          >
            {fm(CLIENT_STATES[client.kind], { date: client.due ? f.day(client.due) : "" })}
          </span>
        ),
      }))}
    />
  );
}
