# ADR-0018: In-house click-to-sign for engagement letters, with evidence on the letter and a provider interface

| | |
|---|---|
| **Status** | proposed — becomes accepted when the O-02 pull request is merged |
| **Date** | 2026-12-06 |
| **Deciders** | Obadah Abu Odeh — project lead and decision-maker (approval = merging the PR) |
| **Deliverable / task** | O-02-T05 / T19 (Phase 4 §1.4 assumption 6; risk "legal weight of click-to-sign") |

## Context and problem statement

An engagement (O-02) starts when the client organisation accepts the practice's engagement
letter. The phase plan asks for e-signature without a paid provider in Phase 4 (any provider fee
is the client's, Quotation §6), with enough evidence to show who agreed to which letter, and a way
to plug a provider in later without changing the screens or the engagement flow.

## Decision drivers

1. **Evidence that stands on its own**: signer, time, where from, what exactly was signed, what
   they agreed to — readable years later without Numo9's code.
2. **Tamper detection**: a changed letter must be detectable after signing.
3. **Only the right person signs**: an Owner of the organisation, never the practice.
4. **Immutability**: a signed letter never changes; a change is a new version and a new signature.
5. **Replaceable**: a DocuSign-like provider can take over behind an interface.

## Considered options

- **A — In-house click-to-sign, evidence on the letter row + certificate PDF, behind an
  `ESignatureProvider` protocol** (chosen).
- B — A paid provider now: fees, account and DPA not decided by the client; blocks Phase 4.
- C — Typed name only, no hash or certificate: weak evidence, no tamper detection.

## Decision outcome

Option A.

- Each issued letter is an `EngagementLetter` row (version per engagement) with its rendered text,
  the PDF stored with the **client organisation's** documents (A-06) and the PDF's **SHA-256**
  computed from the exact stored bytes at issue time.
- Signing (`signature_flow.sign`) requires the pending current version, an **Owner** of the
  organisation and the ticked consent; `InHouseClickToSign` records on the row: signer (user,
  name and e-mail as they were), `signed_at`, IP address, user agent, the consent text in the
  signer's language — and renders a **signature certificate PDF** (A-10 pipeline) with all of it,
  stored next to the letter with its own SHA-256. The engagement moves to `engaged` through the
  state machine (`via="signature"`, append-only transition row).
- `verify(letter, pdf)` recomputes the hash: an altered PDF fails.
- A signed row refuses any change (`SignedLetterImmutable`; DB check: a signed letter carries
  signer, time, hash and consent). Re-issuing makes a new version and withdraws the pending one;
  at most one pending letter per engagement (unique partial index).
- `PROVIDERS` maps a key to an `ESignatureProvider` (`request`, `sign`, `verify`); the letter
  stores which provider handled it.

### Consequences

- Good: no fee, no external dependency, evidence and fingerprints kept with the client's documents
  for the six-year retention; the flow and screens don't change when a provider is added.
- Bad: click-to-sign carries less legal weight than a qualified signature with identity proofing;
  the certificate relies on Numo9's authentication (2FA where the organisation requires it).
- Follow-up: client legal review of the consent wording; the production provider adapter if the
  client asks for one.
