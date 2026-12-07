"""Permissions of the UAT sign-off sheet (T-02-T03) — platform scope.

- ``uat.test`` — open the sheet, record a row's result (passed / failed / blocked), add or remove
  evidence, link defects, export the sheet. System role **UAT tester** (``uat_tester``).
- ``uat.sign`` — sign the run off (typed name; accepted, or accepted with the minor-defect list
  of Agreement 7.5) and set its delivery date. System role **UAT decision-maker**
  (``uat_decision_maker``), which also holds ``uat.test`` to read the sheet. A tester can't sign.

The Platform owner holds both (every platform permission).
"""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, Scope, register

UAT_TEST = register(
    Permission(
        "uat.test",
        _("Run UAT: record row results, evidence and defect links on the sign-off sheet"),
        "platform",
        Risk.MEDIUM,
        Scope.PLATFORM,
    )
)
UAT_SIGN = register(
    Permission(
        "uat.sign",
        _("Sign the UAT sheet off as the client's decision-maker"),
        "platform",
        Risk.CRITICAL,
        Scope.PLATFORM,
    )
)
