import { formatElapsed, formatMinutes, parseDuration } from "./duration";

/** J-02-T08 — "1:30" and "1.5" both store 90 minutes (the same rules as the API). */
describe("parseDuration (J-02-T08)", () => {
  it.each([
    ["1:30", 90],
    ["1.5", 90],
    ["1,5", 90],
    ["1h30", 90],
    ["1 h 30", 90],
    ["90m", 90],
    ["90 min", 90],
    ["2", 120],
    ["0.33", 20],
    [".5", 30],
    ["1h", 60],
    ["2hrs 15m", 135],
    [" 7:30 ", 450],
  ])("reads %s as %i minutes", (text, minutes) => {
    expect(parseDuration(text)).toBe(minutes);
  });

  it.each(["", "abc", "-1", "1:75", "1..5"])("refuses %j", (text) => {
    expect(parseDuration(text)).toBeNull();
  });

  it("formats minutes and elapsed seconds", () => {
    expect(formatMinutes(90)).toBe("1:30");
    expect(formatMinutes(0)).toBe("0:00");
    expect(formatMinutes(1890)).toBe("31:30");
    expect(formatElapsed(5050)).toBe("1:24:10");
  });
});
