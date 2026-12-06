# Direct-deposit file (CPA 005)

Pay your employees' take-home pay by **direct deposit**. When a pay run is posted, Numo9 writes
the **EFT file** your bank processes (Payments Canada Standard 005, "CPA 005"). You upload the file
in your bank's business banking. Numo9 never sends money itself.

## Before your first file

1. **Set up an EFT originator.** Your bank gives you these values when you sign up for its EFT
   (direct deposit) service:
   - the **originator ID** (10 letters or digits);
   - the **destination data centre** (5 digits);
   - your **short name** (up to 15 characters) and **long name** (up to 30), as employees will see
     them on their bank statements;
   - the **return account**, where rejected deposits come back: institution (3 digits), transit
     (5 digits) and account (up to 12 digits).

   Enter them with `POST /api/v1/o/<org>/eft/originators` (permission *Set up EFT
   originators*). The originator ID and the return account are stored encrypted. Screens show
   them masked (`•••• 2345`). The **transaction code** is `200`, payroll deposit, unless your
   bank asks for another one. If your bank needs records without line ends, upper-case names or
   zero-filled unused segments, change `record_separator`, `uppercase` or `unused_segment_fill`.
   [The CPA 005 layout](../payments/cpa005.md) explains each setting.
2. **Send a test file to your bank** and keep its validation report. Every bank has its own rules.
   Values marked "confirm with the bank's spec" in the layout page must match the bank's test
   specification.
3. **Verify each employee's bank details.** Use the direct-deposit flow of *Onboarding and
   offboarding*: the employee or HR enters the numbers with a void cheque, and **someone else**
   verifies them. Only verified details are paid by the file.

## Creating the file

Open the posted pay run (**Pay runs → the run → step 5, Post & pay**). The result card shows
**Download direct-deposit file**:

- **Bank (EFT originator)**: the originator the file is sent under. The default comes first.
- **Summary**: the number of deposits, the total and the day the money arrives (the pay date).
- **Not in the file**: employees paid by cheque, and employees with no net pay.
- **Fix before creating the file**: employees paid by direct deposit whose bank details are
  missing, waiting for verification or not verified. The file can't be created while anyone is
  listed here, because leaving them out would silently leave them unpaid. Verify their details,
  or switch them to cheque for this pay, then come back.

Choose **Create direct-deposit file**. The file takes the originator's next **file creation
number**, from 0001 to 9999 and then back to 0001. Two people creating files at the same moment
always get different numbers. If payroll and supplier payments (*Batch payments and cheques*)
use the same originator ID on the same bank account, neither side reuses a number the other has
sent.

The file's total is always the sum of the take-home pay of the direct-deposit employees. Each
deposit carries the employee's legal name with accents transliterated (Hélène Côté → Helene
Cote), the pay date, and a cross reference made of the run number and the employee number. The
bank uses the cross reference to report a returned deposit.

## Downloading and sending

**Download PAYROLL-2026-25-20261211-0001.txt** saves the file. Compare the **SHA-256 checksum**
shown with the one your bank shows, if it shows one. Every download is counted and recorded in
the audit log, because the file holds every employee's bank account number. Upload the file
before your bank's cut-off time. Most banks need it one or two business days before the pay date.

Creating the file again returns **the same file**. If the bank rejected it (wrong data centre,
duplicate number), choose **Create again…**, say why, and confirm. The new file takes a new
number. The old one is kept, marked *Replaced*.

## Rules and limits

- Only a **posted** (or paid) pay run has a direct-deposit file.
- One payment can be at most **99,999,999.99**. A larger amount is refused, with the employee
  named.
- One account per employee. Split deposits (two accounts) are not supported yet.
- The file is stored **encrypted**. It never appears in the documents library, and only people
  allowed to create direct-deposit files can download it.

## Permissions and feature keys

| Action | Permission | Feature key |
|---|---|---|
| See the summary | `payroll.runs.view` | `payroll.core.read` |
| Create the file | `payroll.eft.generate` | `payroll.core.write` |
| Download the file | `payroll.eft.generate` | `payroll.core.read` |
| Set up EFT originators | `payroll.eft.settings` (reading them: `payroll.eft.generate`) | `payroll.core.write` |

The Payroll role, the practice payroll specialist, owners and admins have both EFT permissions.

## For support: the EFT file decoder

`/o/<org>/payroll/eft/decoder` shows a CPA 005 file record by record, field by field, with
positions, amounts and dates. It also lists any problems, such as a wrong record length, wrong
totals or a blank payee. Nothing is saved. `manage.py validate_cpa005 <file>` runs the same checks
from the command line.

## Developer notes

- Shared service: `numo9.eft.service` (builder, validator, numbering, storage). Payroll uses it
  from `numo9.eft.payroll`, and supplier batches from `numo9.purchases.cpa005`.
- Endpoints: `GET` / `POST /api/v1/o/<org>/payroll/runs/<id>/eft-file`, `GET …/eft-file/download`,
  `/eft/originators`, `/eft/decode`.
- Audit events: `eft.file.generated`, `eft.file.superseded` and `eft.file.downloaded`. They never
  hold a bank number. Use `?scope=eft` in the audit viewer.
- Tables: [`eft_eftoriginator`, `eft_eftfile`](../reference/data-dictionary.md#eft).
