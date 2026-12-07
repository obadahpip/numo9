"""Static checks of the backup configuration (S-05).

    python -m pytest -q -p no:cacheprovider infra/backup/tests      (needs pytest + PyYAML)

The production server and buckets are bought at deployment (ADR-0002); these tests prove the
files implement docs/operations/backup-policy.md: both repositories encrypted, retention, WAL
archiving for the 5-minute RPO, schedules, no secret in the repository, and metrics the S-04
alerts read.
"""

from __future__ import annotations

import configparser
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BACKUP = ROOT / "infra" / "backup"


def pgbackrest() -> configparser.ConfigParser:
    parser = configparser.ConfigParser(interpolation=None, strict=True)
    text = (BACKUP / "pgbackrest" / "pgbackrest.conf").read_text(encoding="utf-8")
    parser.read_string(text)
    return parser


def test_two_encrypted_repositories_in_hel1_and_fsn1() -> None:
    conf = pgbackrest()["global"]
    assert conf["repo1-s3-endpoint"] == "hel1.your-objectstorage.com"
    assert conf["repo2-s3-endpoint"] == "fsn1.your-objectstorage.com"
    assert conf["repo1-s3-bucket"] != conf["repo2-s3-bucket"]
    for repo in ("repo1", "repo2"):
        assert conf[f"{repo}-type"] == "s3"
        assert conf[f"{repo}-cipher-type"] == "aes-256-cbc"


def test_retention_covers_35_days_of_point_in_time_recovery() -> None:
    conf = pgbackrest()["global"]
    for repo in ("repo1", "repo2"):
        assert conf[f"{repo}-retention-full-type"] == "count"
        assert int(conf[f"{repo}-retention-full"]) * 7 >= 35  # weekly fulls
        assert int(conf[f"{repo}-retention-diff"]) >= 30


def test_no_secret_in_the_repository() -> None:
    text = (BACKUP / "pgbackrest" / "pgbackrest.conf").read_text(encoding="utf-8")
    for option in ("cipher-pass", "s3-key", "s3-key-secret"):
        assert not re.search(rf"^repo\d-{option}\s*=", text, re.MULTILINE), option


def test_wal_archiving_for_the_5_minute_rpo() -> None:
    conf = (BACKUP / "postgres" / "backup.conf").read_text(encoding="utf-8")
    assert "archive_mode = on" in conf
    assert "archive_command = 'pgbackrest --stanza=numo9 archive-push %p'" in conf
    timeout = int(re.search(r"archive_timeout = (\d+)", conf).group(1))  # type: ignore[union-attr]
    assert timeout <= 60
    assert "[numo9]" in (BACKUP / "pgbackrest" / "pgbackrest.conf").read_text(encoding="utf-8")


def test_full_weekly_and_diff_daily() -> None:
    full = (BACKUP / "systemd" / "numo9-backup-full.timer").read_text(encoding="utf-8")
    diff = (BACKUP / "systemd" / "numo9-backup-diff.timer").read_text(encoding="utf-8")
    assert "OnCalendar=Sun *-*-* 02:15:00" in full
    assert "OnCalendar=Mon..Sat *-*-* 02:15:00" in diff
    for kind in ("full", "diff"):
        service = (BACKUP / "systemd" / f"numo9-backup-{kind}.service").read_text(encoding="utf-8")
        assert f"run-backup.sh {kind}" in service
    policy = (ROOT / "docs" / "operations" / "backup-policy.md").read_text(encoding="utf-8")
    assert "Sunday 02:15" in policy


def test_backup_metrics_are_the_ones_the_alerts_read() -> None:
    script = (BACKUP / "pgbackrest" / "run-backup.sh").read_text(encoding="utf-8")
    rules = (ROOT / "infra" / "monitoring" / "prometheus" / "rules" / "numo9.yml").read_text(
        encoding="utf-8"
    )
    assert "numo9_backup_last_success_timestamp_seconds" in script
    assert 'numo9_backup_last_success_timestamp_seconds{kind=~"full|diff"}' in rules


def test_postgres_image_ships_pgbackrest_and_the_config() -> None:
    dockerfile = (BACKUP / "postgres" / "Dockerfile").read_text(encoding="utf-8")
    assert re.search(r"^FROM postgres:16\.\d+", dockerfile, re.MULTILINE)
    assert "pgbackrest" in dockerfile
    assert "COPY pgbackrest/pgbackrest.conf /etc/pgbackrest/pgbackrest.conf" in dockerfile


# ---- documents: restic (S-05-T03) --------------------------------------------------------------


