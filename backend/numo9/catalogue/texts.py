"""People-facing texts of the catalogue (U-01-T13): translation key → gettext message.

Products and feature keys store an i18n key (``catalogue.product.<code>``,
``catalogue.feature.<key>``); the API, the exports and the error messages show the text found
here in the request's language. A key without a text falls back to the code (and
tests/test_catalogue_texts.py fails, so every seeded key has its EN and FR entry).
"""

from __future__ import annotations

from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _

PRODUCT_NAMES: dict[str, Promise] = {
    "catalogue.product.accounting": _("Accounting"),
    "catalogue.product.tax": _("Tax"),
    "catalogue.product.payroll": _("Payroll"),
    "catalogue.product.inventory": _("Inventory"),
    "catalogue.product.finance": _("Finance"),
    "catalogue.product.practice": _("Practice"),
    "catalogue.product.portal": _("Client portal"),
    "catalogue.product.app.commerce": _("Numo9 Commerce"),
    "catalogue.product.app.bank": _("Numo9 Bank"),
    "catalogue.product.app.receipts": _("Numo9 Receipts"),
}

#: Plain language for an organisation owner, in screen order (the seed migration's order).
FEATURE_DESCRIPTIONS: dict[str, Promise] = {
    "catalogue.feature.accounting.contacts.read": _(
        "See customers and suppliers, their activity and statements"
    ),
    "catalogue.feature.accounting.contacts.write": _(
        "Add, edit, import and archive customers and suppliers"
    ),
    "catalogue.feature.accounting.items_basic.read": _(
        "See the items picked on invoices and bills: services and untracked goods"
    ),
    "catalogue.feature.accounting.items_basic.write": _(
        "Add, edit, import and archive services and untracked goods"
    ),
    "catalogue.feature.accounting.chart_of_accounts.read": _(
        "See the chart of accounts and its GIFI codes"
    ),
    "catalogue.feature.accounting.chart_of_accounts.write": _(
        "Add, edit and archive accounts in the chart of accounts"
    ),
    "catalogue.feature.accounting.journals.read": _("See manual journals and every posted entry"),
    "catalogue.feature.accounting.journals.write": _("Create and post manual journals"),
    "catalogue.feature.accounting.journals.approve": _(
        "Approve manual journals before they're posted"
    ),
    "catalogue.feature.accounting.documents.read": _("See the documents inbox and attached files"),
    "catalogue.feature.accounting.documents.write": _(
        "Upload documents, email them to the inbox and turn them into bills or receipts"
    ),
    "catalogue.feature.accounting.sales_quotes.read": _("See quotes"),
    "catalogue.feature.accounting.sales_quotes.write": _(
        "Create and send quotes and turn them into invoices"
    ),
    "catalogue.feature.accounting.sales_invoices.read": _("See invoices and their revisions"),
    "catalogue.feature.accounting.sales_invoices.write": _("Create, edit and send invoices"),
    "catalogue.feature.accounting.sales_invoices.approve": _(
        "Approve invoices before they're sent"
    ),
    "catalogue.feature.accounting.credit_notes.read": _("See credit notes"),
    "catalogue.feature.accounting.credit_notes.write": _(
        "Create credit notes and apply them to invoices"
    ),
    "catalogue.feature.accounting.invoice_reminders.read": _("See the reminders sent to customers"),
    "catalogue.feature.accounting.invoice_reminders.write": _(
        "Send invoice reminders before and after the due date"
    ),
    "catalogue.feature.accounting.payments_received.read": _(
        "See payments received from customers"
    ),
    "catalogue.feature.accounting.payments_received.write": _(
        "Record customer payments and allocate them to invoices"
    ),
    "catalogue.feature.accounting.purchase_orders.read": _(
        "See purchase orders and what was received"
    ),
    "catalogue.feature.accounting.purchase_orders.write": _(
        "Create and send purchase orders and record what was received"
    ),
    "catalogue.feature.accounting.purchase_orders.approve": _(
        "Approve purchase orders before they're sent"
    ),
    "catalogue.feature.accounting.bills.read": _("See supplier bills"),
    "catalogue.feature.accounting.bills.write": _("Enter and edit supplier bills and pay them"),
    "catalogue.feature.accounting.bills.approve": _("Approve supplier bills for payment"),
    "catalogue.feature.accounting.expense_claims.read": _("See expense claims and receipts"),
    "catalogue.feature.accounting.expense_claims.write": _("Submit expense claims with receipts"),
    "catalogue.feature.accounting.expense_claims.approve": _(
        "Approve expense claims for reimbursement"
    ),
    "catalogue.feature.accounting.banking.read": _(
        "See bank, credit card and cash accounts and their transactions"
    ),
    "catalogue.feature.accounting.banking.write": _(
        "Import bank statements, reconcile and record bank transactions"
    ),
    "catalogue.feature.accounting.projects.read": _("See projects and their profitability"),
    "catalogue.feature.accounting.projects.write": _(
        "Create projects and track time and costs against them"
    ),
    # J-02 timesheets (catalogue 0006): time on projects, part of Accounting (gap 51).
    "catalogue.feature.accounting.project_time.read": _("See timesheets and time reports"),
    "catalogue.feature.accounting.project_time.write": _(
        "Enter time on projects, run timers and submit timesheets"
    ),
    "catalogue.feature.accounting.project_time.approve": _("Approve and reject time on projects"),
    # K-04 budgets (catalogue 0008): part of Accounting.
    "catalogue.feature.accounting.budgets.read": _("See budgets and the budget vs actual report"),
    "catalogue.feature.accounting.budgets.write": _("Create, fill, import and approve budgets"),
    # I-01 fixed assets (catalogue 0007): the register, part of Accounting.
    "catalogue.feature.accounting.fixed_assets.read": _(
        "See the fixed-asset register, schedules and its reconciliation to the ledger"
    ),
    "catalogue.feature.accounting.fixed_assets.write": _(
        "Add, import and register fixed assets and set up asset types"
    ),
    "catalogue.feature.accounting.multi_currency.read": _(
        "See amounts in foreign currencies and exchange gains and losses"
    ),
    "catalogue.feature.accounting.multi_currency.write": _(
        "Invoice, bill and bank in foreign currencies"
    ),
    "catalogue.feature.accounting.conversion_balances.read": _(
        "See the opening balances brought over from another system"
    ),
    "catalogue.feature.accounting.conversion_balances.write": _(
        "Enter opening balances when moving from another system"
    ),
    "catalogue.feature.accounting.period_close.read": _(
        "See period-close checklists and year-end status"
    ),
    "catalogue.feature.accounting.period_close.write": _("Close periods and the fiscal year"),
    "catalogue.feature.accounting.recode.write": _(
        "Find and recode transactions in bulk, with undo"
    ),
    "catalogue.feature.accounting.reports.read": _(
        "Run financial reports: balance sheet, income statement, trial balance"
    ),
    "catalogue.feature.accounting.assurance.read": _(
        "See data-quality findings and fix suggestions"
    ),
    "catalogue.feature.inventory.items.read": _(
        "See tracked stock items, item categories, suppliers and price lists"
    ),
    "catalogue.feature.inventory.items.write": _(
        "Add and edit tracked stock items, categories, supplier links, price lists and customer "
        "prices"
    ),
    "catalogue.feature.inventory.analytics.read": _(
        "See best sellers by quantity, revenue and margin, ABC classes and the lines behind them"
    ),
    "catalogue.feature.inventory.analytics.write": _(
        "Change the inventory analytics settings (ABC class thresholds)"
    ),
    "catalogue.feature.inventory.eoq.read": _(
        "See EOQ parameters, the economic order quantity, safety stock and reorder point with "
        "their explanation"
    ),
    "catalogue.feature.inventory.eoq.write": _(
        "Edit EOQ parameters, derive them from sales history and change the EOQ settings"
    ),
    # H-12 margins & pricing (catalogue 0013), part of Inventory.
    "catalogue.feature.inventory.pricing.read": _(
        "See margins and contribution margin, variable cost rules and price scenarios"
    ),
    "catalogue.feature.inventory.pricing.write": _(
        "Create, edit and apply price scenarios, and manage variable cost rules"
    ),
    # L-01 sheets (catalogue 0011): working papers, part of Accounting.
    "catalogue.feature.accounting.sheets.read": _(
        "Open working papers (sheets): the list, tabs, cells and formula values"
    ),
    "catalogue.feature.accounting.sheets.write": _(
        "Create and edit working papers (sheets): cells, formulas, tabs, freeze panes, comments"
    ),
    "catalogue.feature.finance.loans.read": _(
        "See loans, their schedules' terms, accounts, balances and events"
    ),
    "catalogue.feature.finance.loans.write": _(
        "Add loans, create their accounts, record disbursements, draws, repayments, rate changes "
        "and fees"
    ),
    "catalogue.feature.finance.credit_terms.read": _(
        "See credit-terms interest and discounts: interest run preview, supplier interest, "
        "discounts captured and missed, and the credit-terms accounts"
    ),
    "catalogue.feature.finance.credit_terms.write": _(
        "Run late interest, record supplier interest and change the credit-terms accounts"
    ),
    "catalogue.feature.finance.reports.read": _(
        "See the finance reports (loan continuity, interest, schedule summary, credit terms, "
        "shareholder loans), the finance KPIs and the tax-adjustment suggestions"
    ),
    "catalogue.feature.finance.reports.write": _(
        "Create the draft tax-adjustment journals the finance reports suggest"
    ),
    "catalogue.feature.payroll.core.read": _(
        "See the payroll tables in use: CPP, EI, QPP, QPIP and income tax figures by pay date"
    ),
    "catalogue.feature.payroll.core.write": _(
        "Run payroll: approve pay runs within approval limits and post them to the ledger"
    ),
    "catalogue.feature.payroll.classification.read": _(
        "See worker-classification assessments, suggestions, determinations and their history"
    ),
    "catalogue.feature.payroll.classification.write": _(
        "Answer the worker-classification questionnaire, attach evidence and record "
        "determinations (employee or contractor treatment)"
    ),
    "catalogue.feature.payroll.hr_core.read": _(
        "See employees and contractors, their employment and province history (SIN and bank "
        "numbers masked)"
    ),
    "catalogue.feature.payroll.hr_core.write": _(
        "Add, change, import and archive employees and contractors and change their status"
    ),
    "catalogue.feature.payroll.hr_documents.read": _(
        "See HR letter templates, merge fields and the letters generated for employees"
    ),
    "catalogue.feature.payroll.hr_documents.write": _(
        "Edit HR letter templates and generate letters (saved to the employee's documents, "
        "optionally emailed)"
    ),
    "catalogue.feature.payroll.hr_leave.read": _(
        "See leave policies, requests, balances and the leave calendar"
    ),
    "catalogue.feature.payroll.hr_leave.write": _(
        "Set up leave policies, file, approve and reject leave and adjust leave balances"
    ),
    "catalogue.feature.payroll.yearend.read": _(
        "See year-end slips (T4, T4A, T5), Summaries, XML filings and their validation, the RL-1 "
        "export and slip PDFs"
    ),
    "catalogue.feature.payroll.yearend.write": _(
        "Prepare, amend and cancel year-end slips, generate and validate the XML returns"
    ),
    "catalogue.feature.tax.payments.read": _(
        "See the tax-payment route, tax amounts owing, tax payments, their statuses and receipts"
    ),
    "catalogue.feature.tax.payments.write": _(
        "Choose the tax-payment route, pay, record and cancel tax payments"
    ),
    "catalogue.feature.accounting.online_payments.read": _(
        "See the online-payments status: Stripe connection, requirements, payment volume and "
        "payouts"
    ),
    "catalogue.feature.accounting.online_payments.write": _(
        "Connect or disconnect Stripe, finish onboarding, choose payment methods and the accounts "
        "payments post to"
    ),
    "catalogue.feature.tax.codes.read": _("See GST/HST, QST and PST tax codes and rates"),
    "catalogue.feature.tax.codes.write": _("Add and edit tax codes and rates"),
    "catalogue.feature.tax.returns.read": _("See GST/HST and QST returns and filing periods"),
    "catalogue.feature.tax.returns.write": _("Prepare GST/HST and QST returns"),
    "catalogue.feature.tax.returns.approve": _("Review and mark returns as filed"),
    "catalogue.feature.tax.reports.read": _("Run tax reports"),
    "catalogue.feature.tax.cca.read": _(
        "See the CCA schedule (Schedule 8) and its effect on net income for tax"
    ),
    "catalogue.feature.tax.cca.write": _(
        "Choose CCA claims, post them to the tax book and reopen them"
    ),
    "catalogue.feature.tax.gifi.read": _(
        "See GIFI mappings and the T2 GIFI export and download it"
    ),
    "catalogue.feature.tax.gifi.write": _("Map accounts to GIFI codes and answer Schedule 141"),
    "catalogue.feature.tax.corporate.read": _(
        "See the corporate tax computation, its versions and the provision preview"
    ),
    "catalogue.feature.tax.corporate.write": _(
        "Compute the corporate tax, change its inputs and confirm it with the provision journal"
    ),
    "catalogue.feature.practice.directory.read": _("See the practice's organisation directory"),
    "catalogue.feature.practice.groups.read": _("See groups and tags of organisations"),
    "catalogue.feature.practice.groups.write": _(
        "Create groups and tags and organise client organisations"
    ),
    "catalogue.feature.practice.bulk_actions.write": _(
        "Change many organisations at once, with a preview"
    ),
    "catalogue.feature.practice.dashboards.read": _(
        "See deadlines and workload across client organisations"
    ),
    "catalogue.feature.practice.staff.read": _("See practice staff and who is assigned where"),
    "catalogue.feature.practice.staff.write": _("Invite staff and assign them to organisations"),
    "catalogue.feature.practice.services.read": _("See the practice's services and prices"),
    "catalogue.feature.practice.services.write": _(
        "Add, change, price and archive the practice's services"
    ),
    "catalogue.feature.practice.engagements.read": _(
        "See engagements, their letters, signatures and activity"
    ),
    "catalogue.feature.practice.engagements.write": _(
        "Create engagements, move them along, send letters for signature and bill them"
    ),
    "catalogue.feature.practice.requests.read": _(
        "See document requests, their checklists and the files clients sent"
    ),
    "catalogue.feature.practice.requests.write": _(
        "Build, send and cancel document requests and review what clients send"
    ),
    "catalogue.feature.practice.deadlines.read": _(
        "See the deadline calendar of the clients you serve"
    ),
    "catalogue.feature.practice.deadlines.write": _(
        "Add, change and delete custom deadline entries"
    ),
    "catalogue.feature.practice.tasks.read": _(
        "See the staff task board, task list and workload of the clients you serve"
    ),
    "catalogue.feature.practice.tasks.write": _("Create, move, assign and reassign staff tasks"),
    "catalogue.feature.portal.documents.read": _(
        "Clients see the documents their accountant shares"
    ),
    "catalogue.feature.portal.documents.write": _("Clients upload documents for their accountant"),
    "catalogue.feature.portal.requests.read": _("Clients see their accountant's requests"),
    "catalogue.feature.portal.requests.write": _("Clients answer their accountant's requests"),
    "catalogue.feature.portal.home.read": _(
        "Clients open their portal: what needs them, invoices, loans and their package"
    ),
    "catalogue.feature.portal.messages.read": _(
        "Clients read their messages with their accountant"
    ),
    "catalogue.feature.portal.messages.write": _("Clients write to their accountant"),
    "catalogue.feature.practice.messages.read": _(
        "Read the client portal conversations of the clients you serve"
    ),
    "catalogue.feature.practice.messages.write": _("Reply to clients in their portal"),
    "catalogue.feature.portal.approvals.write": _(
        "Clients approve or reject bills, pay runs and tax payments from their portal"
    ),
}


def text_for(i18n_key: str, fallback: str) -> str:
    """The translated text of a catalogue i18n key, or ``fallback`` when it has none."""
    message = PRODUCT_NAMES.get(i18n_key) or FEATURE_DESCRIPTIONS.get(i18n_key)
    return str(message) if message is not None else fallback


def product_name(code: str) -> str:
    return text_for(f"catalogue.product.{code}", code)
