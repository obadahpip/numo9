# CRA XML schemas — tax year 2026 (N-08-T02)

**Status: the official schema files are not here yet.** The build environment could not download
them (canada.ca is not reachable from it), and Numo9 never writes its own version of a CRA schema.
A person must drop the official package in.

## Which package

Slips for tax year 2026 (T4, T4A, T5 and their Summaries, with the T619 transmittal) are filed from
January 2027, so they use the CRA's **2027** schema package:

| | |
|---|---|
| File | `xmlschm1-27-1.zip` (version 1-27-1, last updated 23 September 2026, about 185 KB) |
| Official URL | <https://www.canada.ca/content/dam/cra-arc/serv-info/eservices/xmlschm1-27-1.zip> |
| Listed on | CRA "Get ready to file" — <https://www.canada.ca/en/revenue-agency/services/e-services/filing-information-returns-electronically-t4-t5-other-types-returns-overview/filing-information-returns-electronically-t4-t5-other-types-returns-what-you-should-know-before.html> |
| Accepted | from 11 January 2027 (T619 2027 version) |

`xmlschm1-26-3.zip` is the 2026 package (returns filed in 2026, accepted until 22 December 2026) —
not the one for tax year 2026.

## Install it

```bash
cd backend
python manage.py yearend_xsd 2026 --install ~/Downloads/xmlschm1-27-1.zip
python manage.py yearend_xsd 2026 --check
```

`--install` extracts only the `.xsd` files (byte for byte, no other file, no path outside this
folder), records each file's SHA-256 and size and the root schema in `manifest.json`, sets
`status` to `installed` and loads the set with `xmlschema` to prove it compiles. If the archive has
more than one top-level schema, the command lists them: run it again with `--root <file>`. Commit
the `.xsd` files and the updated `manifest.json` together.

`--check` fails when a file is missing or differs from the recorded checksum.

## Every year

Add a folder for the new tax year with its own `manifest.json` (copy this one, change the tax year,
package, URLs and filing window from the CRA pages) and install that year's package. Earlier
folders stay for the record. The CRA accepts a return in the schema version of the year it is
**filed**, so an amendment of 2026 slips filed in 2028 is validated with the 2027 tax-year folder's
successor (the package whose filing window covers the filing date — N-08-T15 / T19 choose it).
