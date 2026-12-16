#!/usr/bin/env python3
"""Store metadata as code (Y-04-T12): build the Fastlane folders from the listing copy.

    python3 mobile/store/build_metadata.py           # write metadata/ (deliver) and
                                                     # metadata/android/ (supply)
    python3 mobile/store/build_metadata.py --check   # CI: fail on a limit, a rule or a stale file
    python3 mobile/store/build_metadata.py --report  # print every field with its length / limit

Source: ``listing/en-CA.json`` and ``listing/fr-CA.json`` (Y-04-T10, the copy the client
approves). Output, one text file per field without a final newline (a newline would count
towards the limit), in the layouts Fastlane reads:

- App Store Connect (``deliver``): ``metadata/<locale>/{name,subtitle,keywords,promotional_text,
  description,release_notes,support_url,marketing_url,privacy_url}.txt`` and
  ``metadata/{copyright,primary_category,secondary_category}.txt``;
- Google Play (``supply``): ``metadata/android/<locale>/{title,short_description,
  full_description}.txt`` and ``metadata/android/<locale>/changelogs/default.txt``.

Never edit the generated files; change the listing JSON and re-run. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LISTING = HERE / "listing"
METADATA = HERE / "metadata"
LOCALES = ("en-CA", "fr-CA")

# Store limits in characters (App Store Connect and Play Console field limits).
APP_STORE_LIMITS = {
    "name": 30,
    "subtitle": 30,
    "keywords": 100,
    "promotionalText": 170,
    "description": 4000,
    "releaseNotes": 4000,
}
PLAY_LIMITS = {
    "title": 30,
    "shortDescription": 80,
    "fullDescription": 4000,
    "changelog": 500,
}
APP_STORE_FILES = {
    "name": "name.txt",
    "subtitle": "subtitle.txt",
    "keywords": "keywords.txt",
    "promotionalText": "promotional_text.txt",
    "description": "description.txt",
    "releaseNotes": "release_notes.txt",
}
PLAY_FILES = {
    "title": "title.txt",
    "shortDescription": "short_description.txt",
    "fullDescription": "full_description.txt",
    "changelog": "changelogs/default.txt",
}
URL_FILES = {
    "support": "support_url.txt",
    "marketing": "marketing_url.txt",
    "privacy": "privacy_url.txt",
}
# Google Play only (Y-04-T08): the web page to request account deletion — entered in Play Console
# › App content › Data deletion (not uploaded by supply; kept here so the listing and the app agree:
# the app's Settings › Delete my account sends the same request).
PLAY_URL_FILES = {
    "accountDeletion": "account_deletion_url.txt",
}
# Each store refuses the other platform's names in its listing (Apple 2.3.10; Play metadata policy).
NOT_ON_APP_STORE = re.compile(r"\b(?:Android|Google Play|Play Store)\b", re.IGNORECASE)
NOT_ON_PLAY = re.compile(r"\b(?:iPhone|iPad|iOS|App Store|Face ID|Touch ID|Apple)\b", re.IGNORECASE)
PLACEHOLDER = re.compile(r"\{[a-zA-Z]+\}")
# App-level settings (not per language). Categories are App Store Connect identifiers.
# The copyright line names the year of first publication and the rights holder (the client's
# legal entity, to be confirmed with the client before the first submission).
GLOBAL_FILES = {
    "primary_category.txt": "BUSINESS",
    "secondary_category.txt": "FINANCE",
    "copyright.txt": "2026 Numo9",
}


def load(locale: str, listing: Path = LISTING) -> dict[str, dict[str, str]]:
    data: dict[str, dict[str, str]] = json.loads((listing / f"{locale}.json").read_text("utf-8"))
    return data


def _fill(text: str, values: dict[str, str]) -> str:
    # Two passes: {intro}/{body} bring in text that itself holds {biometric} / {device}.
    for _ in range(2):
        text = PLACEHOLDER.sub(lambda m: values.get(m.group(0)[1:-1], m.group(0)), text)
    return text


def resolve(data: dict[str, dict[str, str]]) -> dict[str, dict[str, str]]:
    """The final text of every field, with the shared parts and platform phrases filled in."""
    shared = data["shared"]
    apple = {
        "intro": shared["intro"],
        "body": shared["body"],
        "biometric": shared["biometricAppStore"],
        "device": shared["deviceAppStore"],
    }
    google = {**apple, "biometric": shared["biometricPlay"], "device": "Android"}
    return {
        "appStore": {k: _fill(v, apple) for k, v in data["appStore"].items()},
        "play": {k: _fill(v, google) for k, v in data["play"].items()},
        "urls": dict(data["urls"]),
    }


def validate(locale: str, fields: dict[str, dict[str, str]]) -> list[str]:
    errors: list[str] = []
    for store, limits in (("appStore", APP_STORE_LIMITS), ("play", PLAY_LIMITS)):
        values = fields.get(store, {})
        for key in sorted(limits.keys() ^ values.keys()):
            errors.append(
                f"{locale} {store}.{key}: {'missing' if key in limits else 'unknown field'}"
            )
        for key, limit in limits.items():
            text = values.get(key, "")
            where = f"{locale} {store}.{key}"
            if not text.strip():
                errors.append(f"{where}: empty")
            if len(text) > limit:
                errors.append(f"{where}: {len(text)} characters, limit {limit}")
            if PLACEHOLDER.search(text):
                errors.append(f"{where}: unresolved {PLACEHOLDER.search(text).group(0)}")  # type: ignore[union-attr]
            if text != text.strip():
                errors.append(f"{where}: leading or trailing whitespace")
            banned = NOT_ON_APP_STORE if store == "appStore" else NOT_ON_PLAY
            if match := banned.search(text):
                errors.append(f"{where}: names the other platform ({match.group(0)!r})")
    keywords = fields.get("appStore", {}).get("keywords", "")
    words = [w.strip() for w in keywords.split(",")]
    if any(not w for w in words):
        errors.append(f"{locale} appStore.keywords: empty keyword (double or trailing comma)")
    if any(w != w.strip() or ", " in keywords for w in words):
        errors.append(f"{locale} appStore.keywords: no spaces after commas (they count)")
    if len({w.lower() for w in words}) != len(words):
        errors.append(f"{locale} appStore.keywords: a keyword repeats")
    if any(w.lower() == "numo9" for w in words):
        errors.append(f"{locale} appStore.keywords: the app name is indexed already")
    for key in (*URL_FILES, *PLAY_URL_FILES):
        url = fields.get("urls", {}).get(key, "")
        if not url.startswith("https://"):
            errors.append(f"{locale} urls.{key}: must be an https URL (got {url!r})")
    return errors


def render(listing: Path = LISTING) -> tuple[dict[str, str], list[str]]:
    """``relative path → content`` of every generated file, and the validation errors."""
    files: dict[str, str] = {}
    errors: list[str] = []
    for name, value in GLOBAL_FILES.items():
        files[name] = value
    for locale in LOCALES:
        fields = resolve(load(locale, listing))
        errors += validate(locale, fields)
        for key, name in APP_STORE_FILES.items():
            files[f"{locale}/{name}"] = fields["appStore"].get(key, "")
        for key, name in URL_FILES.items():
            files[f"{locale}/{name}"] = fields["urls"].get(key, "")
        for key, name in PLAY_FILES.items():
            files[f"android/{locale}/{name}"] = fields["play"].get(key, "")
        for key, name in PLAY_URL_FILES.items():
            files[f"android/{locale}/{name}"] = fields["urls"].get(key, "")
    return files, errors


def stale(files: dict[str, str], root: Path = METADATA) -> list[str]:
    problems = []
    for name, content in files.items():
        path = root / name
        if not path.exists():
            problems.append(f"{name}: missing (run build_metadata.py)")
        elif path.read_text("utf-8") != content:
            problems.append(f"{name}: out of date (run build_metadata.py)")
    known = set(files)
    for path in sorted(root.rglob("*.txt")) if root.exists() else []:
        rel = path.relative_to(root).as_posix()
        if rel not in known:
            problems.append(f"{rel}: not generated from the listing (remove it)")
    return problems


def report(listing: Path = LISTING) -> list[str]:
    lines = []
    for locale in LOCALES:
        fields = resolve(load(locale, listing))
        for store, limits in (("appStore", APP_STORE_LIMITS), ("play", PLAY_LIMITS)):
            for key, limit in limits.items():
                lines.append(f"{locale:6} {store:8} {key:17} {len(fields[store][key]):5} / {limit}")
    return lines


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="verify instead of writing")
    parser.add_argument("--report", action="store_true", help="print lengths and limits")
    args = parser.parse_args(argv)
    files, errors = render()
    if args.report:
        print("\n".join(report()))
    if args.check:
        errors += stale(files)
    elif not errors:
        for name, content in files.items():
            path = METADATA / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
    for error in errors:
        print(f"build_metadata: {error}")
    if errors:
        return 1
    verb = "verified" if args.check else "written"
    print(f"build_metadata: {len(files)} files {verb} in {METADATA}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
