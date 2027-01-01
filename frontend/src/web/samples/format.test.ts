import { sampleFormats } from "./format";

/** Z-03 — the sample papers of the website: one kind of space, whatever ICU the machine has. */
describe("sampleFormats", () => {
  it("writes figures and dates of each language", () => {
    const en = sampleFormats("en-CA");
    expect(en.cad(8588)).toBe("$8,588.00");
    expect(en.number(13310)).toBe("13,310.00");
    expect(en.count(1000)).toBe("1,000");
    expect(en.day("2027-01-22")).toMatch(/^Jan\.? 22$/);
    const fr = sampleFormats("fr-CA");
    expect(fr.cad(8588)).toBe("8\u00a0588,00\u00a0$");
    expect(fr.percent(0.0699)).toBe("6,99\u00a0%");
    expect(fr.day("2027-01-22")).toMatch(/^22 janv\.?$/);
  });

  it("never leaves a thin or narrow space, which servers and browsers disagree on", () => {
    for (const locale of ["en-CA", "fr-CA"]) {
      const f = sampleFormats(locale);
      const text = [f.cad(13310.5), f.number(13310.5), f.count(13310), f.percent(0.05)].join("|");
      expect(text).not.toMatch(/[\u2009\u202f]/);
      expect(f.range("2026-10-01", "2026-12-31")).not.toMatch(/[\u00a0\u2009\u202f]/);
    }
  });
});
