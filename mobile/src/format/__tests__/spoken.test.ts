import { numberWords, spokenMoney } from "..";

test("English number words", () => {
  expect(numberWords(0, "en-CA")).toBe("zero");
  expect(numberWords(17, "en-CA")).toBe("seventeen");
  expect(numberWords(45, "en-CA")).toBe("forty-five");
  expect(numberWords(1017, "en-CA")).toBe("one thousand seventeen");
  expect(numberWords(250_300, "en-CA")).toBe("two hundred fifty thousand three hundred");
  expect(numberWords(2_000_001, "en-CA")).toBe("two million one");
});

test("French number words (traditional spelling)", () => {
  const cases: [number, string][] = [
    [0, "zéro"],
    [1, "un"],
    [17, "dix-sept"],
    [21, "vingt et un"],
    [71, "soixante et onze"],
    [72, "soixante-douze"],
    [80, "quatre-vingts"],
    [81, "quatre-vingt-un"],
    [91, "quatre-vingt-onze"],
    [99, "quatre-vingt-dix-neuf"],
    [100, "cent"],
    [200, "deux cents"],
    [201, "deux cent un"],
    [1000, "mille"],
    [1017, "mille dix-sept"],
    [2000, "deux mille"],
    [80_000, "quatre-vingt mille"],
    [200_000, "deux cent mille"],
    [1_000_000, "un million"],
    [200_000_000, "deux cents millions"],
    [3_000_000_000, "trois milliards"],
  ];
  for (const [n, words] of cases) expect(numberWords(n, "fr-CA")).toBe(words);
});

test("spoken money in English", () => {
  expect(spokenMoney("1017.00", "en-CA")).toBe("one thousand seventeen dollars");
  expect(spokenMoney({ cents: 101750 }, "en-CA")).toBe(
    "one thousand seventeen dollars and fifty cents",
  );
  expect(spokenMoney("1.01", "en-CA")).toBe("one dollar and one cent");
  expect(spokenMoney("0", "en-CA")).toBe("zero dollars");
  expect(spokenMoney("-12.00", "en-CA")).toBe("minus twelve dollars");
  expect(spokenMoney("0.99", "en-CA")).toBe("zero dollars and ninety-nine cents");
  expect(spokenMoney("5", "en-CA", { currency: "USD" })).toBe("five US dollars");
  expect(spokenMoney("2.50", "en-CA", { currency: "GBP" })).toBe("two pounds and fifty pence");
  expect(spokenMoney("3", "en-CA", { currency: "JPY" })).toBe("three JPY");
});

test("spoken money in French", () => {
  expect(spokenMoney("1017.00", "fr-CA")).toBe("mille dix-sept dollars");
  expect(spokenMoney("-12.50", "fr-CA")).toBe("moins douze dollars et cinquante cents");
  expect(spokenMoney("0", "fr-CA")).toBe("zéro dollar");
  expect(spokenMoney("1.01", "fr-CA")).toBe("un dollar et un cent");
  expect(spokenMoney("2000000", "fr-CA")).toBe("deux millions de dollars");
  expect(spokenMoney("80", "fr-CA")).toBe("quatre-vingts dollars");
  expect(spokenMoney("10", "fr-CA", { currency: "USD" })).toBe("dix dollars américains");
});
