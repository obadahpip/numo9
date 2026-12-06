# en-CA glossary (A-10-T15)

Canadian English terms used in every screen, email and document, enforced in CI by
`backend/tools/check_glossary.py` (gap-31 Canadian terms, gap-38 one spelling) over the
frontend and backend catalogues and the design system's stories and sample data. Source:
`backend/tools/glossary.toml` — regenerate this page with
`python backend/tools/check_glossary.py --terms`.

| Use | Meaning | Instead of |
|---|---|---|
| organisation | A business using Numo9 (the paying tenant) | organization |
| cheque | The payment instrument (cheque number, print cheques) | check (noun) |
| Province | Province or territory of an address or registration | State |
| Postal code | Canadian postal code, A1A 1A1 | ZIP, ZIP code, postcode |
| GST/HST | Goods and services tax / harmonized sales tax (QST for Québec) | VAT, sales tax (for GST/HST) |
| vacation pay | Vacation pay and vacation entitlement (payroll) | annual leave, holiday pay (for vacation) |
| Accountant | Practice role of the firm's staff | Advisor |
| QST | Québec sales tax (TVQ in French), filed with Revenu Québec on its own frequency | PST (for Québec), provincial sales tax (for Québec) |
| input tax refund (ITR) | The QST recovered on purchases (RTI in French); ITC is the GST/HST counterpart | QST ITC, QST input tax credit |
| Revenu Québec | The Quebec tax authority (QST return FPZ-500; also the GST/HST of most Quebec registrants) | Quebec Revenue, Revenue Québec |
| capital cost allowance (CCA) | The tax deduction for depreciable property, claimed by CCA class on Schedule 8 (DPA, déduction pour amortissement, in French); book amortization is its accounting counterpart | capital allowance, tax depreciation |
| undepreciated capital cost (UCC) | A CCA class's balance for tax: opening UCC + additions − dispositions − CCA claimed (FNACC, fraction non amortie du coût en capital, in French) | written-down value, WDV, tax book value |
| statutory holiday | A public holiday under the province's (or the Canada Labour Code's) employment standards; statutory holiday pay is paid for it | bank holiday |
| source deductions | CPP / QPP, EI / QPIP and income tax withheld from pay and remitted to the CRA (Revenu Québec for QPP, QPIP and Quebec tax) | PAYE, payroll withholding |
| Canada Pension Plan (CPP) | The federal pension plan contributions (QPP, Quebec Pension Plan, in Québec) | superannuation |

| Banned | Use | Gap |
|---|---|---|
| VAT | GST/HST (or QST for Québec) | gap-31 |
| State | Province (or Province/territory) | gap-31 |
| ZIP | Postal code | gap-31 |
| annual leave | vacation (vacation pay) | gap-31 |
| Organization | organisation | gap-38 |
| Check(s) | cheque (payment instrument); for the verb use 'Verify' or 'Review' | gap-31 |
| Advisor | Accountant (practice role) | gap-38 |
| Postcode | Postal code | gap-31 |
| Postal Code (title case) | Postal code | gap-31 |
| HST/GST, GST-HST | GST/HST | gap-31 |
| Checkbook | chequebook | gap-31 |
| check (payment, before a cheque word) | cheque (cheque number, cheque register, cheque run) | gap-26 |
| check (payment, after a money word) | cheque (void a cheque, stale-dated cheques, deposit the cheque) | gap-26 |
| check (payment method) | cheque (pay by cheque, cheque payable to) | gap-26 |
| QST ITC | QST input tax refund (ITR) | gap-31 |
| Quebec Revenue | Revenu Québec | gap-31 |
| capital allowance | capital cost allowance (CCA) | gap-31 |
| written-down value | undepreciated capital cost (UCC) | gap-31 |
| PTO / paid time off | vacation (vacation pay), or the leave type: sick leave, personal leave… | gap-31 |
| annual holidays | vacation (vacation pay) | gap-31 |
| bank holiday | statutory holiday | gap-31 |
| PAYE | source deductions | gap-31 |
| superannuation | Canada Pension Plan (CPP) — or QPP in Québec | gap-31 |
