# UAT scripts — Component U · SaaS, packages and billing

Product catalogue, packages and prices, the entitlement engine, Stripe subscription billing, the
30-day trial, the platform owner console, the demo organisation and the founding offer. Billing
steps run against Stripe **test mode** on staging (test cards; no real charge). Data set and
conventions: [UAT test scripts](index.md).

## U-01 · Product catalogue

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| U-01-AC1 | every feature-gated endpoint and screen declares the feature key it needs | 1. Open the latest `main` CI run, backend job, step `python manage.py check_feature_keys`.<br>2. As Owner of an organisation on a package without Payroll, open `/o/<org>/payroll/runs`. | Automated: `backend/tests/test_feature_key_ci_check.py` | The CI step lists every business endpoint with its feature key and fails on an undeclared one; the gated screen explains "Payroll isn't in this organisation's package" (it names the product) instead of an error. | gap-41 |
| U-01-AC2 | the key → product mapping is exported as the in-app feature matrix | 1. As Owner, open `/o/<org>/settings/package-features`.<br>2. As Platform owner, open `/console/products` and export the feature matrix (CSV and XLSX). | Automated: `backend/tests/test_catalogue_export.py` | The in-app page lists every feature with the product it belongs to and the packages that include it (current package marked); the export has one row per feature key (row count = keys in the catalogue). | gap-41, gap-61 |

## U-02 · Packages and pricing

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| U-02-AC1 | a price change dated next month does not alter current subscriptions | 1. As Platform owner, open `/console/packages/<code>` for the package Maple & Pine is on and add a monthly price effective the 1st of next month (+10 %).<br>2. Open Maple & Pine's `/o/<org>/settings/subscription`.<br>3. Check the Stripe test dashboard for the subscription's next invoice. | Package of Maple & Pine; new price effective next month.<br>Automated: `backend/tests/test_packages_future_price.py` | The current price and the next renewal before the effective date are unchanged; the new price version is listed as future-dated in the console, never applied retroactively. | — |
| U-02-AC2 | a package can be retired without affecting subscribers | 1. Create a test package with one subscriber (subscribe Birch Test Org with a test card).<br>2. In `/console/packages/<code>` choose **Retire package**.<br>3. Open `/start/trial` on the website and Birch's subscription page. | Test package; Stripe test card 4242 4242 4242 4242.<br>Automated: `backend/tests/test_packages_lifecycle.py` | The package disappears from sign-up and pricing; Birch keeps its subscription, price and access; deleting a package with subscribers is refused. | — |

## U-03 · Entitlement engine

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| U-03-AC1 | downgrading removes write access to the removed product immediately while keeping read access to historical data | 1. Birch Test Org on a package with Inventory: create an item and a stock adjustment.<br>2. As Owner, change to a package without Inventory at `/o/<org>/settings/subscription` (**Change the package**).<br>3. Open `/o/<org>/inventory/items`, then try **New item** and editing the existing item. | Package with and without Inventory.<br>Automated: `backend/tests/test_entitlements_engine.py` | Right after the change the items and history are still readable; creating or editing is refused with "Inventory isn't in this organisation's package" and a link to see what's in each package. | gap-06, gap-41 |
| U-03-AC2 | gated screens never silently redirect | 1. On the package without Inventory, open `/o/<org>/inventory/items/new` and `/o/<org>/sales/credit-notes/new` (Accounting in package) directly.<br>2. Note the address bar. | Automated: `frontend/e2e/entitlements-gating.spec.ts` | The address stays as typed; the gated screen shows the explicit "isn't in this organisation's package" panel; the credit note opens its full page. | gap-06, gap-14, gap-41 |

## U-04 · Subscription billing (Stripe)

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| U-04-AC1 | webhook replay creates no duplicate | 1. Subscribe Birch Test Org with a test card at `/subscribe`.<br>2. In the Stripe test dashboard, resend the `invoice.paid` and `customer.subscription.updated` events to the staging webhook.<br>3. Open Birch's `/o/<org>/settings/subscription` invoice list. | Stripe test mode.<br>Automated: `backend/tests/test_billing_webhook.py` | One invoice and one receipt per Stripe invoice; the replayed events change nothing (no second invoice, no second founding slot). | gap-13 |
| U-04-AC2 | a failed renewal moves the organisation to grace then read-only exactly on schedule | 1. Subscribe Birch with the Stripe test card that fails on renewal (4000 0000 0000 0341) and advance the Stripe test clock past the renewal date.<br>2. Open the subscription page after the failure, after day 3, 5, 7 (advance the test clock).<br>3. After the grace end try to create an invoice. | Stripe test clock; failing card.<br>Automated: `backend/tests/test_billing_dunning.py` | Past due with grace on the failure; retries on day 3, 5 and 7; at the grace end exactly the organisation becomes read-only (records readable, creating refused) and the owner is told how to pay. | — |
| U-04-AC3 | a practice user never sees a billing screen for their own account | 1. As the UAT Practice accountant, open the user menu and `/p/<practice>` settings.<br>2. Open `/subscribe` and Maple & Pine's `/o/<org>/settings/subscription`. | Automated: `backend/tests/test_billing_security.py` | No billing screen for the practice (accountants are free); in Maple & Pine the subscription page is read-only for the accountant: "Only the organisation's owner can change the package." | — |

