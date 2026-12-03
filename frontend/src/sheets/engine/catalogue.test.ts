import { formulaContext, suggest, undocumented } from "./catalogue";

/** L-01-T07 — function catalogue, autocomplete and the argument the caret is in. */
describe("formula bar catalogue (L-01-T07)", () => {
  it('"=SU" suggests SUM and SUMIF', () => {
    expect(suggest("SU").map((d) => d.name)).toEqual(["SUM", "SUMIF"]);
    expect(formulaContext("=SU", 3).prefix).toEqual({ text: "SU", start: 1 });
    expect(formulaContext("=su", 3).prefix?.text).toBe("su");
  });

  it("documents every function of the engine", () => {
    expect(undocumented()).toEqual([]);
  });

  it("knows the call and the argument under the caret", () => {
    expect(formulaContext("=SUMIF(A1:A9,", 13).call).toEqual({ name: "SUMIF", arg: 1 });
    expect(formulaContext('=IF(A1=",",ROUND(B1,', 20).call).toEqual({ name: "ROUND", arg: 1 });
    expect(formulaContext("=IF(ROUND(B1,2),", 16).call).toEqual({ name: "IF", arg: 1 });
    expect(formulaContext("=SUM(A1)+", 9).call).toBeUndefined();
  });

  it("doesn't suggest inside references, text or plain values", () => {
    expect(formulaContext("=A", 2).prefix?.text).toBe("A"); // ABS, AND, AVERAGE
    expect(formulaContext("=Rates!A", 8).prefix).toBeUndefined();
    expect(formulaContext('="SU', 4).prefix).toBeUndefined();
    expect(formulaContext("SU", 2)).toEqual({});
    expect(formulaContext("=B2:SU", 6).prefix).toBeUndefined();
    expect(formulaContext("=QQ", 3).prefix).toBeUndefined();
  });
});
