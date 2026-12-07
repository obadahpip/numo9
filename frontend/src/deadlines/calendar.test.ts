import { addDays, addMonths, monthGrid, range, startOfWeek, step, weekday } from "./calendar";

/** O-04-T14 — the calendar's date arithmetic (UTC, Monday-first weeks). */
it("adds days and months, clipping to the month's end", () => {
  expect(addDays("2026-12-31", 1)).toBe("2027-01-01");
  expect(addMonths("2026-01-31", 1)).toBe("2026-02-28");
  expect(addMonths("2028-01-31", 1)).toBe("2028-02-29");
  expect(addMonths("2026-03-15", -3)).toBe("2025-12-15");
});

it("weeks start on Monday", () => {
  expect(weekday("2026-07-20")).toBe(0); // Monday
  expect(weekday("2026-07-26")).toBe(6); // Sunday
  expect(startOfWeek("2026-07-26")).toBe("2026-07-20");
});

it("the month grid covers the month in whole weeks", () => {
  const weeks = monthGrid("2026-07-20");
  expect(weeks[0]![0]).toBe("2026-06-29");
  expect(weeks.at(-1)![6]).toBe("2026-08-02");
  expect(weeks).toHaveLength(5);
  expect(monthGrid("2027-02-10")).toHaveLength(4); // Feb 2027: Monday 1st, 28 days
  expect(monthGrid("2026-02-10")).toHaveLength(5); // Feb 2026 starts on a Sunday
});

it("ranges and steps per view", () => {
  expect(range("week", "2026-07-22")).toEqual({ from: "2026-07-20", to: "2026-07-26" });
  expect(range("month", "2026-07-22")).toEqual({ from: "2026-06-29", to: "2026-08-02" });
  expect(range("agenda", "2026-07-20")).toEqual({ from: "2026-07-13", to: "2026-09-18" });
  expect(step("month", "2026-07-31", 1)).toBe("2026-08-01");
  expect(step("week", "2026-07-20", -1)).toBe("2026-07-13");
  expect(step("agenda", "2026-07-20", 1)).toBe("2026-08-19");
});
