# S02 — Accountant workspace

| | |
|---|---|
| **Audience** | Practice admin, accountant (core); platform owner, payroll specialist (optional) |
| **Length** | 30 min, 6 chapters |
| **Before recording** | Training organisation reset; sign in as the training accountant; the practice serves the training organisation plus a few demo organisations (`seed_practice` on staging) |
| **Status** | Script written; recording, captions and chapters pending (T-03-T13) |

## Chapters { #chapters }

| # | Chapter | Start | Screen |
|---|---|---|---|
| 1 | The directory: find any client in seconds | 00:00 | `/p/<practice>/directory` |
| 2 | Saved views and columns | 05:00 | Directory › Save current view |
| 3 | Groups and tags | 09:00 | `/p/<practice>/groups` |
| 4 | Bulk actions with a preview | 15:00 | Directory › select › Bulk action |
| 5 | The practice home | 21:00 | `/p/<practice>` |
| 6 | Staff and assignments | 25:00 | `/p/<practice>/staff` |

## Script { #script }

**1 — Directory (00:00).** *Show:* press `/`, type part of a name, then the BN digits with
spaces; `F` for filters with counts; `Enter` opens, `Ctrl+Enter` a new tab; `Ctrl+K` from inside
an organisation. *Say:* "You never need to scroll a list of clients."

**2 — Saved views (05:00).** *Show:* drag a column, filter *Trial*, *Save current view* as
"Trials to convert", make it the default, sign out and in — it opens first.

**3 — Groups and tags (09:00).** *Show:* create group "Payroll clients" with sub-group
"Ontario"; assign a staff member with the *Payroll specialist* role; *Say:* "Group access is real
access: the person can open every organisation in it." Add tag "Year-end March".

**4 — Bulk actions (15:00).** *Show:* select three organisations; *Tags › add*; the preview
before/after per organisation; confirm; download the result file. Then *Message* to owners —
cancel at the preview (don't send).

**5 — Practice home (21:00).** *Show:* each card's number and its link to the filtered
directory (the count matches); deadlines of the next 30 days; *Customise dashboard*.

**6 — Staff (25:00).** *Show:* the staff list (dormant status), open a member, assign the
training organisation directly, then remove it. *Say:* "Access changes on the person's next click
and is written to the organisation's audit log."

## Checks before publishing { #checks }

- Only training and demo organisations in the directory.
- Bulk actions in the recording were run on demo organisations only.
