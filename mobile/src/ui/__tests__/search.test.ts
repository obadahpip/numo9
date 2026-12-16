import { editDistance, matchScore, normalizeSearch, searchItems } from "..";

const accounts = [
  { label: "Chèques — compte courant", keywords: ["1000"] },
  { label: "Insurance", description: "Expense" },
  { label: "Québec — TVQ à payer" },
  { label: "Office supplies" },
  { label: "Petty cash" },
];

test("accents, case and apostrophes are ignored", () => {
  expect(normalizeSearch("  Québec  TVQ ")).toBe("quebec tvq");
  expect(normalizeSearch("Aujourd’hui")).toBe("aujourd'hui");
  expect(searchItems(accounts, "quebec").map((a) => a.label)).toEqual(["Québec — TVQ à payer"]);
  expect(searchItems(accounts, "CHEQUES")[0]?.label).toBe("Chèques — compte courant");
});

test("typos are tolerated (1 per 4+ letter word, 2 for 8+)", () => {
  expect(editDistance("insurnace", "insurance")).toBe(1); // swap
  expect(searchItems(accounts, "insurnace").map((a) => a.label)).toEqual(["Insurance"]);
  expect(searchItems(accounts, "ofice").map((a) => a.label)).toEqual(["Office supplies"]);
  expect(searchItems(accounts, "pety cash").map((a) => a.label)).toEqual(["Petty cash"]);
  expect(searchItems(accounts, "xyz")).toEqual([]);
  expect(matchScore("Tax", "tox")).toBe(0); // short words must match exactly
});

test("keywords and descriptions match; prefix ranks first; empty query = all", () => {
  expect(searchItems(accounts, "1000")[0]?.label).toBe("Chèques — compte courant");
  expect(searchItems(accounts, "expense")[0]?.label).toBe("Insurance");
  const ranked = searchItems([{ label: "Cash on hand" }, { label: "Petty cash" }], "cash");
  expect(ranked.map((a) => a.label)).toEqual(["Cash on hand", "Petty cash"]);
  expect(searchItems(accounts, "  ")).toHaveLength(accounts.length);
});