def _lifecycle(name: str) -> dict[str, object]:
    import json

    return json.loads((BACKUP / "buckets" / f"{name}-lifecycle.json").read_text(encoding="utf-8"))


def test_documents_go_to_a_separate_bucket_with_the_policy_retention() -> None:
    script = (BACKUP / "restic" / "run-restic.sh").read_text(encoding="utf-8")
    assert "s3:https://fsn1.your-objectstorage.com/numo9-documents-backup" in script
    assert "--keep-daily 35 --keep-monthly 13 --keep-yearly 7" in script
    timer = (BACKUP / "systemd" / "numo9-backup-documents.timer").read_text(encoding="utf-8")
    assert "OnCalendar=*-*-* 03:15:00" in timer


def test_source_bucket_keeps_versions_and_expires_old_ones() -> None:
    [rule] = _lifecycle("files")["Rules"]  # type: ignore[misc]
    assert rule["Status"] == "Enabled"
    assert rule["NoncurrentVersionExpiration"]["NoncurrentDays"] == 30
    [backup_rule] = _lifecycle("documents-backup")["Rules"]  # type: ignore[misc]
    assert backup_rule["NoncurrentVersionExpiration"]["NoncurrentDays"] == 7


# ---- verification (S-05-T04) -------------------------------------------------------------------


def test_verification_runs_nightly_after_the_backup_and_feeds_the_alert() -> None:
    timer = (BACKUP / "systemd" / "numo9-backup-verify.timer").read_text(encoding="utf-8")
    assert "OnCalendar=*-*-* 05:15:00" in timer
    script = (BACKUP / "verify" / "verify-backup.sh").read_text(encoding="utf-8")
    rules = (ROOT / "infra" / "monitoring" / "prometheus" / "rules" / "numo9.yml").read_text(
        encoding="utf-8"
    )
    for metric in ("numo9_backup_verify_success", "numo9_backup_verify_last_run_timestamp_seconds"):
        assert metric in script and metric in rules
    # The scratch restore never archives into the production repository.
    assert "--archive-mode=off" in script and "archive_mode=off" in script
    assert "pgbackrest --stanza=numo9 check" in script


# ---- retention lifecycle and archives (S-05-T05) -----------------------------------------------


def test_backups_bucket_lifecycle_matches_the_retention_tiers() -> None:
    rules = {rule["ID"]: rule for rule in _lifecycle("backups")["Rules"]}  # type: ignore[attr-defined]
    monthly = rules["numo9-monthly-13-months"]
    yearly = rules["numo9-yearly-7-years"]
    assert monthly["Filter"]["Prefix"] == "monthly/" and monthly["Expiration"]["Days"] >= 13 * 30
    assert yearly["Filter"]["Prefix"] == "yearly/"
    assert yearly["Expiration"]["Days"] >= 7 * 365  # never before the 7-year lock ends
    assert 7 * 365 >= 6 * 366  # 7 years covers the CRA six-year retention


def test_yearly_archives_are_locked_seven_years_and_scheduled() -> None:
    script = (BACKUP / "archive" / "archive-backup.sh").read_text(encoding="utf-8")
    assert "--object-lock-mode COMPLIANCE" in script
    assert 'retain_years="${ARCHIVE_RETAIN_YEARS:-7}"' in script
    monthly = (BACKUP / "systemd" / "numo9-archive-monthly.timer").read_text(encoding="utf-8")
    yearly = (BACKUP / "systemd" / "numo9-archive-yearly.timer").read_text(encoding="utf-8")
    assert "OnCalendar=*-*-08 06:15:00" in monthly
    assert "OnCalendar=*-01-08 06:45:00" in yearly
    assert "archive-copy=y" in (BACKUP / "pgbackrest" / "pgbackrest.conf").read_text(
        encoding="utf-8"
    )


# ---- restore drill (S-05-T07) ------------------------------------------------------------------


def test_restore_drill_restores_latest_and_pitr_to_a_new_instance_in_hel1() -> None:
    script = (BACKUP / "restore" / "restore_drill.sh").read_text(encoding="utf-8")
    assert "--location hel1" in script
    assert "--type=time" in script and "--type=default" in script
    assert "--archive-mode=off" in script  # never writes into the production repository
    assert 'rto_minutes="${DRILL_RTO_MINUTES:-60}"' in script
    tb = (BACKUP / "restore" / "tb.sql").read_text(encoding="utf-8")
    assert "e.date <= :as_of" in tb and "('accounting'), ('tax')" in tb
