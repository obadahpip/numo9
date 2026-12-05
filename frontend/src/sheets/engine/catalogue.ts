/**
 * The function catalogue the formula bar offers (L-01-T07): every function of the registry with
 * its arguments and one-line descriptions (spec §7). Adding a function: spec §8 checklist.
 */
import { defineMessages, type MessageDescriptor } from "@/i18n";

import { FUNCTIONS } from "./functions";

const fn = defineMessages({
  sum: { id: "sheets.fn.sum", defaultMessage: "Adds numbers and ranges", description: "SUM" },
  sumif: {
    id: "sheets.fn.sumif",
    defaultMessage: "Adds the cells that match a condition",
    description: "SUMIF",
  },
  average: {
    id: "sheets.fn.average",
    defaultMessage: "The average of numbers and ranges",
    description: "AVERAGE",
  },
  count: { id: "sheets.fn.count", defaultMessage: "Counts the numbers", description: "COUNT" },
  counta: {
    id: "sheets.fn.counta",
    defaultMessage: "Counts the cells that aren't empty",
    description: "COUNTA",
  },
  min: { id: "sheets.fn.min", defaultMessage: "The smallest number", description: "MIN" },
  max: { id: "sheets.fn.max", defaultMessage: "The largest number", description: "MAX" },
  abs: { id: "sheets.fn.abs", defaultMessage: "The number without its sign", description: "ABS" },
  round: {
    id: "sheets.fn.round",
    defaultMessage: "Rounds to a number of decimals, halves away from zero",
    description: "ROUND",
  },
  if: {
    id: "sheets.fn.if",
    defaultMessage: "One value when a test is true, another when it's false",
    description: "IF",
  },
  iferror: {
    id: "sheets.fn.iferror",
    defaultMessage: "A fallback when a value is an error",
    description: "IFERROR",
  },
  and: { id: "sheets.fn.and", defaultMessage: "TRUE when every test is true", description: "AND" },
  or: { id: "sheets.fn.or", defaultMessage: "TRUE when any test is true", description: "OR" },
  not: { id: "sheets.fn.not", defaultMessage: "The opposite of a test", description: "NOT" },
  vlookup: {
    id: "sheets.fn.vlookup",
    defaultMessage: "Finds a value in the first column of a table and returns a column of its row",
    description: "VLOOKUP",
  },
  xlookup: {
    id: "sheets.fn.xlookup",
    defaultMessage: "Finds a value in one range and returns the matching value of another",
    description: "XLOOKUP",
  },
  gl: {
    id: "sheets.fn.gl",
    defaultMessage: "Ledger movement of an account or code range between two dates",
    description: "GL (ledger function)",
  },
  glbal: {
    id: "sheets.fn.glbal",
    defaultMessage: "Ledger balance of an account or code range at a date",
    description: "GLBAL (ledger function)",
  },
  tb: {
    id: "sheets.fn.tb",
    defaultMessage: "Trial balance of a range of account codes at a date",
    description: "TB (ledger function)",
  },
  gltax: {
    id: "sheets.fn.gltax",
    defaultMessage: "Tax posted with a tax code between two dates",
    description: "GLTAX (ledger function)",
  },
  assetnbv: {
    id: "sheets.fn.assetnbv",
    defaultMessage: "Net book value of the fixed assets of a type at a date",
    description: "ASSETNBV (ledger function)",
  },
});

