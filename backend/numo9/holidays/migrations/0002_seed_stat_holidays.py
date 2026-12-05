"""Seed the 2026–2027 statutory holiday calendars (N-13-T02) from data/stat_holidays.json.

Idempotent (``numo9.holidays.seed.seed_calendars``); every seeded calendar is
``client_confirmed = False``.
"""

from typing import Any

from django.db import migrations


def forwards(apps: Any, schema_editor: Any) -> None:
    from numo9.holidays.seed import seed_calendars

    seed_calendars(
        apps.get_model("holidays", "StatHolidayCalendar"), apps.get_model("holidays", "StatHoliday")
    )


def backwards(apps: Any, schema_editor: Any) -> None:
    apps.get_model("holidays", "StatHolidayCalendar").objects.filter(
        client_confirmed=False
    ).delete()


class Migration(migrations.Migration):
    dependencies = [("holidays", "0001_stat_holiday_calendar")]

    operations = [migrations.RunPython(forwards, backwards)]
