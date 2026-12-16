import {
  addDays,
  daysBetween,
  formatDate,
  formatDateTime,
  formatPercent,
  formatRelative,
  formatTime,
  isIsoDate,
  todayIn,
} from "..";

const nb = (text: string) => text.replace(/ /g, " ");
// 2026-11-08 03:30 UTC = Nov 7, 22:30 in Toronto, Nov 7, 19:30 in Vancouver, Nov 8 in Halifax+1.
const late = new Date("2026-11-08T03:30:00Z");

test("calendar dates never shift; web format by default", () => {
  expect(formatDate("2026-10-26", "en-CA")).toBe("26 Oct 2026");
  expect(formatDate("2026-10-26", "fr-CA")).toBe("26 oct. 2026");
  expect(formatDate("2026-10-26", "en-CA", { style: "long" })).toBe("October 26, 2026");
  expect(formatDate("2026-10-26", "fr-CA", { style: "long" })).toBe("26 octobre 2026");
  expect(formatDate("2026-10-26", "fr-CA", { style: "short" })).toBe("2026-10-26");
  expect(formatDate("2026-10-26", "en-CA", { timeZone: "Pacific/Kiritimati" })).toBe("26 Oct 2026");
  expect(() => formatDate("2026-02-30", "en-CA")).toThrow(RangeError);
});

test("instants are shown in the organisation's time zone", () => {
  expect(formatDate(late, "en-CA", { timeZone: "America/Toronto" })).toBe("7 Nov 2026");
  expect(formatDate(late, "en-CA", { timeZone: "America/Halifax" })).toBe("7 Nov 2026");
  expect(formatDate(late, "en-CA", { timeZone: "Europe/Paris" })).toBe("8 Nov 2026");
  expect(formatDate("2026-11-08T03:30:00Z", "fr-CA", { timeZone: "America/Vancouver" })).toBe(
    "7 nov. 2026",
  );
  expect(formatTime(late, "en-CA", { timeZone: "America/Toronto" })).toBe("10:30 p.m.");
  expect(formatTime(late, "fr-CA", { timeZone: "America/Toronto" })).toBe("22 h 30");
  expect(formatTime(late, "en-CA", { timeZone: "America/Toronto", timeFormat: "24h" })).toBe(
    "22:30",
  );
  expect(formatTime("09:05", "fr-CA")).toBe("09 h 05");
  expect(formatDateTime(late, "fr-CA", { timeZone: "America/Toronto" })).toBe(
    "7 nov. 2026, 22 h 30",
  );
  expect(todayIn("America/Toronto", late)).toBe("2026-11-07");
  expect(todayIn("Europe/Paris", late)).toBe("2026-11-08");
});

test("date arithmetic", () => {
  expect(addDays("2026-12-31", 1)).toBe("2027-01-01");
  expect(addDays("2026-03-01", -1)).toBe("2026-02-28");
  expect(daysBetween("2026-11-01", "2026-11-08")).toBe(7);
  expect(isIsoDate("2026-02-29")).toBe(false);
  expect(isIsoDate("2028-02-29")).toBe(true);
});

test("relative calendar dates (in the org's zone)", () => {
  const opts = { now: late, timeZone: "America/Toronto" };
  expect(formatRelative("2026-11-07", "en-CA", opts)).toBe("Today");
  expect(formatRelative("2026-11-06", "en-CA", opts)).toBe("Yesterday");
  expect(formatRelative("2026-11-08", "fr-CA", opts)).toBe("Demain");
  expect(formatRelative("2026-11-04", "en-CA", opts)).toBe("3 days ago");
  expect(formatRelative("2026-11-04", "fr-CA", opts)).toBe("il y a 3 jours");
  expect(formatRelative("2026-11-09", "en-CA", opts)).toBe("in 2 days");
  expect(formatRelative("2026-10-01", "fr-CA", opts)).toBe("1 oct. 2026");
  // Same instant, Paris organisation: it is already the 8th there.
  expect(formatRelative("2026-11-08", "en-CA", { now: late, timeZone: "Europe/Paris" })).toBe(
    "Today",
  );
});

test("relative instants", () => {
  const at = (minutesBefore: number) => new Date(late.getTime() - minutesBefore * 60_000);
  const opts = { now: late, timeZone: "America/Toronto" };
  expect(formatRelative(at(0.5), "en-CA", opts)).toBe("Just now");
  expect(formatRelative(at(5), "en-CA", opts)).toBe("5 min ago");
  expect(formatRelative(at(5), "fr-CA", opts)).toBe("il y a 5 min");
  expect(formatRelative(at(150), "en-CA", opts)).toBe("2 h ago");
  expect(formatRelative(at(24 * 60), "en-CA", opts)).toBe("Yesterday at 10:30 p.m.");
  expect(formatRelative(at(24 * 60), "fr-CA", opts)).toBe("Hier à 22 h 30");
  expect(formatRelative(at(5 * 24 * 60), "en-CA", opts)).toBe("2 Nov 2026");
});

test("percent: ratios and percentage points", () => {
  expect(formatPercent("0.125", "en-CA")).toBe("12.5%");
  expect(formatPercent("0.125", "fr-CA")).toBe(nb("12,5 %"));
  expect(formatPercent("13.000", "en-CA", { points: true })).toBe("13%");
  expect(formatPercent("14.975", "fr-CA", { points: true, maxFractionDigits: 3 })).toBe(
    nb("14,975 %"),
  );
  expect(formatPercent("0.5", "en-CA", { points: true })).toBe("0.5%");
  expect(formatPercent("-7", "en-CA", { points: true })).toBe("-7%");
  expect(formatPercent("0", "en-CA")).toBe("0%");
});