const arg = defineMessages({
  number: { id: "sheets.arg.number", defaultMessage: "number", description: "Argument name" },
  numberAbout: {
    id: "sheets.arg.numberAbout",
    defaultMessage: "a number, a cell or a range",
    description: "Argument explanation",
  },
  value: { id: "sheets.arg.value", defaultMessage: "value", description: "Argument name" },
  valueAbout: {
    id: "sheets.arg.valueAbout",
    defaultMessage: "any value, cell or range",
    description: "Argument explanation",
  },
  range: { id: "sheets.arg.range", defaultMessage: "range", description: "Argument name" },
  rangeAbout: {
    id: "sheets.arg.rangeAbout",
    defaultMessage: "the cells the condition is tested on",
    description: "Argument explanation (SUMIF)",
  },
  criteria: { id: "sheets.arg.criteria", defaultMessage: "criteria", description: "Argument name" },
  criteriaAbout: {
    id: "sheets.arg.criteriaAbout",
    defaultMessage: 'the condition, e.g. "Rent", ">500" or "<>"',
    description: "Argument explanation (SUMIF)",
  },
  sumRange: {
    id: "sheets.arg.sumRange",
    defaultMessage: "sum_range",
    description: "Argument name (SUMIF)",
  },
  sumRangeAbout: {
    id: "sheets.arg.sumRangeAbout",
    defaultMessage: "the cells to add (default: range)",
    description: "Argument explanation (SUMIF)",
  },
  digits: { id: "sheets.arg.digits", defaultMessage: "digits", description: "Argument name" },
  digitsAbout: {
    id: "sheets.arg.digitsAbout",
    defaultMessage: "decimals to keep; negative rounds to tens, hundreds…",
    description: "Argument explanation (ROUND)",
  },
  test: { id: "sheets.arg.test", defaultMessage: "test", description: "Argument name" },
  testAbout: {
    id: "sheets.arg.testAbout",
    defaultMessage: "something TRUE or FALSE, e.g. A1>100",
    description: "Argument explanation",
  },
  then: { id: "sheets.arg.then", defaultMessage: "value_if_true", description: "Argument name" },
  thenAbout: {
    id: "sheets.arg.thenAbout",
    defaultMessage: "the result when the test is true",
    description: "Argument explanation (IF)",
  },
  otherwise: {
    id: "sheets.arg.otherwise",
    defaultMessage: "value_if_false",
    description: "Argument name",
  },
  otherwiseAbout: {
    id: "sheets.arg.otherwiseAbout",
    defaultMessage: "the result when the test is false (default FALSE)",
    description: "Argument explanation (IF)",
  },
  fallback: {
    id: "sheets.arg.fallback",
    defaultMessage: "value_if_error",
    description: "Argument name",
  },
  fallbackAbout: {
    id: "sheets.arg.fallbackAbout",
    defaultMessage: "the result when the value is an error",
    description: "Argument explanation (IFERROR)",
  },
  lookup: { id: "sheets.arg.lookup", defaultMessage: "lookup_value", description: "Argument name" },
  lookupAbout: {
    id: "sheets.arg.lookupAbout",
    defaultMessage: "the value to find",
    description: "Argument explanation",
  },
  table: { id: "sheets.arg.table", defaultMessage: "table", description: "Argument name" },
  tableAbout: {
    id: "sheets.arg.tableAbout",
    defaultMessage: "the cells to search; the first column holds the keys",
    description: "Argument explanation (VLOOKUP)",
  },
  col: { id: "sheets.arg.col", defaultMessage: "col", description: "Argument name" },
  colAbout: {
    id: "sheets.arg.colAbout",
    defaultMessage: "which column of the table to return (1 = first)",
    description: "Argument explanation (VLOOKUP)",
  },
  approximate: {
    id: "sheets.arg.approximate",
    defaultMessage: "approximate",
    description: "Argument name",
  },
  approximateAbout: {
    id: "sheets.arg.approximateAbout",
    defaultMessage: "TRUE (default): the closest smaller key in sorted keys; FALSE: exact",
    description: "Argument explanation (VLOOKUP)",
  },
  lookupArray: {
    id: "sheets.arg.lookupArray",
    defaultMessage: "lookup_array",
    description: "Argument name",
  },
  lookupArrayAbout: {
    id: "sheets.arg.lookupArrayAbout",
    defaultMessage: "one row or one column to search",
    description: "Argument explanation (XLOOKUP)",
  },
  returnArray: {
    id: "sheets.arg.returnArray",
    defaultMessage: "return_array",
    description: "Argument name",
  },
  returnArrayAbout: {
    id: "sheets.arg.returnArrayAbout",
    defaultMessage: "the row or column to return from, the same length",
    description: "Argument explanation (XLOOKUP)",
  },
  notFound: {
    id: "sheets.arg.notFound",
    defaultMessage: "if_not_found",
    description: "Argument name",
  },
  notFoundAbout: {
    id: "sheets.arg.notFoundAbout",
    defaultMessage: "the result when nothing matches (default #N/A)",
    description: "Argument explanation (XLOOKUP)",
  },
  matchMode: {
    id: "sheets.arg.matchMode",
    defaultMessage: "match_mode",
    description: "Argument name",
  },
  matchModeAbout: {
    id: "sheets.arg.matchModeAbout",
    defaultMessage: "0 exact (default), -1 exact or next smaller, 1 exact or next larger",
    description: "Argument explanation (XLOOKUP)",
  },
  searchMode: {
    id: "sheets.arg.searchMode",
    defaultMessage: "search_mode",
    description: "Argument name",
  },
  searchModeAbout: {
    id: "sheets.arg.searchModeAbout",
    defaultMessage: "1 first to last (default), -1 last to first",
    description: "Argument explanation (XLOOKUP)",
  },
  account: { id: "sheets.arg.account", defaultMessage: "account", description: "Argument name" },
  accountAbout: {
    id: "sheets.arg.accountAbout",
    defaultMessage: 'an account code "5000" or a range "5000:5999"',
    description: "Argument explanation (GL, GLBAL)",
  },
  accountRange: {
    id: "sheets.arg.accountRange",
    defaultMessage: "account_range",
    description: "Argument name (TB)",
  },
  accountRangeAbout: {
    id: "sheets.arg.accountRangeAbout",
    defaultMessage: 'a range of codes "1000:1999", one code, or "*" for every account',
    description: "Argument explanation (TB)",
  },
  from: { id: "sheets.arg.from", defaultMessage: "from", description: "Argument name" },
  fromAbout: {
    id: "sheets.arg.fromAbout",
    defaultMessage: 'the first day, a date or "2026-01-01"',
    description: "Argument explanation",
  },
  to: { id: "sheets.arg.to", defaultMessage: "to", description: "Argument name" },
  toAbout: {
    id: "sheets.arg.toAbout",
    defaultMessage: 'the last day, a date or "2026-12-31"',
    description: "Argument explanation",
  },
  date: { id: "sheets.arg.date", defaultMessage: "date", description: "Argument name" },
  dateAbout: {
    id: "sheets.arg.dateAbout",
    defaultMessage: 'the day of the balance, a date or "2026-12-31"',
    description: "Argument explanation",
  },
  book: { id: "sheets.arg.book", defaultMessage: "book", description: "Argument name" },
  bookAbout: {
    id: "sheets.arg.bookAbout",
    defaultMessage: '"accounting" (default), "tax" or "both"',
    description: "Argument explanation (ledger functions)",
  },
  taxCode: { id: "sheets.arg.taxCode", defaultMessage: "code", description: "Argument name" },
  taxCodeAbout: {
    id: "sheets.arg.taxCodeAbout",
    defaultMessage: 'a tax code "sales.ON.standard" or a tax "gst_hst", "qst", "pst"',
    description: "Argument explanation (GLTAX)",
  },
  assetType: { id: "sheets.arg.assetType", defaultMessage: "type", description: "Argument name" },
  assetTypeAbout: {
    id: "sheets.arg.assetTypeAbout",
    defaultMessage: 'an asset type, "*" for all; in the tax book also a CCA class "8"',
    description: "Argument explanation (ASSETNBV)",
  },
});