## U-05 · 30-day free trial

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| U-05-AC1 | conversion on day 30 at 23:59 organisation-local time retains every record | 1. Start a trial at `/start/trial` (new organisation "Trial UAT Ltd.", Ontario), add a contact and an invoice.<br>2. GMA sets the trial end to today on staging; at 23:59 Toronto time subscribe with a test card.<br>3. After midnight, open the organisation. | New trial organisation.<br>Automated: `backend/tests/test_trial_expiry.py` | The organisation is active (not expired); the contact and invoice are there; no data was lost. | — |
| U-05-AC2 | a second trial with the same BN is refused | 1. At `/start/trial`, start a trial with BN 123456782.<br>2. Start another trial with the same BN (also try "123456782RT0001" and spaces). | BN 123456782.<br>Automated: `backend/tests/test_trial_registry.py` | The second sign-up is refused with a message that a trial already exists for this Business Number (normalised: spaces and the RT suffix don't get around it). | — |

## U-06 · Platform owner console

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| U-06-AC1 | impersonation sessions are time-boxed and listed in the organisation's audit log | 1. As Platform support (2FA on), open `/console/organisations/<org>` for Maple & Pine and choose **Sign in as** the Owner; enter a reason and 30 minutes.<br>2. Edit a contact; then **End session**.<br>3. As the Maple & Pine Owner, open `/o/<org>/settings/audit-log`. | Automated: `backend/tests/test_platform_impersonation_audit.py` | A banner shows the session and its time left; it ends by itself at the time limit (at most 2 hours). The organisation's audit log lists the session start (with reason), the contact change made "by support as Owner" and the end. | — |

## U-07 · Demo organisation

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| U-07-AC1 | demo creation under 10 s | 1. Signed out, open the website `/demo` and choose to open the demo; time it from the click to the dashboard.<br>2. Repeat three times. | Automated: `backend/tests/test_demo_cloning.py` | The demo dashboard opens in under 10 seconds each time, watermarked as a demo, with the Canadian sample data (customers, invoices incl. a revised invoice, bank transactions, payroll, assets, filed GST periods). | — |
| U-07-AC2 | demo data never appears in platform metrics | 1. Note the console metrics at `/console` (active organisations, MRR, trials).<br>2. Open three demos.<br>3. Reload the metrics and the metrics drill-down lists. | Automated: `backend/tests/test_demo_exclusions.py` | Metrics and drill-downs are unchanged; demo organisations are listed only in the demo manager panel. | — |
| U-07-AC3 | reset restores the seed exactly | 1. In a demo, change a contact's name, delete a draft invoice and add a bill.<br>2. Choose **Reset demo** in the demo bar.<br>3. Compare the trial balance report with a fresh demo's. | Automated: `backend/tests/test_demo_reset.py` | After reset the changes are gone and the trial balance, contact list and document counts equal a fresh demo's. | — |

## U-08 · Founding offer (first 1,000)

| Ref | Criterion | Steps | Test data | Expected result | Gap |
|---|---|---|---|---|---|
| U-08-AC1 | 1,500 concurrent first payments yield exactly 1,000 founding entitlements | 1. Open the CI run of `tests/test_founding_allocation.py` (concurrent allocations against PostgreSQL).<br>2. On staging, open `/console/founding` and the website pricing page counter. | Automated: `backend/tests/test_founding_allocation.py` | The concurrency test allocates exactly the cap and never more; the console shows allocated / cap with every slot audited; the website shows "{remaining} of 1,000 founding places left" with remaining = cap − allocated. | — |
| U-08-AC2 | an organisation that churns and returns keeps or loses founding status per a configurable rule | 1. In `/console/founding`, note the churn rule (keep whenever it returns / lose on cancellation / keep if it returns within N days, 90 by default).<br>2. Cancel a founding test organisation's subscription in Stripe test mode, then resubscribe.<br>3. Change the rule and repeat with a second test organisation. | Two founding test organisations.<br>Automated: `backend/tests/test_founding_churn.py` | Each return follows the configured rule (slot kept, or released and the counter decremented); each allocation and release is listed with its reason. | — |
