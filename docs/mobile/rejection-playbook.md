# Store rejection playbook

Y-04-T23 · Deliverable Y-04. What to do the day App Review or Google Play rejects a Numo9
submission: who acts, in what order, and a reply template per common reason. Prevention is the
[pre-flight checklist](store-checklist.md); this page is the cure.

**Service level: a rejection received before 15:00 Eastern is answered or resubmitted the same
business day; one received later, by 12:00 Eastern the next business day.**

## The same-day loop

| Step | Within | Who | What |
|---|---|---|---|
| 1. Triage | 1 h | Release owner (on-call engineer) | Read the full message (App Store Connect › Resolution Center, or Play Console › Policy status / email). Copy it verbatim into the release log with the time. Classify: **metadata only**, **reviewer could not test** (2.1), **binary fix** (native or JS), or **disagree** (we comply and can show it). |
| 2. Decide the path | 2 h | Release owner + project lead | Metadata only → fix `mobile/store/listing/*.json` or the console answers. Reviewer could not test → refresh the demo account (`seed-review-account`, Y-04-T09) and reply. JS-only fix → new build anyway (a rejected version cannot be fixed by OTA: the reviewer tests the binary). Native fix → new build. Disagree → reply with evidence (template), no new build. |
| 3. Fix | 4 h | Developer on the task named in the rejection (Y-task id in the branch name) | Smallest change that answers the guideline; tests; the checklist row re-ticked with its evidence. |
| 4. Rebuild and resubmit | 5 h | Release owner | Bump the **patch** version (`mobile/package.json`), tag `mobile-vX.Y.Z`; the release workflow builds and submits; the project lead approves the `store-production` gate. Metadata-only: `make mobile-metadata DRY_RUN=0` (project lead's authorisation) and "Resubmit to App Review" / "Send for review". |
| 5. Reply | same day | Release owner | Reply in the Resolution Center / Play appeal with the template below, what changed, and where the reviewer can see it (screen path, demo login). Polite, factual, short; one message. |
| 6. Record | same day | Release owner | Release log: rejection text, guideline, root cause, fix commit, resubmission time, outcome. Add a pre-flight checklist row if the cause was new. |

Escalation: two rejections for the same guideline in a row → the project lead decides whether to
request a call with App Review (Resolution Center › "Request a call") or to appeal (Apple App
Review Board, Google Play appeal form). Never resubmit an unchanged binary without a reply.

## Reply templates — Apple App Review

Use the reviewer's guideline number in the first line. Replace everything in `<…>`.

### 2.1 — App completeness / reviewer could not sign in

> Hello, and thank you for the review.
>
> Numo9 is accounting and payroll software for Canadian organisations; every user is invited by
> their organisation, so the app has no sign-up screen. We have refreshed the demo account in
> App Review Information:
>
> - Owner experience: `<owner email>` / `<password>`
> - Employee experience: `<employee email>` / `<password>`
>
> The owner account opens Home, Sales, Capture, Approvals and More; the employee account opens
> Home, Pay, Requests and Time. Neither account uses two-step verification. The demo organisation
> contains Canadian sample invoices, bills, pay stubs and T4 slips. `<If the crash was real: We
> found the crash on <screen> and fixed it in build <version (build)>.>`

### 2.3 — Accurate metadata

> Thank you. We have updated `<field: description / screenshot / keywords>` so that it describes
> only features available in this version: `<what changed>`. The features named in the
> description are reachable as follows with the demo owner account: `<feature → path>`.

### 3.1.1 / 3.1.3 — In-app purchase

> Thank you. Numo9 does not sell anything in the app. Numo9 is business software sold to
> organisations for use by their owners and employees (guideline 3.1.3(c), enterprise services);
> people sign in with an account their organisation created. `<If we removed something: We
> removed the <link/button> on the Subscription screen; the screen now shows the organisation's
> package and renewal date as information only, without links or calls to action.>`

### 4.2 — Minimum functionality

> Thank you. Numo9 is a native app, not a website wrapper. With the demo owner account the
> reviewer can: photograph a receipt (Capture › Photo) — the image is cropped and compressed on
> the device and the extracted fields are reviewed with confidence indicators; approve a bill
> (Approvals) from a confirmation sheet showing amount, supplier and account; receive push
> notifications for approvals and payments;
> and, with the employee account, open pay stubs and T4 slips as PDFs to save or share.

### 5.1.1 — Data collection, purpose strings, account deletion

> Thank you. `<Purpose strings: We have rewritten the permission explanations: camera — "Numo9
> uses the camera to photograph receipts and bills you want to record."; photos — "…to import a
> receipt from your photos."; Face ID — "…to unlock Numo9 instead of your password." (EN and FR).>`
> `<Account deletion: Users can request deletion of their account in Settings › Delete my
> account; the request is confirmed in the app and processed by Numo9 as described in the
> privacy policy at <URL>.>`

### 5.1.2 — Data use and sharing

> Thank you. Numo9 does not track users across apps or websites and shares no data with data
> brokers or advertisers; it has no advertising. Crash reports (Sentry) contain no names,
> amounts or contact details. We have aligned the App Privacy answers with this:
> `<categories changed>`. The privacy manifest of build `<version (build)>` lists the
> required-reason APIs used.

### 2.5.2 — Downloaded code

> Thank you. Numo9 uses Expo Updates only for JavaScript and asset fixes executed by the
> built-in JavaScript engine; updates never add features, change the app's purpose, request
> permissions or alter native code. Each update is limited to the binary version it was built for.

## Reply templates — Google Play

### Permissions / Photo and video permissions

> We have removed `<permission>` from the app manifest in version `<version (code)>`. The app
> needs only: camera (photographing receipts), notifications (approvals and pay-stub alerts),
> biometric (unlock). Receipts are imported with the system photo picker, so the app does not
> request access to the photo library.

### Data safety mismatch

> We have updated the Data safety form to match version `<version (code)>`: `<data types
> added/removed>`. Data is encrypted in transit; users can request deletion of their account in
> the app (Settings › Delete my account) and at `<deletion URL>`.

### Account deletion requirement

> Users can request deletion of their Numo9 account in the app (Settings › Delete my account)
> and on the web at `<deletion URL>`, which is entered in App content › Data deletion.

### Financial features declaration / Financial services policy

> Numo9 is accounting and payroll software that an organisation uses for its own records. It does
> not offer personal loans, credit, money transmission, trading or cryptocurrency. Screens about
> loans only display the organisation's own existing loans. We have updated the financial
> features declaration accordingly.

### Target API level

> Version `<version (code)>` targets API level `<n>`, which meets the current requirement. It is
> uploaded to the `<track>` track.

### Metadata / deceptive behaviour

> We have revised `<title / short description / full description>` so that it describes only what
> the app does, without references to other platforms or claims we cannot show. The updated text
> is live in version `<…>`.

### Pre-launch report crash or ANR

> Thank you. The crash on `<device / Android version>` was caused by `<cause>` and is fixed in
> version `<version (code)>`, now on the internal track; its pre-launch report is clean.

## Where things are

- Listing text: `mobile/store/listing/*.json` → `python3 mobile/store/build_metadata.py`.
- Release pipeline and approval gate: `.github/workflows/mobile-release.yml` (environment
  `store-production`).
- Versioning: [versioning policy](versioning.md). Maintenance: [release runbook](release-runbook.md).
