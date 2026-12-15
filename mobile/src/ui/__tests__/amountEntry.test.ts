import { applyAmountKey, entryToCents, parseAmountInput, type AmountKey } from "..";

const type = (...keys: AmountKey[]) => keys.reduce(applyAmountKey, "");

test("automatic decimal: digits fill in from the cents", () => {
  expect(entryToCents(type("1", "0", "1", "7", "0", "0"))).toBe(101700);
  expect(entryToCents(type("5"))).toBe(5);
  expect(entryToCents(type("0", "0", "5"))).toBe(5); // no leading zeros
  expect(entryToCents(type("1", "00"))).toBe(100);
  expect(entryToCents(type())).toBe(0);
});

test("separator key switches to dollars + up to two decimals", () => {
  expect(entryToCents(type("1", "2", "sep", "5"))).toBe(1250);
  expect(entryToCents(type("1", "2", "sep", "5", "0", "9"))).toBe(1250); // third decimal ignored
  expect(entryToCents(type("sep", "9", "9"))).toBe(99);
  expect(entryToCents(type("1", "sep", "sep", "1"))).toBe(110); // second separator ignored
});

test("backspace, clear and the length cap", () => {
  expect(entryToCents(type("1", "2", "3", "back"))).toBe(12);
  expect(type("1", "2", "sep", "back")).toBe("12");
  expect(type("1", "2", "clear")).toBe("");
  const many = type(...Array.from({ length: 20 }, () => "9" as const));
  expect(many.length).toBe(11);
});

test.each([
  ["12,50", "fr-CA", 1250],
  ["12,5", "fr-CA", 1250],
  ["1 017,50", "fr-CA", 101750],
  ["1 017,50 $", "fr-CA", 101750],
  ["1.017,50", "fr-CA", 101750],
  ["12,50", "en-CA", 1250], // a decimal comma is accepted in English too
  ["1,017", "en-CA", 101700], // English thousands
  ["1,017", "fr-CA", null], // three decimals: ambiguous in French money → no guess
  ["1,017.50", "en-CA", 101750],
  ["$1017", "en-CA", 101700],
  ["-12.00", "en-CA", -1200],
  ["(12.00)", "en-CA", -1200],
  ["0", "en-CA", 0],
  ["12.345", "en-CA", null],
  ["abc", "en-CA", null],
  ["1,2,3", "en-CA", null],
  ["", "en-CA", null],
] as const)("parseAmountInput(%j, %s) = %s", (text, locale, cents) => {
  expect(parseAmountInput(text, locale)).toBe(cents);
});
