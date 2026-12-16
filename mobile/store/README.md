# mobile/store — store listings as code (Y-04-T12)

The App Store and Google Play listings of the Numo9 app, in Canadian English and Canadian French,
kept in the repository and uploaded with Fastlane. Binaries are not handled here (EAS Submit,
`.github/workflows/mobile-release.yml`); screenshots are added by Y-04-T11.

```
listing/en-CA.json, listing/fr-CA.json   the copy (Y-04-T10) — the only files you edit
build_metadata.py                        builds metadata/ from listing/, checks every store limit
metadata/<locale>/*.txt                  App Store Connect (Fastlane deliver) — generated
metadata/android/<locale>/*.txt          Google Play (Fastlane supply) — generated; also
                                         account_deletion_url.txt (Y-04-T08: Play Console › App
                                         content › Data deletion — entered by hand, not uploaded)
fastlane/Fastfile, fastlane/Appfile      upload lanes (ios metadata, android metadata,
                                         android release_notes)
tests/test_build_metadata.py             pytest: limits, platform rules, generated folders
```

## Change the copy

1. Edit `listing/en-CA.json` and `listing/fr-CA.json` (both, in the same change).
2. `python3 mobile/store/build_metadata.py` — regenerates `metadata/`; refuses to write when a
   field breaks a rule.
3. `python3 mobile/store/build_metadata.py --check --report` — what CI runs; prints each field's
   length against its limit.
4. `python scripts/i18n/glossary_lint.py --locale fr-CA --json mobile/store/listing/fr-CA.json`
   — French glossary (and `--locale en-CA` for the English list).
5. Get the client's written approval of the new copy (see `docs/mobile/store-listing.md`).

Rules the builder enforces:

| Store       | Field                                                                         | Limit         |
| ----------- | ----------------------------------------------------------------------------- | ------------- |
| App Store   | name / subtitle                                                               | 30 / 30       |
| App Store   | keywords (commas count; no spaces after commas, no repeats, not the app name) | 100           |
| App Store   | promotional text                                                              | 170           |
| App Store   | description / what's new                                                      | 4,000 / 4,000 |
| Google Play | title / short description                                                     | 30 / 80       |
| Google Play | full description / what's new                                                 | 4,000 / 500   |

Also: no empty field, no unresolved `{placeholder}`, `https://` URLs, and no other platform's
names (no Android / Google Play on the App Store; no iPhone / iPad / iOS / Face ID / Touch ID /
Apple on Google Play). Generated files have no final newline (it would count towards the limit).

## Upload

```bash
make mobile-metadata DRY_RUN=local   # build + checks only, no console contacted
make mobile-metadata                 # DRY_RUN=1: Fastlane validates against both consoles
make mobile-metadata DRY_RUN=0       # publishes the text to both consoles

# Google Play "What's new" belongs to a release: set it on a build already uploaded
cd mobile/store && DRY_RUN=0 VERSION_CODE=42 TRACK=internal fastlane android release_notes
```

Needs Fastlane (`gem install fastlane` or `brew install fastlane`; not a repository dependency)
and these environment variables — the GitHub secrets of the same names for the workflow; never
commit them:

| Variable                      | What it is                                                                                    | Who issues it                                                                  |
| ----------------------------- | --------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------ |
| `ASC_KEY_ID`, `ASC_ISSUER_ID` | App Store Connect API key id and issuer id                                                    | Client's App Store Connect, Users and Access › Integrations (role App Manager) |
| `ASC_KEY_P8`                  | Content of the `.p8` private key                                                              | same — downloadable once; keep in the client vault                             |
| `PLAY_SERVICE_ACCOUNT_JSON`   | Google Cloud service-account key (JSON) with Play Console access to the app (Release manager) | Client's Play Console, Users and permissions                                   |

`DRY_RUN=1` maps to deliver `verify_only` and supply `validate_only`: the consoles check the text
and nothing changes. Production metadata changes follow Plan §5.4 like releases: the project lead
authorises `DRY_RUN=0`.

Settings not covered by deliver / supply text files and set once in the consoles (Y-04-T13):
availability (Canada first), price (free), age rating / IARC questionnaire, App Privacy and Data
safety answers (Y-04-T07), the account-deletion URL (Y-04-T08) and the App Review demo account
(Y-04-T09, kept out of the repository).
