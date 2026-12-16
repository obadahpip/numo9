"""Y-04-T09 — App Review demo account: ``manage.py seed_review_account`` and its wrapper
``mobile/scripts/seed-review-account``.

Acceptance (script test): idempotent — two runs give the same organisation (same public id), the
same two members, the demo data back to the seed (pristine hash = the template's) and the
reviewers' accounts refreshed (password from the environment, verified email, no 2FA). The
reviewers sign in exactly like the app (password grant, bearer token) and land in their
experience: the owner in the organisation as ``owner``, the employee with ``/me/employee``.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from allauth.mfa.models import Authenticator
from django.conf import settings
from django.core.management import CommandError, call_command

from numo9.accounts.models import User
from numo9.contacts.models import Contact
from numo9.demo.cloning import pristine_hash, template_for
from numo9.demo.review import REVIEW_ORG_NAME
from numo9.security import bruteforce
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember, OrganisationRole
from tests.mobile_helpers import X_CLIENT_IOS, App, sign_in, tokens

pytestmark = [pytest.mark.django_db]

SCRIPT = Path(settings.BASE_DIR).resolve().parent / "mobile" / "scripts" / "seed-review-account"
OWNER = "appreview.owner@numo9-review.example"
EMPLOYEE = "appreview.employee@numo9-review.example"
OWNER_PW = "Review-Owner-2026-kiwi!"  # test values only; the real ones live in the secrets
EMPLOYEE_PW = "Review-Employee-2026-fig!"
ENV = {
    "NUMO9_REVIEW_OWNER_EMAIL": OWNER,
    "NUMO9_REVIEW_OWNER_PASSWORD": OWNER_PW,
    "NUMO9_REVIEW_EMPLOYEE_EMAIL": EMPLOYEE,
    "NUMO9_REVIEW_EMPLOYEE_PASSWORD": EMPLOYEE_PW,
}


@pytest.fixture
def review_env(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    for name, value in ENV.items():
        monkeypatch.setenv(name, value)
    return dict(ENV)


def _run() -> str:
    from io import StringIO

    out = StringIO()
    call_command("seed_review_account", stdout=out)
    return out.getvalue()


def _review_org() -> Organisation:
    return Organisation.objects.get(name=REVIEW_ORG_NAME, is_demo=True)


def _members(org: Organisation) -> dict[str, str]:
    return {
        m.user.email: m.role
        for m in OrganisationMember.objects.filter(organisation=org).select_related("user")
    }


@pytest.mark.usefixtures("review_env")
def test_two_runs_same_organisation_data_refreshed_accounts_reset() -> None:
    first = _run()
    assert "App Review demo created" in first
    assert OWNER_PW not in first and EMPLOYEE_PW not in first  # never prints a password
    org = _review_org()
    public_id = org.public_id
    assert _members(org) == {OWNER: OrganisationRole.OWNER, EMPLOYEE: OrganisationRole.EMPLOYEE}
    assert pristine_hash(org) == template_for().pristine_hash

    # A reviewer changes data, turns on 2FA and gets locked out; the owner's password drifts.
    with org_context(org):
        Contact(organisation=org, display_name="Added by a reviewer", roles=["customer"]).save()
    assert pristine_hash(org) != template_for().pristine_hash
    owner = User.objects.get(email=OWNER)
    Authenticator.objects.create(user=owner, type=Authenticator.Type.TOTP, data={"secret": "x"})
    owner.set_password("something-else-entirely-9")
    owner.save()
    for _ in range(bruteforce.threshold()):
        bruteforce.record_failure(OWNER)

    second = _run()
    assert "App Review demo refreshed" in second
    assert Organisation.objects.filter(name=REVIEW_ORG_NAME).count() == 1
    org = _review_org()
    assert org.public_id == public_id  # same organisation
    assert _members(org) == {OWNER: OrganisationRole.OWNER, EMPLOYEE: OrganisationRole.EMPLOYEE}
    assert pristine_hash(org) == template_for().pristine_hash  # data back to the seed
    with org_context(org):
        assert not Contact.objects.filter(display_name="Added by a reviewer").exists()
    assert not Authenticator.objects.filter(user__email__in=[OWNER, EMPLOYEE]).exists()
    assert bruteforce.locked_for(OWNER) == 0
    assert User.objects.filter(email__in=[OWNER, EMPLOYEE]).count() == 2

    # A third run changes nothing more: still one organisation, one worker link.
    _run()
    assert Organisation.objects.filter(name=REVIEW_ORG_NAME).count() == 1
    assert _review_org().public_id == public_id


@pytest.mark.usefixtures("review_env")
def test_reviewers_sign_in_like_the_app_without_a_code() -> None:
    _run()
    org = _review_org()
    header = {"HTTP_X_NUMO9_ORG": str(org.public_id)}

    owner = App(tokens(OWNER, OWNER_PW)["access_token"], X_CLIENT_IOS)
    orgs = owner.get("/api/v1/me/organisations")
    assert orgs.status_code == 200, orgs.content[:300]
    assert str(org.public_id) in orgs.content.decode()
    assert "owner" in orgs.content.decode()

    employee = App(tokens(EMPLOYEE, EMPLOYEE_PW)["access_token"], X_CLIENT_IOS)
    me = employee.get("/api/v1/me/employee", **header)
    assert me.status_code == 200, me.content[:300]
    # The employee reviewer is not an owner: the organisation's invoices are refused.
    invoices = employee.get(f"/api/v1/o/{org.public_id}/invoices")
    assert invoices.status_code in (403, 404), invoices.status_code

    # Wrong password still refused (the account is a normal account, not a bypass).
    assert sign_in(OWNER, "not-the-password-1").status_code == 400


def test_missing_credentials_are_named_and_nothing_is_built(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in ENV:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("NUMO9_REVIEW_OWNER_EMAIL", OWNER)
    with pytest.raises(CommandError) as raised:
        _run()
    assert "NUMO9_REVIEW_OWNER_PASSWORD" in str(raised.value)
    assert "NUMO9_REVIEW_EMPLOYEE_EMAIL" in str(raised.value)
    assert not Organisation.objects.filter(name=REVIEW_ORG_NAME).exists()


@pytest.mark.usefixtures("review_env")
def test_a_real_account_is_never_taken_over() -> None:
    real_org = Organisation.objects.create(name="Real Client Ltd.")
    theirs = "Their-own-password-77"
    real = User.objects.create_user(email=OWNER, password=theirs, name="Real")
    OrganisationMember.objects.create(organisation=real_org, user=real, role="owner")
    with pytest.raises(CommandError, match="another organisation"):
        _run()
    real.refresh_from_db()
    assert real.check_password(theirs)
    assert not Organisation.objects.filter(name=REVIEW_ORG_NAME).exists()


def test_weak_or_shared_credentials_are_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in ENV.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("NUMO9_REVIEW_OWNER_PASSWORD", "123")
    with pytest.raises(CommandError):
        _run()
    monkeypatch.setenv("NUMO9_REVIEW_OWNER_PASSWORD", OWNER_PW)
    monkeypatch.setenv("NUMO9_REVIEW_EMPLOYEE_EMAIL", OWNER.upper())
    with pytest.raises(CommandError, match="two different addresses"):
        _run()
    assert not Organisation.objects.filter(name=REVIEW_ORG_NAME).exists()


# ---- the wrapper script -----------------------------------------------------------------------


def _script(*args: str, env: dict[str, str]) -> Any:
    base = {"PATH": os.environ["PATH"]}
    return subprocess.run(  # noqa: S603 — our own script
        [shutil.which("bash") or "/bin/bash", str(SCRIPT), *args],
        env={**base, **env},
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )


@pytest.mark.django_db(False)
def test_script_refuses_without_credentials_and_never_puts_values_on_the_command_line() -> None:
    missing = _script("--print", env={})
    assert missing.returncode == 1
    assert "NUMO9_REVIEW_OWNER_PASSWORD" in missing.stderr

    local = _script("--print", env=ENV)
    assert local.returncode == 0, local.stderr
    assert "manage.py seed_review_account" in local.stdout
    assert local.stdout.strip().startswith("(cd ") and "/backend" in local.stdout

    compose = _script("--compose", "--print", env=ENV)
    assert compose.returncode == 0, compose.stderr
    assert "docker compose exec -T" in compose.stdout
    for name, value in ENV.items():
        assert f"-e {name}" in compose.stdout  # passed by name …
        assert value not in compose.stdout + local.stdout  # … never by value

    unknown = _script("--nope", env=ENV)
    assert unknown.returncode == 2
