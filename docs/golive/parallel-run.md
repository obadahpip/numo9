# Parallel-run reconciliation

During the parallel period (week 9) the same GST/HST period and the same pay period are processed
in the legacy tools and in Numo9 for both organisations (Agreement 7.6). The **parallel-run
reconciliation report** compares them to the cent; go-live is accepted when it shows 0.00 or
every difference is explained and accepted by Profitex.

## What is compared { #compared }

| Report | Numo9 side | Legacy side | Compared |
|---|---|---|---|
| GST/HST | The period's current return (its stored lines), else the lines computed from the books | The legacy return | Lines 101, 103–112, 113A–113C, 114, 115 |
| Payroll | The pay run's lines and statutory items | The legacy payroll register | Per employee: gross, CPP (QPP), CPP2 (QPP2), EI, income tax, net |

An employee or a line present in only one system is a difference too.

## Legacy files (CSV) { #csv }

UTF-8 (with or without BOM), comma, semicolon or tab separated; amounts like `1,234.56`, `$12`
or `(12.00)` for negative; an empty cell is 0.00.

```text
line,amount
101,3000.00
103,390.00
106,130.00
```

```text
employee,gross,cpp,cpp2,ei,income_tax,net
Maya Chen,2615.38,143.27,0.00,42.63,382.10,2047.38
E-0002,3557.69,143.27,0.00,42.63,382.10,2989.69
```

`employee` is the employee number or the name as Numo9 shows it. A file that can't be read is
refused with the row and column.

## Producing the report { #run }

On the server:

```bash
python manage.py parallel_run_report gst --period <period id> --legacy gst.csv \
  --explain 103="Legacy tool rounds tax per line" --out gst-report.csv
python manage.py parallel_run_report payroll --run <pay run id> --legacy register.csv \
  --explain "Maya Chen:income_tax=Legacy uses the January tables" --out payroll-report.csv
```

or through the platform API (permission `platform.parallel_run.manage`):
`POST /api/v1/platform/parallel-run/gst` and `…/payroll`, multipart with `period` / `run`,
`legacy` (the CSV), optional `explanations` (JSON object `{"103": "…"}`) and `format=csv`.

Each row is **match**, **explained** or **difference**; the report is **reconciled** when no
row is an unexplained difference (the command exits 1 otherwise). Explanation keys are the line
number (`103`) or `<employee>:<column>` (`Maya Chen:cpp`). Nothing is stored or posted: the
report is evidence for the acceptance package (T-05-T24), signed by the Profitex reviewer.
