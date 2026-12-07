-- Backup verification queries (S-05-T04), run on the RESTORED scratch copy, never production.
--   psql -v prev_max_id=<max journal line id of the previous verification> -At -F '|' -f verify.sql
-- Output: one "key|value" line per check.
--   rows.<table>          row counts (records are soft-deleted only: never lower than last time)
--   unbalanced_entries    posted/reversed entries whose lines don't balance (must be 0)
--   unbalanced_orgs       organisations whose posted lines don't sum to zero per book (must be 0)
--   max_line_id           highest journal line id in the backup
--   checksum.upto_prev    order-independent checksum of posted lines with id <= prev_max_id
--   checksum.all          the same for every posted line (next run compares upto_prev with it:
--                         posted lines are append-only, so the old range must never change)
\set ON_ERROR_STOP on
SELECT 'rows.tenancy_organisation', count(*) FROM tenancy_organisation;
SELECT 'rows.ledger_journalentry', count(*) FROM ledger_journalentry;
SELECT 'rows.ledger_journalline', count(*) FROM ledger_journalline;
SELECT 'rows.audit_event', count(*) FROM audit_event;
SELECT 'rows.contacts_contact', count(*) FROM contacts_contact;
SELECT 'rows.sales_invoice', count(*) FROM sales_invoice;
SELECT 'rows.banking_banktransaction', count(*) FROM banking_banktransaction;
SELECT 'rows.files_document', count(*) FROM files_document;

SELECT 'unbalanced_entries', count(*) FROM (
  SELECT e.id
  FROM ledger_journalentry e
  JOIN ledger_journalline l ON l.entry_id = e.id AND l.organisation_id = e.organisation_id
  WHERE e.status IN ('posted', 'reversed')
  GROUP BY e.id
  HAVING sum(l.debit) <> sum(l.credit)
) AS unbalanced;

SELECT 'unbalanced_orgs', count(*) FROM (
  SELECT l.organisation_id, l.book
  FROM ledger_journalline l
  JOIN ledger_journalentry e ON e.id = l.entry_id AND e.organisation_id = l.organisation_id
  WHERE e.status IN ('posted', 'reversed')
  GROUP BY l.organisation_id, l.book
  HAVING sum(l.debit) <> sum(l.credit)
) AS out_of_balance;

SELECT 'max_line_id', coalesce(max(id), 0) FROM ledger_journalline;

SELECT 'checksum.upto_prev', coalesce(sum(('x' || substr(md5(
         l.id::text || ':' || l.debit::text || ':' || l.credit::text || ':' || l.account_id::text
       ), 1, 12))::bit(48)::bigint::numeric), 0)
FROM ledger_journalline l
JOIN ledger_journalentry e ON e.id = l.entry_id AND e.organisation_id = l.organisation_id
WHERE e.status IN ('posted', 'reversed') AND l.id <= :prev_max_id;

SELECT 'checksum.all', coalesce(sum(('x' || substr(md5(
         l.id::text || ':' || l.debit::text || ':' || l.credit::text || ':' || l.account_id::text
       ), 1, 12))::bit(48)::bigint::numeric), 0)
FROM ledger_journalline l
JOIN ledger_journalentry e ON e.id = l.entry_id AND e.organisation_id = l.organisation_id
WHERE e.status IN ('posted', 'reversed');
