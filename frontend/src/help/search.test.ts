import index from "./guides-index.json";
import { docsUrl, fold, searchGuides, type GuideSection } from "./search";

/** T-04-T14 — Help search over the generated guides index. */
const sections = index as GuideSection[];

it("finds the lock-date guide section first for “lock date” (acceptance)", () => {
  const [first] = searchGuides(sections, "lock date");
  expect(first?.url).toBe("guides/organisation-admin/#lock-dates");
  expect(first?.section).toBe("Lock dates");
});

it("needs every word, ignores accents and case, matches word starts", () => {
  const sample: GuideSection[] = [
    { page: "Guide", section: "Québec QST return", url: "a/#q", text: "" },
    { page: "Guide", section: "Revising invoices", url: "b/#r", text: "Change after sending" },
  ];
  expect(searchGuides(sample, "QUEBEC qst").map((h) => h.url)).toEqual(["a/#q"]);
  expect(searchGuides(sample, "revis").map((h) => h.url)).toEqual(["b/#r"]);
  expect(searchGuides(sample, "revis quebec")).toEqual([]);
  expect(searchGuides(sample, "   ")).toEqual([]);
  expect(fold("Déjà")).toBe("deja");
});

it("ranks heading matches above text matches and limits the list", () => {
  const sample: GuideSection[] = [
    { page: "P", section: "Other", url: "x/#1", text: "pay run mentioned" },
    { page: "P", section: "Pay run", url: "x/#2", text: "" },
  ];
  expect(searchGuides(sample, "pay run").map((h) => h.url)).toEqual(["x/#2", "x/#1"]);
  expect(searchGuides(sections, "invoice", 3)).toHaveLength(3);
});

it("builds documentation URLs on the configured base", () => {
  expect(docsUrl("guides/#x", "https://docs.example.test/")).toBe(
    "https://docs.example.test/guides/#x",
  );
  expect(docsUrl("/guides/")).toBe("/docs/guides/");
});