export interface FunctionArg {
  name: MessageDescriptor;
  about: MessageDescriptor;
  optional?: boolean;
  /** The argument repeats (SUM(number, …)). */
  repeat?: boolean;
}

export interface FunctionDoc {
  name: string;
  description: MessageDescriptor;
  args: FunctionArg[];
}

const numbers: FunctionArg[] = [{ name: arg.number, about: arg.numberAbout, repeat: true }];
const values: FunctionArg[] = [{ name: arg.value, about: arg.valueAbout, repeat: true }];
const tests: FunctionArg[] = [{ name: arg.test, about: arg.testAbout, repeat: true }];

const book: FunctionArg = { name: arg.book, about: arg.bookAbout, optional: true };

export const FUNCTION_DOCS: readonly FunctionDoc[] = [
  { name: "ABS", description: fn.abs, args: [{ name: arg.number, about: arg.numberAbout }] },
  { name: "AND", description: fn.and, args: tests },
  {
    name: "ASSETNBV",
    description: fn.assetnbv,
    args: [
      { name: arg.assetType, about: arg.assetTypeAbout },
      { name: arg.date, about: arg.dateAbout },
      book,
    ],
  },
  { name: "AVERAGE", description: fn.average, args: numbers },
  { name: "COUNT", description: fn.count, args: values },
  { name: "COUNTA", description: fn.counta, args: values },
  {
    name: "GL",
    description: fn.gl,
    args: [
      { name: arg.account, about: arg.accountAbout },
      { name: arg.from, about: arg.fromAbout },
      { name: arg.to, about: arg.toAbout },
      book,
    ],
  },
  {
    name: "GLBAL",
    description: fn.glbal,
    args: [
      { name: arg.account, about: arg.accountAbout },
      { name: arg.date, about: arg.dateAbout },
      book,
    ],
  },
  {
    name: "GLTAX",
    description: fn.gltax,
    args: [
      { name: arg.taxCode, about: arg.taxCodeAbout },
      { name: arg.from, about: arg.fromAbout },
      { name: arg.to, about: arg.toAbout },
    ],
  },
  {
    name: "IF",
    description: fn.if,
    args: [
      { name: arg.test, about: arg.testAbout },
      { name: arg.then, about: arg.thenAbout },
      { name: arg.otherwise, about: arg.otherwiseAbout, optional: true },
    ],
  },
  {
    name: "IFERROR",
    description: fn.iferror,
    args: [
      { name: arg.value, about: arg.valueAbout },
      { name: arg.fallback, about: arg.fallbackAbout },
    ],
  },
  { name: "MAX", description: fn.max, args: numbers },
  { name: "MIN", description: fn.min, args: numbers },
  { name: "NOT", description: fn.not, args: [{ name: arg.test, about: arg.testAbout }] },
  { name: "OR", description: fn.or, args: tests },
  {
    name: "ROUND",
    description: fn.round,
    args: [
      { name: arg.number, about: arg.numberAbout },
      { name: arg.digits, about: arg.digitsAbout },
    ],
  },
  { name: "SUM", description: fn.sum, args: numbers },
  {
    name: "SUMIF",
    description: fn.sumif,
    args: [
      { name: arg.range, about: arg.rangeAbout },
      { name: arg.criteria, about: arg.criteriaAbout },
      { name: arg.sumRange, about: arg.sumRangeAbout, optional: true },
    ],
  },
  {
    name: "TB",
    description: fn.tb,
    args: [
      { name: arg.accountRange, about: arg.accountRangeAbout },
      { name: arg.date, about: arg.dateAbout },
      book,
    ],
  },
  {
    name: "VLOOKUP",
    description: fn.vlookup,
    args: [
      { name: arg.lookup, about: arg.lookupAbout },
      { name: arg.table, about: arg.tableAbout },
      { name: arg.col, about: arg.colAbout },
      { name: arg.approximate, about: arg.approximateAbout, optional: true },
    ],
  },
  {
    name: "XLOOKUP",
    description: fn.xlookup,
    args: [
      { name: arg.lookup, about: arg.lookupAbout },
      { name: arg.lookupArray, about: arg.lookupArrayAbout },
      { name: arg.returnArray, about: arg.returnArrayAbout },
      { name: arg.notFound, about: arg.notFoundAbout, optional: true },
      { name: arg.matchMode, about: arg.matchModeAbout, optional: true },
      { name: arg.searchMode, about: arg.searchModeAbout, optional: true },
    ],
  },
];

