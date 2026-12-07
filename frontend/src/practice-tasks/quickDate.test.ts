import { parseQuickDate, todayIn } from "./quickDate";

/**
 * O-06-T09 — natural due dates. Acceptance: "fri" resolves to the coming Friday in the
 * organisation's time zone.
 */

const TORONTO = "America/Toronto";
const MONDAY = new Date("2026-12-07T15:00:00Z"); // Mon 7 Dec 2026, 10 a.m. in Toronto

it("'fri' is the coming Friday in the organisation's time zone", () => {
  expect(
    parseQuickDate("Prepare HST return for Maple fri", { timeZone: TORONTO, now: MONDAY }),
  ).toEqual({
    title: "Prepare HST return for Maple",
    due: "2026-12-11",
  });
  expect(parseQuickDate("Friday: call Ana", { timeZone: TORONTO, now: MONDAY }).due).toBe(
    "2026-12-11",
  );
  // Friday 10 p.m. in Toronto is already Saturday in UTC: "fri" is today in Toronto, not next week
  const fridayNight = new Date("2026-12-12T03:00:00Z");
  expect(todayIn(TORONTO, fridayNight)).toEqual({ y: 2026, m: 12, d: 11 });
  expect(parseQuickDate("Close books fri", { timeZone: TORONTO, now: fridayNight }).due).toBe(
    "2026-12-11",
  );
  expect(parseQuickDate("Close books fri", { timeZone: "UTC", now: fridayNight }).due).toBe(
    "2026-12-18",
  );
  expect(parseQuickDate("Close books tomorrow", { timeZone: TORONTO, now: fridayNight }).due).toBe(
    "2026-12-12",
  );
  expect(parseQuickDate("Close books tomorrow", { timeZone: "UTC", now: fridayNight }).due).toBe(
    "2026-12-13",
  );
});

it("reads ISO dates, day + month, relative days and strips them from the title", () => {
  const at = { timeZone: TORONTO, now: MONDAY };
  expect(parseQuickDate("Payroll remittance 2026-11-14", at)).toEqual({
    title: "Payroll remittance",
    due: "2026-11-14",
  });
  expect(parseQuickDate("T4 slips by 14 feb", at)).toEqual({
    title: "T4 slips",
    due: "2027-02-14",
  });
  expect(parseQuickDate("Call client in 3 days", at)).toEqual({
    title: "Call client",
    due: "2026-12-10",
  });
  expect(parseQuickDate("Review next monday", at).due).toBe("2026-12-14");
  expect(parseQuickDate("  Reconcile   November  ", at)).toEqual({
    title: "Reconcile November",
    due: null,
  });
});

it("reads French dates for fr-CA", () => {
  expect(
    parseQuickDate("Préparer la déclaration vendredi", {
      timeZone: TORONTO,
      now: MONDAY,
      locale: "fr-CA",
    }),
  ).toEqual({ title: "Préparer la déclaration", due: "2026-12-11" });
});
