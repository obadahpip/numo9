-- Trial balance per organisation for the restore tie-out (S-05-T07), run on a RESTORED copy.
--   psql -v as_of="'2027-01-31'" -At -F ',' -f tb.sql > restored-tb.csv
-- One CSV line per organisation, book and account with a non-zero balance:
--   organisation_public_id,book,account_code,balance      (balance = debits − credits)
-- book: accounting (lines in both books or the accounting book) and tax (both or tax), as the
-- two-book model reports them (ADR-0008). Only posted / reversed entries dated on or before
-- :as_of — the go-live baseline (T-05-T18) is exported in the same format and order.
\set ON_ERROR_STOP on
SELECT o.public_id, b.book, a.code, sum(l.debit - l.credit) AS balance
FROM ledger_journalline l
JOIN ledger_journalentry e ON e.id = l.entry_id AND e.organisation_id = l.organisation_id
JOIN ledger_account a ON a.id = l.account_id
JOIN tenancy_organisation o ON o.id = l.organisation_id
JOIN (VALUES ('accounting'), ('tax')) AS b(book) ON l.book IN ('both', b.book)
WHERE e.status IN ('posted', 'reversed') AND e.date <= :as_of
GROUP BY o.public_id, b.book, a.code
HAVING sum(l.debit - l.credit) <> 0
ORDER BY o.public_id, b.book, a.code;