export const functionDoc = (name: string) => FUNCTION_DOCS.find((doc) => doc.name === name);

/** Functions of the registry without a catalogue entry (a test keeps this empty). */
export const undocumented = () => [...FUNCTIONS.keys()].filter((name) => !functionDoc(name));

/** Catalogue functions whose name starts with `prefix` (any case), A → Z. */
export function suggest(prefix: string): FunctionDoc[] {
  const wanted = prefix.toUpperCase();
  if (!wanted) return [];
  return FUNCTION_DOCS.filter((doc) => doc.name.startsWith(wanted));
}

export interface FormulaContext {
  /** The function name being typed at the caret, and where it starts. */
  prefix?: { text: string; start: number };
  /** The innermost function call around the caret and the argument the caret is in (0-based). */
  call?: { name: string; arg: number };
}

/** What the caret is in, for autocomplete and argument hints. */
export function formulaContext(text: string, caret: number): FormulaContext {
  if (!text.startsWith("=")) return {};
  const before = text.slice(0, caret);
  const frames: { name: string | null; arg: number }[] = [];
  let inString = false;
  let quoted = false;
  for (let i = 1; i < before.length; i += 1) {
    const ch = before[i]!;
    if (inString) {
      if (ch === '"') inString = false;
      continue;
    }
    if (quoted) {
      if (ch === "'") quoted = false;
      continue;
    }
    if (ch === '"') inString = true;
    else if (ch === "'") quoted = true;
    else if (ch === "(") {
      const name = /([A-Za-z_][A-Za-z0-9_.]*)\s*$/.exec(before.slice(0, i))?.[1];
      frames.push({ name: name ? name.toUpperCase() : null, arg: 0 });
    } else if (ch === ")") frames.pop();
    else if (ch === "," && frames.length) frames[frames.length - 1]!.arg += 1;
  }
  const context: FormulaContext = {};
  if (inString || quoted) return context;
  const word = /([A-Za-z_][A-Za-z0-9_.]*)$/.exec(before);
  if (word) {
    const start = before.length - word[1]!.length;
    const previous = before[start - 1] ?? "";
    if (!/[A-Za-z0-9_.$!:]/.test(previous) && suggest(word[1]!).length) {
      context.prefix = { text: word[1]!, start };
    }
  }
  for (let i = frames.length - 1; i >= 0; i -= 1) {
    const frame = frames[i]!;
    if (frame.name && functionDoc(frame.name)) {
      context.call = { name: frame.name, arg: frame.arg };
      break;
    }
  }
  return context;
}
