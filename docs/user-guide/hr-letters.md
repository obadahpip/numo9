# HR letters

People › HR documents keeps the organisation's **letter templates** and makes **letters** for an
employee from them: an employment offer, a confirmation of employment, a salary change, a
termination letter or a reference — or any letter you write yourself. A letter is a PDF on Letter
paper (8.5 × 11 in) with 0.75 in margins and your letterhead, saved to the employee's
**Documents** and, if you want, emailed to them. HR documents are part of the **Payroll** product.

Who can do what: everyone with the HR role (and owners, admins and the practice's payroll
specialist) edits templates and generates letters; the Payroll role sees templates and letters
but doesn't change them. See the permission catalogue (`hr.documents.view`, `.edit`,
`.generate`).

## Templates

The first time you open the page, Numo9 adds five **built-in** templates in English:

| Template | Typical use |
|---|---|
| Employment offer | Position, manager, first day, salary and pay frequency |
| Confirmation of employment | "To whom it may concern" — since when, position, salary |
| Salary change | New salary from an effective date |
| Termination of employment | Last day, final pay and vacation pay, Record of Employment |
| Reference letter | Dates of employment and last position |

Their wording is a starting point — edit it to your policies. It is not legal advice. **Restore
original** puts the built-in text back (as a new version).

Each built-in also has a **French (Canada) version** waiting to be written (a *slot*). Until you
write it, letters for French-speaking employees use the English text and the screen says so.

### Editing

- **Name**, **email subject** and **letter body**. The body is plain text: a blank line starts a
  new paragraph.
- **Merge fields** (right-hand list) insert a tag such as `{{ worker.first_name }}` where the cursor
  is. Search the list by name.
- The **live preview** shows the letter on a Letter page with your logo and colour, filled in for a
  sample employee (Maya Chen, Toronto) — it updates as you type.
- **Save** (or Ctrl+S). Changing the subject or body makes a new **version**; letters already made
  keep the version they used.

A tag that isn't in the list is refused, with the tag named ("Fix before saving"). **SIN, bank
numbers and date of birth can never be merged into a letter.**

### Merge fields

| Group | Fields |
|---|---|
| Employee | first name (preferred name if set), last name, full legal name, employee number, email, street address, city / province / postal code, province of employment, hire date, termination date |
| Position | position title and department — the employee's primary position on the effective date |
| Manager | manager's name and position |
| Salary | annual salary, hourly rate, pay frequency (every week, every two weeks, twice a month, every month) |
| Dates | today's date, effective date, last day of work (the termination date unless you type one) |
| Organisation | legal name, trading name, address, telephone, email (from the organisation settings) |
| Letter | signatory's name (you, unless you type another) and title |

Fields marked "typed in when generating" — salary, effective date, last day, signatory — can be
entered for each letter. Dates and amounts follow the letter's language (`5 Jan 2027` /
`5 janv. 2027`; `$72,000.00` / `72 000,00 $`).

## Generating a letter

1. Choose the employee and the template.
2. The letter's **language** is the employee's; pick another if needed. If the French version isn't
   written yet, the letter is made from the English text and you are told.
3. Type in the details this letter needs (new salary, effective date, signatory…).
4. Numo9 **checks the merge fields first** and lists every one without a value, with where to fix
   it — for example "Maya Chen has no primary position on 1 Jan 2027" or "Annual salary — type it in
   for this letter". Nothing is made until the list is empty.
5. **Generate**: the PDF is saved to the employee's **Documents** (scanned like every file). Tick
   **Email** to send it to the employee's address too — from your verified domain, in the letter's
   language, with the PDF attached. An employee without an email address can't be emailed.

Every letter keeps its template, version, language, the values typed in and who made it, and is
in the audit log.

## Policy library

**People › Policies** lists the policies employees must read and acknowledge.

1. **+ New policy** — title, description, who it applies to (all employees, or the employees of
   some departments) and the text. It starts as a **draft** (version 1).
2. **Publish…** — Numo9 asks for confirmation, then asks every active employee the policy applies
   to (employees on leave included, contractors excluded) to acknowledge it and notifies them
   (in the app and by email, in their language).
3. **Acknowledged** shows "37 of 42 (88 %)" with a bar; ✓ at 100 %. Percent = employees who
   acknowledged the current version ÷ active employees the policy applies to.
4. **Remind n** sends one reminder to each employee who hasn't acknowledged yet (someone hired
   after the publication is asked then). Anyone reminded in the last 12 hours is skipped.
5. **New version** starts a draft from the current text; edit it and say what changed. Publishing
   it **resets acknowledgements**: everyone is asked again; earlier acknowledgements stay in the
   history (who, which version, when, from which IP). A published version never changes.

The panel of a policy shows its versions (with how many acknowledged each one before the next)
and who hasn't acknowledged yet — reminded, on leave, or hired after the publication. Employees
acknowledge in self-service (M-06); HR can record a signed paper copy.
