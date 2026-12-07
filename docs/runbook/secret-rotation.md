# Secret rotation

Secrets live in SOPS-encrypted files decrypted only on the server at deploy; the full procedure,
tools and the "someone leaves" and "secret committed" cases are in
[Secrets and rotation runbook](../security/secrets-runbook.md). Field-level encryption keys for
SINs and bank details: [PII key rotation](../operations/pii-key-rotation.md).

| Secret | Rotate | How |
|---|---|---|
| Django `SECRET_KEY` | Yearly, and when someone with access leaves | New value with the old one kept as a fallback for one release (sessions survive) |
| Database passwords | Yearly / on departure | New role password, update secrets, deploy, revoke the old one |
| Stripe API keys and webhook signing secrets | On suspicion; when Stripe rolls them | `secrets.sh set <env> …`, deploy, then [replay failed events](stripe-webhook-replay.md) |
| Tax-payment provider credentials | Per provider contract | [Operations runbook — rotate provider credentials](../operations/runbook.md) |
| Email provider and DNS API keys | Yearly | Provider console, then secrets file |
| Object-storage keys | Yearly / on departure | New key pair, deploy, verify backups run, delete old key |
| Backup encryption keys | Never silently | Planned with the client (escrow copy updated); old keys kept as long as backups encrypted with them |
| SSH deploy keys | On departure | Replace in GitHub Environment secrets and the host's `authorized_keys` |

After every rotation: deploy, run the smoke suite, and record the rotation (date, secret, who) in
the change log — never the value.
