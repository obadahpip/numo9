import { clientMessagesFor } from "./clientMessages";

const all = { web: { a: "A" }, common: { b: "B" }, payroll: { c: "C" } };
const headers = (value: string | null) => ({ get: () => value });

describe("client messages on website pages (Q-01-T09)", () => {
  it("website requests get only the web and common namespaces", () => {
    expect(clientMessagesFor(all, headers("en-CA"))).toEqual({
      web: { a: "A" },
      common: { b: "B" },
    });
  });
  it("app requests get the whole catalogue", () => {
    expect(clientMessagesFor(all, headers(null))).toBe(all);
  });
});
