"""Finance reports (FN-05): loan continuity, interest by loan and period, the loan schedule summary,
the credit-terms report and the shareholder loan report — services read by the K-01 report
definitions (``numo9.finance.reports.definitions``), the finance KPIs and the K-06 "Financing"
section. Every service takes a ``book`` (``accounting`` / ``tax``) and reads the ledger through the
K-07 book-aware query layer (``numo9.ledger.balances``)."""
