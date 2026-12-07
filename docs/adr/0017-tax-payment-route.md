# ADR-0017: Tax-payment route — a provider interface with a sandbox stub, a bank bill-payment file fallback and an assisted route; the production provider chosen by the Client

| | |
|---|---|
| **Status** | proposed — **decision pending the Client's choice of route and provider** (phase plan §1.5 "Tax-payment route/provider and account (ADR-003)"). The interface, the stub, the bank-file fallback and the assisted route are accepted when the P-06 pull request is merged; the production provider section is filled in and the status becomes *accepted* when the Client chooses. |
| **Date** | 2026-12-06 |
| **Deciders** | Obadah Abu Odeh — project lead and decision-maker (approval = merging the PR); the Client (Profitex) chooses the provider and signs its agreement (fees and contract are the Client's) |
| **Deliverable / task** | P-06-T01 (plan "ADR-003"; repository numbering is sequential). Implemented by P-06-T02 … T19; used by G-09 Tax Payments. |

## Context and problem statement

Decision 10 of the project plan: organisations pay their CRA and Revenu Québec obligations —
GST/HST (RT), QST, payroll source deductions (RP), corporate instalments and balances (RC) — from
inside Numo9, with every payment posted and reconciled (G-09). Numo9 cannot move money to the CRA
by itself: the CRA accepts payments through financial institutions (online banking bill payment,
pre-authorised debit through My Business Account / My Payment, wire) and through **third-party
payment service providers** it lists on canada.ca; Revenu Québec has its own equivalents. Each
route has a different contract, API (or none), confirmation and timing. G-09 must not depend on
which one the Client picks, and Phase 4 starts before the Client has chosen (§1.4 assumption 3).

## Decision drivers

1. **G-09 never changes when the route changes** — no screen, API or stored shape depends on a
   provider (P-06 deliverable acceptance "swapping providers changes no G-09 screen").
2. **Money moves once** — every call carries the G-09 idempotency key; a timeout after
   *initiate* is followed by a status poll, never a second initiate with a new key.
3. **Always a way to pay** — the assisted route (pre-filled details, deep link to CRA My Payment /
   Revenu Québec, "record payment") works with no provider at all, and when the provider is down
   on a due date.
4. **Testable offline** — CI drives the whole state machine (initiated → submitted → confirmed /
   failed / cancelled) with no network and no provider account.
5. **Security** — provider credentials are platform-level and encrypted; raw provider responses
   are stored encrypted, logs are redacted; amounts cross the boundary as integer cents.
6. **No lock-in, no fees decided by GMA** — a provider's fees and agreement are the Client's.

## Considered options

1. **A `TaxPaymentProvider` interface (quote / initiate / status / cancel) with three adapters —
   a sandbox stub, a bank bill-payment file (CPA 005 credit or the bank's bulk CSV) and the
   production provider adapter (feature-flagged skeleton until the Client chooses) — plus the
   assisted route in G-09** — chosen.
2. **A CRA-listed third-party payment service provider only** — rejected as the *only* route: no
   provider is contracted yet (blocks Phase 4), provider downtime on a due date would leave no way
   to pay (driver 3), and every payment would carry the provider's fee.
3. **Bank bill-payment file only** — rejected as the only route: the person still uploads the
   file to online banking and confirms by hand; no automatic confirmation.
4. **Assisted only** (deep link + record) — rejected as the only route: no money moves from Numo9;
   it remains the always-available fallback (driver 3).

## Decision outcome

**Chosen option:** option 1. The production provider is **not chosen yet** — when the Client
picks one, its adapter fills in the skeleton (`numo9.taxproviders.adapters.production`), the
contract test suite (P-06-T16) is run against the provider's sandbox, and this ADR records the
choice (provider, account owner, fee model, data residency entry in the register).

### The interface (P-06-T02)

```python
class TaxPaymentProvider(ABC):
    key: ClassVar[str]                    # "stub", "stub_http", "bank_file", "production"
    supports_cancel_after_submit: ClassVar[bool]
    supports_webhooks: ClassVar[bool]

    def quote(self, obligation: ObligationRef) -> Quote: ...
    def initiate(self, request: PaymentRequest, idempotency_key: str) -> ProviderPayment: ...
    def status(self, ref: str) -> ProviderStatus: ...
    def cancel(self, ref: str) -> CancelResult: ...
    def health(self) -> Health: ...
```

Money is `int` cents at the boundary; statuses are normalised to `initiated / submitted /
confirmed / failed / cancelled / needs_review` by a mapping table (an unknown provider status is
`needs_review`, never guessed). G-09 imports **only** `numo9.taxproviders.interface`
(import-linter contract, P-06-T17).

### Routes per organisation (P-06-T04)

`TaxPaymentRouteConfig` per organisation: **provider**, **bank file** or **assisted only**, the
provider key and the default source bank account. The registry resolves the adapter; the
production adapter also needs the platform feature flag `taxpayments.production_provider` on for
the organisation. The assisted route is offered in every case.

### Bank bill-payment file (P-06-T11)

A CPA 005 credit file built by the shared EFT service (`numo9.eft.service`, N-06) — or the bank's
bulk bill-payment CSV — with the CRA / Revenu Québec as payee and the program account and period
as the remittance reference; stored in Documents; *submitted* when downloaded, *confirmed* when the
person confirms the bank processed it. The payee details per bank are **client input** (they come
from the organisation's bank's bill-payment payee list) and are kept as data, unconfirmed until
the Client confirms them.

### Consequences

- Good: G-09 is built and fully tested in Phase 4 without a provider; adding the provider is one
  adapter and one contract-suite run.
- Good: the assisted and bank-file routes keep tax payments usable if no provider is ever chosen.
- Bad: the bank-file route needs the person to upload the file and confirm — mitigated by the
  pre-filled confirmation step and reminders.
- Bad: tests that pass against the stub are **not** proof of a real provider integration (phase
  plan §0.4) — the production contract run is reported "not executed — no provider" until then.

### Confirmation

- `tests/test_taxproviders_contract.py` — every adapter passes the same parametrised suite
  (idempotency, transitions, cancel semantics, rounding); the production adapter is reported
  skipped "not executed — no provider".
- `lint-imports` — `numo9.taxpayments` cannot import `numo9.taxproviders.adapters`.
- Security suite — credentials encrypted, provider call logs redacted (P-06-T18).

## Pros and cons of the options

### Option 1 — interface + stub + bank file + production skeleton (+ assisted in G-09)

- Good, because every driver is met; the Client's choice only adds an adapter.
- Bad, because three adapters and a contract suite are more code than one integration.

### Option 2 — third-party provider only

- Good, because confirmations are automatic.
- Bad, because nothing can be built or tested before a contract; a single point of failure on due
  dates; fees on every payment.

### Option 3 — bank file only

- Good, because no third party and no fee.
- Bad, because confirmation is manual; banks' bill-payment file support varies.

### Option 4 — assisted only

- Good, because nothing to integrate.
- Bad, because money never moves from Numo9 — it does not meet decision 10 on its own.

## Open questions for the Client

1. Which route: a CRA-listed payment service provider (which one, whose account), the bank-file
   route (which bank, CPA 005 or bulk CSV), or assisted only for now?
2. Who pays the provider's fees (organisation, practice, Profitex)?
3. The provider's data residency (for the [data-residency register](../security/data-residency-register.md)).

## Go-live review (T-04-T04, 2026-12-07)

Phase 5 plan "ADR-003". P-06 is merged (#301) and G-09 uses only the interface. What is settled
and what is still open for release `v1.0.0`:

| Part of the decision | State at go-live |
|---|---|
| `TaxPaymentProvider` interface, normalised statuses, int cents | Implemented (P-06), contract suite green against the stub and the bank-file adapter |
| Idempotency: the G-09 key on every call; a timeout after *initiate* is followed by *status*, never a second *initiate* | Implemented; covered by the contract suite |
| Assisted route (pre-filled details, deep link, "record payment") | Always on, for every organisation, whatever the route |
| Bank bill-payment file fallback (CPA 005 / bulk CSV) | Implemented; per-bank payee details are Client input, unconfirmed until the Client confirms them |
| **Production provider** (which provider, account owner, fees, residency) | **Open — the Client has not chosen.** The production adapter stays behind the `taxpayments.production_provider` flag, off |

**Go-live configuration if no provider is chosen by the go/no-go meeting (T-05-T12):** every
organisation's route is *assisted only* or *bank file* (T-05-T08 "assisted route always on"); the
production adapter flag stays off; the tax-payment provider runbook entries apply to the bank-file
route only. This is a configuration of the decision above, not a new decision.

This ADR becomes **accepted** when the Client answers the open questions below and the chosen
provider passes the contract suite against its sandbox; the answer is recorded here (provider,
account owner, fee model, data-residency register entry) in the same pull request.

