# Backup key management (S-05-T06)

The keys without which an encrypted backup is unreadable, where they live, how the Client holds
an escrow copy, how to prove that copy works, and how to rotate. Policy:
[backup and retention policy §6](backup-policy.md#6-key-custody).

| Key | Encrypts | Lives in | Escrowed |
|---|---|---|---|
| `PGBACKREST_REPO1_CIPHER_PASS` | database backups in `hel1` (incl. monthly / yearly archives) | SOPS `prod.sops.env` → server `.env.backup` | yes |
| `PGBACKREST_REPO2_CIPHER_PASS` | database backups in `fsn1` | same | yes |
| `RESTIC_PASSWORD` | documents backups | same | yes |
| Object Storage access keys (backup accounts) | — (access, not encryption) | same | no — re-issued in the Hetzner console |
| age identities (SOPS) | the SOPS files themselves | operators' machines (S-03-T03) | the Client's escrow age key is the escrow recipient |

Never in the repository, chat, email or a ticket in plain text. `infra/backup/keys/escrow.sh`
prints fingerprints (first 16 hex of SHA-256) only, never a key.

## 1. Secrets manager

The keys are entries of the SOPS + age encrypted environment (`infra/secrets/prod.sops.env`,
S-03-T03; Hetzner has no KMS, ADR-0002). Deploy decrypts them on the server only, into
`/opt/numo9/.env.backup` (mode 0600, root) for the backup timers and into the postgres
container's environment.

## 2. Escrow copy with the Client

1. The Client creates an **escrow age key pair** on a machine they control (`age-keygen -o
   numo9-escrow.key`), keeps the private key sealed (offline: printed QR / hardware token in a
   safe) and sends GMA only the **public** key (`age1…`).
2. GMA writes the recipients file: the Client's escrow public key + GMA's break-glass public key.
3. On the server (keys never leave it in plain text):
   `infra/backup/keys/escrow.sh create /opt/numo9/.env.backup recipients.txt /root/escrow`
   → `numo9-backup-escrow-<date>.age` (encrypted to both recipients) and
   `…-fingerprints.txt`.
4. Hand the `.age` file to the Client (two copies: their document vault + offline medium). File
   the fingerprints file and the handover date in the project's acceptance package — it proves
   which keys the escrow holds without revealing them.
5. Repeat after **every rotation** (§4): an escrow copy of old keys can't read new backups.

## 3. Test decrypt with the escrow key (drill)

At go-live, then **once a year** and after every rotation, with the Client present:

```bash
infra/backup/keys/escrow.sh verify numo9-backup-escrow-<date>.age numo9-escrow.key /opt/numo9/.env.backup
```

It decrypts the escrow file with the Client's escrow identity and compares each key with the one
in use (fingerprints). `escrow: OK` passes; `MISMATCH` means the escrow is stale — create and hand
over a new one. The yearly full restore drill (S-05-T08) restores **with the escrowed cipher
pass** to prove the backups themselves open with it.

## 4. Rotation

When: yearly; immediately when a person with access leaves or a key may have leaked.

- **restic password:** `restic key add` (new password) → update `RESTIC_PASSWORD` in SOPS →
  deploy → `restic key list` → `restic key remove <old id>`. The repository's master key is
  unchanged; every snapshot stays readable with the new password.
- **pgBackRest cipher pass** (can't be changed in place): create a **new repository path** with
  the new pass (`repo1-path=/pgbackrest-<year>`, new `PGBACKREST_REPO1_CIPHER_PASS`) →
  `stanza-create` → full backup → verification passes → keep the old path until its 35-day
  retention ends, then delete it. Monthly / yearly archives keep the pass they were made with:
  the escrow **history** (older `.age` files) must be kept for 7 years alongside them.
- **Object Storage keys:** create a new key in the Hetzner console → SOPS → deploy → check a
  backup run → delete the old key.
- After any rotation: new escrow copy (§2) and escrow drill (§3).

## 5. Key loss

- **Server lost, SOPS intact:** rebuild, deploy decrypts the keys — nothing else needed.
- **SOPS age identities lost:** the Client's escrow file + escrow key restore the backup keys;
  re-create SOPS recipients (S-03-T03) from them.
- **A cipher pass lost everywhere (no escrow):** the backups made with it are unreadable — take
  a new full backup immediately under a new pass and record the incident. This is why §3 is a
  drill, not a formality.
