# Payroll tables and the constants in use

Numo9 calculates Canadian payroll from the **CRA payroll tables** (T4127, and Revenu Québec's
TP-1015.F for Quebec) loaded as data — never from figures written in the software
([ADR-0015](../adr/0015-payroll-constants-as-versioned-data.md)).

## Which tables a pay run uses

- **The pay date decides.** A pay run uses the tables in force on its pay date, and the tax year is
  the pay date's year: December work paid on 2 January uses the new year's figures and the
  year-to-date maximums (CPP, EI, QPP, QPIP) start again.
- **Mid-year editions.** When the CRA publishes a July edition, pay dates from 1 July use it;
  earlier pay dates keep the January edition.
- **No tables, no guess.** If the new year's tables aren't loaded yet, Numo9 refuses the pay date
  instead of paying with last year's figures.
- **Quebec employment** uses the QPP (and QPP2), the Quebec EI rate and the QPIP; everywhere else
  uses the CPP (and CPP2) and the regular EI rate.

## The "Constants in use" panel

**Payroll → Payroll settings → Constants in use** shows, for a pay date and a province or territory
of employment (default: today and your organisation's province):

- the edition the figures come from and its effective date;
- CPP or QPP: contribution rate, maximum pensionable earnings (YMPE), basic exemption, maximum
  contribution, the CPP2 / QPP2 rate, the additional maximum (YAMPE) and its maximum;
- Employment Insurance: rate, maximum insurable earnings, maximum premium, employer premium;
- QPIP (Quebec): employee and employer rates, maximum insurable earnings;
- income tax: the federal and provincial basic personal amounts, the Canada employment amount and
  the lowest federal and provincial rates.

The panel is read-only: only the Platform Owner loads and activates editions. Pay-run review shows
the same panel for the run's pay date. It needs the **Payroll** product and the permission
"See the payroll tables in use" (`payroll.constants.view`).

## For developers

`numo9.payroll.constants.constants_for(pay_date, province)` returns a frozen `PayrollConstants`
(every figure a `Decimal`); `GET /api/v1/o/<org>/payroll/constants?date=&province=` returns it as
JSON (feature `payroll.core.read`). Calculations read these, never literals.

!!! warning "2026 tables are an unconfirmed seed"
    The seeded 2026 editions carry figures still to be confirmed by the client against T4127 —
    several provinces use 2025 figures carried forward. See
    [the edition template](../payroll/edition-template.md#seeded-2026-editions-n-12-t12).
