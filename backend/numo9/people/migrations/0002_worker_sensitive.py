"""Encrypted SIN and bank details on the worker, cached SIN last three digits (M-01-T03)."""

from django.db import migrations, models

import numo9.security.fields


class Migration(migrations.Migration):
    dependencies = [
        ("people", "0001_worker"),
    ]

    operations = [
        migrations.AddField(
            model_name="worker",
            name="bank_account",
            field=numo9.security.fields.EncryptedField(
                blank=True,
                db_default="",
                default="",
                max_length=12,
                verbose_name="bank account number",
            ),
        ),
        migrations.AddField(
            model_name="worker",
            name="bank_institution",
            field=numo9.security.fields.EncryptedField(
                blank=True,
                db_default="",
                default="",
                max_length=3,
                verbose_name="bank institution number",
            ),
        ),
        migrations.AddField(
            model_name="worker",
            name="bank_transit",
            field=numo9.security.fields.EncryptedField(
                blank=True,
                db_default="",
                default="",
                max_length=5,
                verbose_name="bank transit number",
            ),
        ),
        migrations.AddField(
            model_name="worker",
            name="sin",
            field=numo9.security.fields.EncryptedField(
                blank=True,
                db_default="",
                default="",
                max_length=9,
                verbose_name="social insurance number",
            ),
        ),
        migrations.AddField(
            model_name="worker",
            name="sin_last3",
            field=models.CharField(
                blank=True,
                db_default="",
                default="",
                max_length=3,
                verbose_name="SIN last three digits",
            ),
        ),
    ]
