import { checkSin, formatSinInput, isTemporarySin, luhnValid, sinDigits } from "./sin";

/** M-01-T14 — SIN input helpers: format as typed, Luhn check digit, temporary SIN. */
it("formats as typed and keeps nine digits", () => {
  expect(formatSinInput("046")).toBe("046");
  expect(formatSinInput("0464")).toBe("046 4");
  expect(formatSinInput("046-454-2861234")).toBe("046 454 286");
  expect(sinDigits("046 454 286")).toBe("046454286");
});

it("checks the CRA check digit", () => {
  expect(luhnValid("046454286")).toBe(true);
  expect(checkSin("046 454 286")).toBe("valid");
  expect(checkSin("046 454 287")).toBe("invalid");
  expect(checkSin("046 45")).toBe("incomplete");
  expect(checkSin("")).toBe("empty");
  expect(checkSin("000 000 000")).toBe("invalid");
  expect(isTemporarySin("912 345 675")).toBe(true);
  expect(isTemporarySin("046 454 286")).toBe(false);
});
