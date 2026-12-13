# Production data access

Nobody at GMA reads production data without a ticket, the client's written authorisation and a
second GMA person's approval (Agreement §14). Access is a **just-in-time, read-only database
role** that expires by itself after at most **4 hours**; granting, revoking and expiry are written
to the audit log with `ticket=<number>` and commented on the ticket (T-05H-T07).

!!! warning "Never"
    Never use the application or admin database roles to *look* at data, never copy production
    data to a laptop, a ticket or chat, and never paste SINs, bank or card numbers anywhere.
    Corrections are not made through this access: they go through
    `python manage.py data_fix` (reversal or adjusting journals, audited field updates).

## When it is needed { #when }

Only when a defect can't be reproduced on staging or with the organisation's own exports, and
reading the rows is the smallest way to find the cause. Prefer, in this order: the audit log
(Console › Audit), the organisation's reports and exports, the exceptions engine, the nightly
integrity results — then this procedure.

## Procedure { #procedure }

1. **Ticket.** The support ticket exists (Console › Support, number `#1234`) and is not closed.
2. **Authorisation request.** The on-call engineer sends the request below to the client's
   decision-maker (contact matrix, T-05H-T02) by email from the GMA support address.
3. **Client authorisation.** The decision-maker answers in writing (email or a signed reply).
   Keep the message reference (sender role, date and time) — it is recorded with the grant.
4. **GMA approval.** The incident lead approves; the approver is never the requester.
5. **Grant** (admin database role, on the database host):

    ```bash
    python manage.py data_access grant --ticket 1234 --org <organisation public id> \
      --requested-by "<engineer>" --approved-by "<incident lead>" \
      --client-authorisation "<sender role>, email of <YYYY-MM-DD HH:MM> ET" \
      --reason "<what will be read and why>" --hours 4
    ```

    The command prints the role name and a one-time password. Give the password to the engineer
    through the secrets channel (never the ticket or chat). It is stored nowhere.

6. **Read.** Connect to the read replica (or the primary when none) as that role. The session is
   read-only (`default_transaction_read_only`), times statements out after 60 s, has no access
   to credentials tables, and sees organisation tables only for the granted organisation
   (row-level security with `app.current_org` set to it by default).
7. **Revoke** as soon as the investigation is done (otherwise it expires on its own):

    ```bash
    python manage.py data_access revoke --grant <grant id> --reason "Investigation done"
    ```

8. **Record** in the ticket what was read (tables, not values) and what was found.

`python manage.py data_access list` shows every grant and its state. The job
`numo9.support.expire_data_access` (every 15 minutes) drops expired roles; even if it does not
run, PostgreSQL refuses the role's password after `VALID UNTIL`.

## Controls { #controls }

| Control | How |
|---|---|
| No ticket, no access | `grant` refuses an unknown or closed ticket |
| Client authorisation | Required text, stored with the grant and in the audit event |
| Four eyes | Approver ≠ requester |
| Expires in ≤ 4 h | `VALID UNTIL` on the role + job drops it; `--hours` above 4 is refused |
| Read-only | Member of `numo9_support_ro` only (`SELECT`), `default_transaction_read_only = on`, no `BYPASSRLS` |
| One organisation | Row-level security, `app.current_org` defaults to the granted organisation |
| No credentials | `accounts_user`, sessions, OAuth and token tables revoked for the group |
| Logged | Audit events `support.data_access.granted / revoked / expired` with `ticket=`, plus a comment on the GitHub issue |

Known limit: a session can change `app.current_org` itself; reading another organisation that way
is a breach of this procedure and shows in the database's connection log. The group role is
created by `backend/numo9/support/sql/support_readonly.sql` (applied by every grant; idempotent).

## Authorisation request template { #template }

```text
Subject: Numo9 — authorisation to read production data for request #<number>

Hello <decision-maker>,

To investigate request #<number> ("<summary>", severity <Sev-n>), we need to read the following
production data for <organisation name>:

  What:   <tables or records, e.g. the journal lines of invoice INV-0042>
  Why:    <what we expect to find; why staging and exports are not enough>
  Who:    <engineer name>, approved by <incident lead name>
  When:   <date>, for at most 4 hours from <time> ET
  How:    a personal read-only database account that expires automatically; no data is copied,
          changed or exported; every access is logged against the request.

Please reply "Authorised" to this email to allow it, or tell us what you prefer instead.

Gray Matter AI — Numo9 support
```
