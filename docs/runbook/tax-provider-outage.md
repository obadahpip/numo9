# Tax-payment provider outage

When the tax-payment provider (ADR-0017) is down or refusing payments. The full procedure,
including a provider outage on a due date, is in the operations runbook:
[Tax-payment provider incidents](../operations/runbook.md#tax-payment-provider-incidents-p-06)
and [Provider outage on a tax due date](../operations/runbook.md#provider-outage-on-a-tax-due-date-g-09).

Summary:

1. **Confirm** — *Test connection* on an affected organisation's tax-payment route; provider
   call log errors; the provider's status page.
2. **Find what is at risk** — obligations due today or tomorrow with a balance owing and payments
   still in flight.
3. **Switch people to the assisted route** — it is always available: pre-filled details, the
   CRA My Payment / Revenu Québec link, then *I've paid — record it*. Post an in-app notice.
4. **Never pay twice** — don't cancel or re-initiate an in-flight payment by hand; the poller
   resolves it with the same idempotency key.
5. **After** — pending payments confirm or fail by themselves; check none is left *submitted* for
   more than 3 business days.

If no provider has been chosen (ADR-0017 open), organisations use the bank-file or assisted route
and this chapter applies to the bank-file route only.
