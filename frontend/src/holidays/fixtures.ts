/** Sample data of the statutory holiday screens (N-13-T11): Maple & Pine Supply Co., Ontario. */
import type { HolidayCalendar, PanelRow, StatHolidayPanelData } from "./holidaysApi";

export const RUN_ID = "9d2c1f8e-5b7a-4c3d-8e2f-1a6b9c0d4e7f";

export function calendar(overrides: Partial<HolidayCalendar> = {}): HolidayCalendar {
  return {
    jurisdiction: "ON",
    jurisdiction_label: "Ontario",
    year: 2026,
    calendar: {
      source: "Employment Standards Act, 2000 (Ontario), s. 1",
      note: "",
      client_confirmed: false,
      confirmed_on: null,
    },
    missing: null,
    years: [2026, 2027],
    hidden: [],
    holidays: [
      {
        code: "labour_day",
        name: "Labour Day",
        date: "2026-09-07",
        observed_on: "2026-09-07",
        moved: false,
        origin: "platform",
        change: null,
        reason: "",
      },
      {
        code: "civic_holiday",
        name: "Civic Holiday",
        date: "2026-08-03",
        observed_on: "2026-08-03",
        moved: false,
        origin: "organisation",
        change: "c-1",
        reason: "Granted by Maple & Pine (not ESA)",
      },
      {
        code: "boxing_day",
        name: "Boxing Day",
        date: "2026-12-26",
        observed_on: "2026-12-28",
        moved: true,
        origin: "platform",
        change: null,
        reason: "",
      },
    ],
    ...overrides,
  };
}

export function row(overrides: Partial<PanelRow> = {}): PanelRow {
  return {
    line: 1,
    worker: { id: "w-priya", name: "Priya Nair" },
    province: "ON",
    holiday: "2026-09-07",
    holiday_name: "Labour Day",
    status: "eligible",
    eligible: true,
    reasons: [],
    formula: "3,600.00 ÷ 20 = 180.00",
    computed: "180.00",
    holiday_pay: "180.00",
    in_salary: false,
    hours_worked: "0.00",
    premium: "0.00",
    premium_formula: "",
    substitute_day: false,
    substitute_allowed: true,
    absent_days: [],
    rule: { jurisdiction: "ON", variant: "standard", source: "ESA s. 24", client_confirmed: false },
    ...overrides,
  };
}

export function panel(overrides: Partial<StatHolidayPanelData> = {}): StatHolidayPanelData {
  return {
    run: RUN_ID,
    status: "calculated",
    stale: false,
    editable: true,
    period_start: "2026-08-30",
    period_end: "2026-09-12",
    holidays: [
      {
        date: "2026-09-07",
        observed_on: "2026-09-07",
        name: "Labour Day",
        code: "labour_day",
        provinces: ["ON"],
      },
    ],
    missing_calendars: [],
    no_rule: [],
    unconfirmed: ["ON"],
    rows: [
      row(),
      row({
        line: 2,
        worker: { id: "w-arjun", name: "Arjun Mehta" },
        status: "not_eligible",
        eligible: false,
        holiday_pay: "0.00",
        reasons: [
          {
            code: "holidays.statpay.absent_before",
            message: "Absent without reason on 2026-09-04, the last scheduled day before.",
            day: "2026-09-04",
          },
        ],
        absent_days: ["2026-09-04"],
      }),
      row({
        line: 3,
        worker: { id: "w-omar", name: "Omar Haddad" },
        holiday_pay: "0.00",
        in_salary: true,
        computed: "355.77",
        formula: "7,115.38 ÷ 20 = 355.77",
      }),
    ],
    eligible: 2,
    totals: { holiday_pay: "180.00", in_salary: "355.77", premium: "0.00" },
    ...overrides,
  };
}
