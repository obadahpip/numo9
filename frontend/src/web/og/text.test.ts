import { lookup, ogTexts } from "./text";

describe("Open Graph texts (Q-01-T21)", () => {
  it("reads a nested key and fills {name} arguments", () => {
    const catalogue = { web: { a: { title: "Hello {name}" } } };
    expect(lookup(catalogue, "web.a.title", { name: "Dana" })).toBe("Hello Dana");
    expect(lookup(catalogue, "web.a.missing")).toBe("web.a.missing");
  });

  it("speaks the page's language", async () => {
    const [en] = await ogTexts("en", ["web.home.heroTitle"]);
    const [fr] = await ogTexts("fr", ["web.home.heroTitle"]);
    expect(en).toBe("Canadian books, taxes and payroll in one place.");
    expect(fr).toContain("paie");
  });
});
